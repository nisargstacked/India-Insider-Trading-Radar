import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Optional

from sqlalchemy import func, select

from insider_radar.config import ROOT
from insider_radar.db import SessionLocal
from insider_radar.importers.bse_csv import parse_row as parse_bse_row
from insider_radar.importers.common import open_csv
from insider_radar.importers.nse_csv import parse_row as parse_nse_row
from insider_radar.importers.nse_xbrl import read_filing
from insider_radar.models import Disclosure, DisclosureOccurrence, ImportRun
from insider_radar.services.company_identity import (
    refresh_company_match_candidates,
    resolve_company_key,
)
from insider_radar.services.clusters import refresh_company_clusters


DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PARSERS = {"NSE": parse_nse_row, "BSE": parse_bse_row}


def safe_filename(filename: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name) or "disclosures.csv"


def import_csv(
    filename: str,
    content: bytes,
    session_factory: Callable = SessionLocal,
    raw_dir: Path = RAW_DIR,
) -> Dict[str, object]:
    file_hash = hashlib.sha256(content).hexdigest()
    if content.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        source, reader, first_row = "NSE", read_filing(filename, content), 1
    else:
        (source, reader), first_row = open_csv(content), 2
    parser = PARSERS[source]
    imported_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    total = added = duplicates = incomplete = missing_mode = 0
    touched_aliases = set()
    touched_company_keys = set()
    session = session_factory()
    try:
        with session.begin():
            existing = session.get(ImportRun, file_hash)
            if existing:
                return {
                    "filename": filename,
                    "source": existing.source,
                    "status": "already imported",
                    "rows": existing.total_rows,
                    "added": 0,
                    "duplicates": existing.total_rows,
                    "incomplete": 0,
                    "missing_mode": 0,
                }

            run = ImportRun(
                file_sha256=file_hash,
                source=source,
                filename=Path(filename).name,
                imported_at=imported_at,
            )
            session.add(run)
            session.flush()

            raw_path = raw_dir / source.lower() / "{}_{}".format(file_hash[:12], safe_filename(filename))
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            if not raw_path.exists():
                raw_path.write_bytes(content)

            batch = []
            identity_cache = {}
            for source_row, raw_row in enumerate(reader, start=first_row):
                total += 1
                record = parser(raw_row)
                identity_token = (source, record["source_code"] or "", record["company_key"] if not record["source_code"] else "")
                if identity_token not in identity_cache:
                    identity_cache[identity_token] = resolve_company_key(
                        session, source, record["source_code"], record["company_name"]
                    )
                record["company_key"] = identity_cache[identity_token]
                if record["source_code"]:
                    touched_aliases.add((source, record["source_code"]))
                touched_company_keys.add(record["company_key"])
                if not record["mode_key"] or record["mode_key"] in {"-", "na", "n a"}:
                    missing_mode += 1
                if not record["company_name"] or not record["person_name"] or not record["trade_date"] or not record["quantity"]:
                    incomplete += 1
                record_hash = hashlib.sha256(
                    (source + "\n" + record["raw_json"]).encode("utf-8")
                ).hexdigest()
                batch.append((record_hash, source_row, record))
                if len(batch) >= 500:
                    added, duplicates = _store_batch(session, file_hash, source, batch, added, duplicates)
                    batch.clear()
            if batch:
                added, duplicates = _store_batch(session, file_hash, source, batch, added, duplicates)

            run.total_rows = total
            run.added_rows = added
            run.duplicate_rows = duplicates
            run.incomplete_rows = incomplete
            run.missing_mode_rows = missing_mode

        refresh_company_match_candidates(sorted(touched_aliases), session_factory)
        refresh_company_clusters(sorted(touched_company_keys), session_factory)
        return {
            "filename": filename,
            "source": source,
            "status": "imported",
            "rows": total,
            "added": added,
            "duplicates": duplicates,
            "incomplete": incomplete,
            "missing_mode": missing_mode,
        }
    finally:
        session.close()


def _store_batch(session, file_hash: str, source: str, batch, added: int, duplicates: int):
    hashes = list(dict.fromkeys(item[0] for item in batch))
    existing = set(
        session.scalars(select(Disclosure.record_hash).where(Disclosure.record_hash.in_(hashes))).all()
    )
    seen = set(existing)
    for record_hash, source_row, record in batch:
        if record_hash in seen:
            duplicates += 1
        else:
            seen.add(record_hash)
            session.add(
                Disclosure(
                    record_hash=record_hash,
                    import_file_sha256=file_hash,
                    source=source,
                    source_row=source_row,
                    **record
                )
            )
            added += 1
        session.add(
            DisclosureOccurrence(
                record_hash=record_hash,
                import_file_sha256=file_hash,
                source_row=source_row,
            )
        )
    session.flush()
    return added, duplicates



def get_import_history(session_factory: Callable = SessionLocal):
    session = session_factory()
    try:
        rows = session.scalars(
            select(ImportRun).order_by(ImportRun.imported_at.desc())
        ).all()
        return [
            {
                "source": row.source,
                "filename": row.filename,
                "imported_at": row.imported_at,
                "total_rows": row.total_rows,
                "added_rows": row.added_rows,
                "duplicate_rows": row.duplicate_rows,
                "incomplete_rows": row.incomplete_rows,
                "missing_mode_rows": row.missing_mode_rows,
            }
            for row in rows
        ]
    finally:
        session.close()


def get_coverage(session_factory: Callable = SessionLocal):
    session = session_factory()
    try:
        rows = session.execute(
            select(
                Disclosure.source,
                func.min(Disclosure.disclosure_date),
                func.max(Disclosure.disclosure_date),
                func.count(Disclosure.record_hash),
            )
            .where(Disclosure.disclosure_date.is_not(None))
            .group_by(Disclosure.source)
            .order_by(Disclosure.source)
        ).all()
        return [
            {
                "source": source,
                "first_date": first_date,
                "latest_date": latest_date,
                "records": records,
            }
            for source, first_date, latest_date, records in rows
        ]
    finally:
        session.close()


def get_stats(session_factory: Callable = SessionLocal):
    session = session_factory()
    try:
        return {
            "records": int(session.scalar(select(func.count()).select_from(Disclosure)) or 0),
            "companies": int(session.scalar(
                select(func.count(func.distinct(Disclosure.company_key)))
            ) or 0),
        }
    finally:
        session.close()
