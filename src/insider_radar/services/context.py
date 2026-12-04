"""Manual company event context imports and alert lookups."""
import csv
import hashlib
import io
import json
from datetime import date, datetime, timezone
from typing import Callable, Dict, List, Optional
from urllib.parse import urlparse

from sqlalchemy import select

from insider_radar.db import SessionLocal
from insider_radar.models import CompanyAlias, ContextEvent

REQUIRED_COLUMNS = {"exchange", "company_code", "event_date", "event_type", "summary"}


def _header(value: str) -> str:
    return "_".join(value.strip().casefold().replace("-", " ").split())


def import_context_csv(
    filename: str,
    content: bytes,
    session_factory: Callable = SessionLocal,
) -> Dict[str, object]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("The context CSV has no header row.")
    reader.fieldnames = [_header(name or "") for name in reader.fieldnames]
    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValueError("Missing required columns: {}".format(", ".join(sorted(missing))))

    session = session_factory()
    added = skipped = invalid = 0
    errors = []
    seen_keys = set()
    try:
        with session.begin():
            for row_number, row in enumerate(reader, start=2):
                normalized = {_header(key or ""): (value or "").strip() for key, value in row.items()}
                try:
                    source = normalized["exchange"].upper()
                    code = normalized["company_code"]
                    event_date = date.fromisoformat(normalized["event_date"])
                    event_type = normalized["event_type"][:100]
                    summary = normalized["summary"]
                    source_url = normalized.get("source_url") or None
                    if source not in {"NSE", "BSE"} or not code or not event_type or not summary:
                        raise ValueError("exchange, company_code, event_type and summary must be valid")
                    if source_url and (urlparse(source_url).scheme != "https" or not urlparse(source_url).hostname):
                        raise ValueError("source_url must be an https URL")
                    alias = session.get(CompanyAlias, (source, code))
                    if alias is None:
                        raise ValueError("listing {} {} has not been imported".format(source, code))
                    canonical = json.dumps(
                        [alias.company_key, event_date.isoformat(), event_type.casefold(), summary, source_url],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                    key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                    if key in seen_keys or session.get(ContextEvent, key):
                        skipped += 1
                        continue
                    seen_keys.add(key)
                    session.add(ContextEvent(
                        context_key=key,
                        company_key=alias.company_key,
                        event_date=event_date,
                        event_type=event_type,
                        summary=summary,
                        source_url=source_url,
                        filename=filename,
                        source_row=row_number,
                        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    ))
                    added += 1
                except (ValueError, KeyError) as exc:
                    invalid += 1
                    if len(errors) < 10:
                        errors.append("Row {}: {}".format(row_number, exc))
        return {"filename": filename, "added": added, "duplicates": skipped, "invalid": invalid, "errors": errors}
    finally:
        session.close()


def get_context_for_alert(
    company_key: str,
    window_start: str,
    window_end: str,
    session_factory: Callable = SessionLocal,
) -> List[Dict[str, object]]:
    start = date.fromisoformat(window_start)
    end = date.fromisoformat(window_end)
    session = session_factory()
    try:
        rows = session.scalars(
            select(ContextEvent)
            .where(
                ContextEvent.company_key == company_key,
                ContextEvent.event_date >= start,
                ContextEvent.event_date <= end,
            )
            .order_by(ContextEvent.event_date)
        ).all()
        return [{
            "event_date": row.event_date.isoformat(),
            "event_type": row.event_type,
            "summary": row.summary,
            "source_url": row.source_url,
            "filename": row.filename,
            "source_row": row.source_row,
        } for row in rows]
    finally:
        session.close()


def import_market_prices_csv(
    filename: str,
    content: bytes,
    session_factory: Callable = SessionLocal,
) -> Dict[str, object]:
    from decimal import Decimal, InvalidOperation
    from insider_radar.models import MarketPrice

    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    if not reader.fieldnames:
        raise ValueError("The market CSV has no header row.")
    reader.fieldnames = [_header(name or "") for name in reader.fieldnames]
    required = {"exchange", "company_code", "trade_date", "close"}
    missing = required - set(reader.fieldnames)
    if missing:
        raise ValueError("Missing required columns: {}".format(", ".join(sorted(missing))))

    session = session_factory()
    added = duplicates = invalid = 0
    errors = []
    seen = set()
    try:
        with session.begin():
            for row_number, row in enumerate(reader, start=2):
                values = {_header(key or ""): (value or "").strip() for key, value in row.items()}
                try:
                    source = values["exchange"].upper()
                    code = values["company_code"]
                    day = date.fromisoformat(values["trade_date"])
                    close = Decimal(values["close"])
                    nifty = Decimal(values["nifty50_close"]) if values.get("nifty50_close") else None
                    if (source not in {"NSE", "BSE"} or not code or not close.is_finite() or close <= 0
                            or (nifty is not None and (not nifty.is_finite() or nifty <= 0))):
                        raise ValueError("exchange, company_code and positive close prices are required")
                    alias = session.get(CompanyAlias, (source, code))
                    if alias is None:
                        raise ValueError("listing {} {} has not been imported".format(source, code))
                    key = hashlib.sha256("{}:{}".format(alias.company_key, day.isoformat()).encode()).hexdigest()
                    if key in seen or session.get(MarketPrice, key):
                        duplicates += 1
                        continue
                    seen.add(key)
                    session.add(MarketPrice(
                        price_key=key,
                        company_key=alias.company_key,
                        trade_date=day,
                        close_price=close,
                        nifty50_close=nifty,
                        filename=filename,
                        source_row=row_number,
                        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    ))
                    added += 1
                except (ValueError, InvalidOperation, KeyError) as exc:
                    invalid += 1
                    if len(errors) < 10:
                        errors.append("Row {}: {}".format(row_number, exc))
        return {"filename": filename, "added": added, "duplicates": duplicates, "invalid": invalid, "errors": errors}
    finally:
        session.close()


def get_market_performance(
    company_key: str,
    window_start: str,
    window_end: str,
    session_factory: Callable = SessionLocal,
) -> Optional[Dict[str, object]]:
    from insider_radar.models import MarketPrice

    start = date.fromisoformat(window_start)
    end = date.fromisoformat(window_end)
    session = session_factory()
    try:
        rows = session.scalars(
            select(MarketPrice)
            .where(
                MarketPrice.company_key == company_key,
                MarketPrice.trade_date >= start,
                MarketPrice.trade_date <= end,
            )
            .order_by(MarketPrice.trade_date)
        ).all()
        if len(rows) < 2:
            return None
        first, last = rows[0], rows[-1]
        stock_return = (float(last.close_price) / float(first.close_price) - 1) * 100
        result = {
            "from_date": first.trade_date.isoformat(),
            "to_date": last.trade_date.isoformat(),
            "stock_return_pct": stock_return,
            "nifty50_return_pct": None,
            "relative_return_pct": None,
            "filename": first.filename if first.filename == last.filename else "multiple imported files",
        }
        if first.nifty50_close and last.nifty50_close:
            index_return = (float(last.nifty50_close) / float(first.nifty50_close) - 1) * 100
            result["nifty50_return_pct"] = index_return
            result["relative_return_pct"] = stock_return - index_return
        return result
    finally:
        session.close()
