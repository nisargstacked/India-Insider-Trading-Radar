import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, Optional, Tuple


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(value).lower()).strip()


def field(row: Dict[str, str], exact: Tuple[str, ...] = (), contains: Tuple[str, ...] = ()) -> str:
    normalized = {key(name): clean(value) for name, value in row.items() if name}
    for candidate in exact:
        if candidate in normalized:
            return normalized[candidate]
    for name, value in normalized.items():
        if contains and all(part in name for part in contains):
            return value
    return ""


def detect_source(headers: Optional[Iterable[str]]) -> str:
    names = {key(header) for header in (headers or [])}
    if "symbol" in names and "name of the acquirer disposer" in names:
        return "NSE"
    if "security code" in names and "name of person" in names:
        return "BSE"
    raise ValueError("CSV format not recognized. Choose an NSE or BSE insider-disclosure export.")


def open_csv(content: bytes):
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must use UTF-8 encoding.") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV has no header row.")
    return detect_source(reader.fieldnames), reader


def parse_date(value: object) -> Optional[date]:
    text = clean(value)
    if not text or text.upper() in {"-", "NA", "N/A"}:
        return None
    for fmt in (
        "%d %b %Y", "%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y",
        "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%y", "%d-%m-%y",
    ):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def parse_publication(value: object):
    text = clean(value)
    if not text or text.upper() in {"-", "NA", "N/A"}:
        return None, None, None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d %b %Y %H:%M"):
        try:
            published = datetime.strptime(text, fmt)
            return published.date().isoformat(), published.strftime("%H:%M:%S"), "minute"
        except ValueError:
            pass
    parsed = parse_date(text)
    return (parsed.isoformat(), None, "date") if parsed else (None, None, None)


def parse_quantity(value: object):
    text = clean(value).replace(",", "")
    if not text or text.upper() in {"-", "NA", "N/A"}:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if not number.is_finite() or number <= 0 or number != number.to_integral_value():
        return None
    return int(number)


def parse_value(value: object):
    text = clean(value).replace(",", "").replace("₹", "")
    if not text or text.upper() in {"-", "NA", "N/A"}:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def company_key(name: str, code: str, source: str) -> str:
    suffixes = {"limited", "ltd", "private", "pvt", "corporation", "corp"}
    normalized = " ".join(part for part in key(name).split() if part not in suffixes)
    return normalized or "{}:{}".format(source.lower(), key(code))


def normalize(source: str, row: Dict[str, str]):
    if source == "NSE":
        code = field(row, exact=("symbol",))
        company = field(row, exact=("company", "company name"))
        person = field(row, exact=("name of the acquirer disposer",))
        transaction = field(row, contains=("acquisition disposal transaction type",))
        quantity = field(row, contains=("no of securities", "acquired"))
        value = field(row, contains=("value of security", "acquired"))
        trade_date = field(row, contains=("date of allotment acquisition from",))
        publication = field(row, contains=("broad",))
    else:
        code = field(row, exact=("security code",))
        company = field(row, exact=("security name",))
        person = field(row, exact=("name of person",))
        transaction = field(row, contains=("transaction type",))
        quantity = field(row, contains=("number of securities", "acquired"))
        value = field(row, contains=("value of securities", "acquired"))
        trade_date = field(row, contains=("from date",))
        publication = field(row, exact=("reported to exchange",))

    mode = field(row, exact=("mode of acquisition",))
    category = field(row, exact=("category of person",))
    transaction_key = key(transaction)
    side = (
        "buy" if transaction_key in {"buy", "acquisition"}
        else "sell" if transaction_key in {"sell", "sale", "disposal"}
        else None
    )
    disclosure_date, disclosure_time, precision = parse_publication(publication)
    raw = {clean(name): clean(value) for name, value in row.items() if name is not None}
    xbrl_link = next((clean(value) for name, value in row.items() if "xbrl" in key(name)), "")

    return {
        "source_code": code,
        "company_name": company,
        "company_key": company_key(company, code, source),
        "person_name": person,
        "person_key": key(person),
        "category": category,
        "transaction_type": transaction,
        "side": side,
        "mode": mode,
        "mode_key": key(mode),
        "trade_date": parse_date(trade_date),
        "disclosure_date": disclosure_date,
        "disclosure_time": disclosure_time,
        "disclosure_precision": precision,
        "quantity": parse_quantity(quantity),
        "value": parse_value(value),
        "xbrl_link": xbrl_link,
        "raw_json": json.dumps(raw, ensure_ascii=False, sort_keys=True),
    }
