"""DalalOS BSE insider-disclosure fetch and import."""
import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import select

from insider_radar.config import ROOT, settings
from insider_radar.db import SessionLocal
from insider_radar.importers.common import key as normalize_key, parse_date
from insider_radar.models import (
    Company,
    CompanyAlias,
    Disclosure,
    DisclosureOccurrence,
    ImportRun,
)
from insider_radar.services.clusters import refresh_company_clusters
from insider_radar.services.imports import safe_filename

API_URL = "https://mcp.dalalos.in/v1/insider-trades"
RAW_DIR = ROOT / "data" / "raw" / "bse"
MAX_DAYS = 365
MAX_ROWS = 500


def fetch_insider_trades(days: int = 14, api_key: Optional[str] = None) -> Dict[str, object]:
    token = (api_key or settings.dalalos_api_key).strip()
    if not token:
        raise ValueError("Set DALALOS_API_KEY in the local .env file first.")
    days = int(days)
    if days < 1 or days > MAX_DAYS:
        raise ValueError("Choose a date window from 1 to 365 days.")

    query = urlencode({
        "days": days,
        "category": "all",
        "side": "trades",
        "group_by": "trade",
        "limit": MAX_ROWS,
    })
    request = Request(
        API_URL + "?" + query,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ValueError("DalalOS rejected the API key or this key’s plan does not allow REST access.") from None
        if exc.code == 429:
            raise ValueError("DalalOS rate limit reached; wait before syncing again.") from None
        raise ValueError("DalalOS returned HTTP {}.".format(exc.code)) from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("Could not reach DalalOS. Check your connection and try again.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("DalalOS returned an unreadable response.") from None

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or payload.get("status") != "success":
        message = payload.get("error") if isinstance(payload, dict) else None
        raise ValueError("DalalOS could not return insider trades{}".format(": " + str(message) if message else "."))
    rows = data.get("results")
    if not isinstance(rows, list):
        raise ValueError("DalalOS response did not contain a results list.")
    total = int(data.get("total_matched") or len(rows))
    if data.get("truncated") or total > len(rows):
        raise ValueError(
            "DalalOS returned a truncated result ({} of {} rows). Reduce the selected date window and retry; partial results were not imported.".format(
                len(rows), total
            )
        )
    return {"rows": rows, "from_date": data.get("from_date"), "to_date": data.get("to_date"), "coverage_note": data.get("coverage_note"), "cached_at": payload.get("cached_at")}


def sync_insider_trades(
    days: int = 14,
    session_factory: Callable = SessionLocal,
    raw_dir: Path = RAW_DIR,
    api_key: Optional[str] = None,
    fetcher: Callable = fetch_insider_trades,
) -> Dict[str, object]:
    result = fetcher(days=days, api_key=api_key)
    raw_content = json.dumps(result["rows"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    file_hash = hashlib.sha256(raw_content).hexdigest()
    filename = "dalalos_bse_pit_{}_to_{}.json".format(
        result.get("from_date") or "unknown", result.get("to_date") or date.today().isoformat()
    )
    imported_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    added = duplicates = invalid = 0
    touched_companies = set()
    session = session_factory()
    try:
        with session.begin():
            existing_run = session.get(ImportRun, file_hash)
            if existing_run:
                return {"status": "already imported", "rows": existing_run.total_rows, "added": 0, "duplicates": existing_run.total_rows, "invalid": 0, "from_date": result.get("from_date"), "to_date": result.get("to_date"), "coverage_note": result.get("coverage_note")}
            run = ImportRun(
                file_sha256=file_hash,
                source="BSE",
                filename=filename,
                imported_at=imported_at,
            )
            session.add(run)
            session.flush()
            raw_dir.mkdir(parents=True, exist_ok=True)
            raw_path = raw_dir / "{}_{}".format(file_hash[:12], safe_filename(filename))
            if not raw_path.exists():
                raw_path.write_bytes(raw_content)

            seen_hashes = set()
            seen_semantics = {}
            for source_row, row in enumerate(result["rows"], start=1):
                if not isinstance(row, dict):
                    invalid += 1
                    continue
                record, isin, nse_symbol = _normalize_api_row(row)
                if not record or not (isin or nse_symbol):
                    invalid += 1
                    continue
                company_key = _resolve_company(session, isin, nse_symbol, record["company_name"])
                record["company_key"] = company_key
                touched_companies.add(company_key)
                raw_json = record.pop("raw_json")
                record_hash = hashlib.sha256(("BSE\n" + raw_json).encode("utf-8")).hexdigest()
                semantic_key = (
                    company_key, record["person_key"], record["trade_date"], record["side"],
                    record["quantity"], record["mode_key"], str(record["value"] or ""),
                )
                existing_record = session.get(Disclosure, record_hash)
                existing_hash = seen_semantics.get(semantic_key)
                if existing_hash is None and existing_record is None and record_hash not in seen_hashes:
                    semantic_query = select(Disclosure.record_hash).where(
                        Disclosure.source == "BSE",
                        Disclosure.company_key == company_key,
                        Disclosure.person_key == record["person_key"],
                        Disclosure.trade_date == record["trade_date"],
                        Disclosure.side == record["side"],
                        Disclosure.quantity == record["quantity"],
                        Disclosure.mode_key == record["mode_key"],
                    )
                    if record["value"] is not None:
                        semantic_query = semantic_query.where(Disclosure.value == record["value"])
                    existing_hash = session.scalar(semantic_query.limit(1))
                if record_hash in seen_hashes or existing_record is not None or existing_hash:
                    duplicates += 1
                    occurrence_hash = existing_hash or (existing_record.record_hash if existing_record else record_hash)
                    seen_semantics[semantic_key] = occurrence_hash
                else:
                    seen_hashes.add(record_hash)
                    seen_semantics[semantic_key] = record_hash
                    occurrence_hash = record_hash
                    session.add(Disclosure(
                        record_hash=record_hash,
                        import_file_sha256=file_hash,
                        source="BSE",
                        source_row=source_row,
                        raw_json=raw_json,
                        **record,
                    ))
                    added += 1
                session.add(DisclosureOccurrence(
                    record_hash=occurrence_hash,
                    import_file_sha256=file_hash,
                    source_row=source_row,
                ))
            run.total_rows = len(result["rows"])
            run.added_rows = added
            run.duplicate_rows = duplicates + invalid
            run.incomplete_rows = invalid
        refresh_company_clusters(sorted(touched_companies), session_factory)
        return {
            "status": "imported",
            "rows": len(result["rows"]),
            "added": added,
            "duplicates": duplicates,
            "invalid": invalid,
            "from_date": result.get("from_date"),
            "to_date": result.get("to_date"),
            "coverage_note": result.get("coverage_note"),
        }
    finally:
        session.close()


def _normalize_api_row(row: Dict[str, object]):
    from insider_radar.importers.common import parse_quantity, parse_value

    name = str(row.get("name") or "").strip()
    person = str(row.get("person_name") or "").strip()
    side_value = str(row.get("side") or "").strip().casefold()
    side = side_value if side_value in {"buy", "sell"} else None
    trade_day = parse_date(row.get("trade_from") or row.get("trade_to"))
    quantity = parse_quantity(row.get("shares"))
    isin = str(row.get("isin") or "").strip().upper() or None
    symbol = str(row.get("nse_symbol") or "").strip().upper() or None
    if not name or not person or not side or not trade_day or not quantity:
        return None, isin, symbol

    mode_value = str(row.get("mode") or "").strip()
    mode_key = normalize_key(mode_value)
    if mode_key == "market":
        mode = "Market Purchase" if side == "buy" else "Market Sale"
        mode_key = normalize_key(mode)
    else:
        mode = mode_value or None
    reported = parse_date(row.get("reported_on"))
    raw_json = json.dumps(row, ensure_ascii=False, sort_keys=True)
    return {
        "source_code": None,
        "company_name": name,
        "company_key": "",
        "person_name": person,
        "person_key": normalize_key(person),
        "category": str(row.get("category_raw") or row.get("person_category") or "").strip() or None,
        "transaction_type": "Buy" if side == "buy" else "Sale",
        "side": side,
        "mode": mode,
        "mode_key": mode_key,
        "trade_date": trade_day,
        "disclosure_date": reported.isoformat() if reported else None,
        "disclosure_time": None,
        "disclosure_precision": "date" if reported else None,
        "quantity": quantity,
        "value": parse_value(row.get("value_inr")),
        "xbrl_link": str(row.get("filing_url") or ""),
        "raw_json": raw_json,
    }, isin, symbol


def _resolve_company(session, isin: Optional[str], nse_symbol: Optional[str], name: str) -> str:
    if isin:
        company = session.scalars(select(Company).where(Company.isin == isin)).first()
        if company:
            return company.company_key
    if nse_symbol:
        alias = session.get(CompanyAlias, ("NSE", nse_symbol))
        if alias:
            company = session.get(Company, alias.company_key)
            if company and isin and not company.isin:
                company.isin = isin
            return alias.company_key
    if isin:
        company_key = "isin:" + isin
        company = session.get(Company, company_key)
        if company is None:
            session.add(Company(
                company_key=company_key,
                display_name=name,
                isin=isin,
                created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ))
            session.flush()
        return company_key
    company_key = "bse:" + normalize_key(name)
    if not session.get(Company, company_key):
        session.add(Company(
            company_key=company_key,
            display_name=name,
            isin=None,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ))
        session.flush()
    return company_key
