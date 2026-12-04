from datetime import date
from typing import Callable, Dict, Optional

from sqlalchemy import func, or_, select

from insider_radar.db import SessionLocal
from insider_radar.models import Disclosure, DisclosureOccurrence, ImportRun


def search_disclosures(
    query: str = "",
    source: Optional[str] = None,
    side: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
    limit: int = 50,
    offset: int = 0,
    session_factory: Callable = SessionLocal,
) -> Dict[str, object]:
    filters = []
    search_text = query.strip()
    if search_text:
        filters.append(or_(
            Disclosure.company_name.contains(search_text, autoescape=True),
            Disclosure.source_code.contains(search_text, autoescape=True),
            Disclosure.person_name.contains(search_text, autoescape=True),
        ))
    if source in {"NSE", "BSE"}:
        filters.append(Disclosure.source == source)
    if side in {"buy", "sell"}:
        filters.append(Disclosure.side == side)
    if from_date:
        filters.append(Disclosure.trade_date >= from_date)
    if to_date:
        filters.append(Disclosure.trade_date <= to_date)

    safe_limit = min(max(int(limit), 1), 200)
    safe_offset = max(int(offset), 0)
    session = session_factory()
    try:
        total = session.scalar(
            select(func.count()).select_from(Disclosure).where(*filters)
        ) or 0
        rows = session.execute(
            select(Disclosure, ImportRun.filename)
            .join(ImportRun, Disclosure.import_file_sha256 == ImportRun.file_sha256)
            .where(*filters)
            .order_by(
                Disclosure.disclosure_date.desc(),
                Disclosure.disclosure_time.desc(),
                Disclosure.trade_date.desc(),
                Disclosure.record_hash,
            )
            .limit(safe_limit)
            .offset(safe_offset)
        ).all()
        provenance_by_record = {}
        record_hashes = [disclosure.record_hash for disclosure, _ in rows]
        if record_hashes:
            occurrence_rows = session.execute(
                select(
                    DisclosureOccurrence.record_hash,
                    ImportRun.source,
                    ImportRun.filename,
                    DisclosureOccurrence.source_row,
                )
                .join(ImportRun, DisclosureOccurrence.import_file_sha256 == ImportRun.file_sha256)
                .where(DisclosureOccurrence.record_hash.in_(record_hashes))
                .order_by(ImportRun.source, ImportRun.filename, DisclosureOccurrence.source_row)
            ).all()
            for record_hash, origin_source, origin_file, source_row in occurrence_rows:
                provenance_by_record.setdefault(record_hash, []).append({
                    "source": origin_source,
                    "filename": origin_file,
                    "source_row": source_row,
                })

        records = []
        for disclosure, filename in rows:
            records.append({
                "record_hash": disclosure.record_hash,
                "source": disclosure.source,
                "company_code": disclosure.source_code,
                "company": disclosure.company_name,
                "person": disclosure.person_name,
                "category": disclosure.category,
                "side": disclosure.side,
                "transaction_type": disclosure.transaction_type,
                "mode": disclosure.mode,
                "quantity": disclosure.quantity,
                "value": str(disclosure.value) if disclosure.value is not None else None,
                "trade_date": disclosure.trade_date.isoformat() if disclosure.trade_date else None,
                "disclosure_date": disclosure.disclosure_date,
                "disclosure_time": disclosure.disclosure_time,
                "disclosure_precision": disclosure.disclosure_precision,
                "filename": filename,
                "source_row": disclosure.source_row,
                "provenance": provenance_by_record.get(disclosure.record_hash, []),
                "filing_link": disclosure.xbrl_link,
                "raw_json": disclosure.raw_json,
            })
        return {"total": int(total), "records": records}
    finally:
        session.close()
