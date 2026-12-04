from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import defaultdict, deque
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "insider_radar.sqlite3"


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def key(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(value).lower()).strip()


def company_key(name: str, code: str, source: str) -> str:
    legal_suffixes = {"limited", "ltd", "private", "pvt", "corporation", "corp"}
    normalized = " ".join(part for part in key(name).split() if part not in legal_suffixes)
    return normalized or f"{source.lower()}:{key(code)}"


def parse_date(value: object) -> date | None:
    text = clean(value)
    if not text or text in {"-", "NA", "N/A"}:
        return None
    for fmt in (
        "%d %b %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d-%b-%y",
        "%d-%m-%y",
    ):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def parse_publication(value: object) -> tuple[str | None, str | None, str | None]:
    text = clean(value)
    if not text or text in {"-", "NA", "N/A"}:
        return None, None, None
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d %b %Y %H:%M"):
        try:
            published = datetime.strptime(text, fmt)
            return published.date().isoformat(), published.strftime("%H:%M:%S"), "minute"
        except ValueError:
            pass
    parsed = parse_date(text)
    return (parsed.isoformat(), None, "date") if parsed else (None, None, None)


def parse_number(value: object) -> int | None:
    text = clean(value).replace(",", "")
    if not text or text in {"-", "NA", "N/A"}:
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if not number.is_finite() or number <= 0 or number != number.to_integral_value():
        return None
    return int(number)


def parse_money(value: object) -> str | None:
    text = clean(value).replace(",", "").replace("₹", "")
    if not text or text in {"-", "NA", "N/A"}:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    return str(amount) if amount.is_finite() and amount >= 0 else None


def field(row: dict[str, str], *, exact: tuple[str, ...] = (), contains: tuple[str, ...] = ()) -> str:
    normalized = {key(name): clean(value) for name, value in row.items() if name is not None}
    for candidate in exact:
        if candidate in normalized:
            return normalized[candidate]
    for name, value in normalized.items():
        if all(part in name for part in contains):
            return value
    return ""


def detect_source(headers: list[str] | None) -> str:
    names = {key(header) for header in (headers or [])}
    if "symbol" in names and "name of the acquirer disposer" in names:
        return "NSE"
    if "security code" in names and "name of person" in names:
        return "BSE"
    raise ValueError("CSV format not recognized. Choose an NSE or BSE insider-disclosure export.")


def normalize_row(source: str, row: dict[str, str]) -> dict[str, object]:
    if source == "NSE":
        code = field(row, exact=("symbol",))
        company = field(row, exact=("company", "company name"))
        person = field(row, exact=("name of the acquirer disposer",))
        transaction_type = field(row, contains=("acquisition disposal transaction type",))
        quantity = field(row, contains=("no of securities", "acquired"))
        value = field(row, contains=("value of security", "acquired"))
        trade_date = field(row, contains=("date of allotment acquisition from",))
        publication = field(row, contains=("broad",))
    else:
        code = field(row, exact=("security code",))
        company = field(row, exact=("security name",))
        person = field(row, exact=("name of person",))
        transaction_type = field(row, contains=("transaction type",))
        quantity = field(row, contains=("number of securities", "acquired"))
        value = field(row, contains=("value of securities", "acquired"))
        trade_date = field(row, contains=("from date",))
        publication = field(row, exact=("reported to exchange",))

    mode = field(row, exact=("mode of acquisition",))
    category = field(row, exact=("category of person",))
    transaction_type_key = key(transaction_type)
    side = (
        "buy" if transaction_type_key in {"buy", "acquisition"}
        else "sell" if transaction_type_key in {"sell", "disposal"}
        else None
    )
    disclosure_date, disclosure_time, precision = parse_publication(publication)
    raw = {clean(name): clean(value) for name, value in row.items() if name is not None}
    xbrl = next((clean(value) for name, value in row.items() if "xbrl" in key(name)), "")

    return {
        "company_code": code,
        "company_name": company,
        "company_key": company_key(company, code, source),
        "person_name": person,
        "person_key": key(person),
        "category": category,
        "transaction_type": transaction_type,
        "side": side,
        "mode": mode,
        "mode_key": key(mode),
        "trade_date": parse_date(trade_date),
        "disclosure_date": disclosure_date,
        "disclosure_time": disclosure_time,
        "disclosure_precision": precision,
        "quantity": parse_number(quantity),
        "value": parse_money(value),
        "xbrl_link": xbrl,
        "raw_json": json.dumps(raw, ensure_ascii=False, sort_keys=True),
    }


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS imports (
                file_hash TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                filename TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                total_rows INTEGER NOT NULL,
                added_rows INTEGER NOT NULL,
                duplicate_rows INTEGER NOT NULL,
                incomplete_rows INTEGER NOT NULL,
                missing_mode_rows INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS disclosures (
                record_hash TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                source_code TEXT,
                company_name TEXT,
                company_key TEXT NOT NULL,
                person_name TEXT,
                person_key TEXT,
                category TEXT,
                transaction_type TEXT,
                side TEXT,
                mode TEXT,
                mode_key TEXT,
                trade_date TEXT,
                disclosure_date TEXT,
                disclosure_time TEXT,
                disclosure_precision TEXT,
                quantity INTEGER,
                value TEXT,
                filename TEXT NOT NULL,
                source_row INTEGER NOT NULL,
                xbrl_link TEXT,
                raw_json TEXT NOT NULL,
                imported_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_disclosures_company_date
                ON disclosures(company_key, trade_date);
            CREATE INDEX IF NOT EXISTS idx_disclosures_source_date
                ON disclosures(source, disclosure_date);
            """
        )


def _safe_filename(filename: str) -> str:
    base = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base) or "disclosures.csv"


def import_csv(filename: str, content: bytes) -> dict[str, object]:
    init_db()
    file_hash = hashlib.sha256(content).hexdigest()
    with connect() as db:
        existing = db.execute("SELECT source, total_rows FROM imports WHERE file_hash = ?", (file_hash,)).fetchone()
        if existing:
            return {
                "filename": filename,
                "source": existing["source"],
                "status": "already imported",
                "rows": existing["total_rows"],
                "added": 0,
                "duplicates": existing["total_rows"],
                "incomplete": 0,
                "missing_mode": 0,
            }

        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must use UTF-8 encoding.") from exc

        reader = csv.DictReader(io.StringIO(text))
        source = detect_source(reader.fieldnames)
        if not reader.fieldnames:
            raise ValueError("CSV has no header row.")

        raw_path = RAW_DIR / source.lower() / f"{file_hash[:12]}_{_safe_filename(filename)}"
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        if not raw_path.exists():
            raw_path.write_bytes(content)

        total = added = duplicates = incomplete = missing_mode = 0
        imported_at = datetime.now().astimezone().isoformat(timespec="seconds")
        for source_row, row in enumerate(reader, start=2):
            total += 1
            record = normalize_row(source, row)
            if not record["mode_key"] or record["mode_key"] in {"-", "na", "n a"}:
                missing_mode += 1
            if not record["company_name"] or not record["person_name"] or not record["trade_date"] or not record["quantity"]:
                incomplete += 1

            record_hash = hashlib.sha256(
                (source + "\n" + record["raw_json"]).encode("utf-8")
            ).hexdigest()
            cursor = db.execute(
                """
                INSERT OR IGNORE INTO disclosures (
                    record_hash, source, source_code, company_name, company_key,
                    person_name, person_key, category, transaction_type, side,
                    mode, mode_key, trade_date, disclosure_date, disclosure_time,
                    disclosure_precision, quantity, value, filename, source_row,
                    xbrl_link, raw_json, imported_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_hash, source, record["company_code"], record["company_name"],
                    record["company_key"], record["person_name"], record["person_key"],
                    record["category"], record["transaction_type"], record["side"],
                    record["mode"], record["mode_key"],
                    record["trade_date"].isoformat() if record["trade_date"] else None,
                    record["disclosure_date"], record["disclosure_time"],
                    record["disclosure_precision"], record["quantity"], record["value"],
                    filename, source_row, record["xbrl_link"], record["raw_json"], imported_at,
                ),
            )
            if cursor.rowcount:
                added += 1
            else:
                duplicates += 1

        db.execute(
            """
            INSERT INTO imports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (file_hash, source, filename, imported_at, total, added, duplicates, incomplete, missing_mode),
        )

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


def get_stats() -> dict[str, int]:
    with connect() as db:
        rows = db.execute(
            """
            SELECT COUNT(*) AS records,
                   COUNT(DISTINCT company_key) AS companies,
                   COUNT(DISTINCT source) AS sources
            FROM disclosures
            """
        ).fetchone()
    return dict(rows)


def get_coverage() -> list[dict[str, str | None]]:
    with connect() as db:
        rows = db.execute(
            """
            SELECT source, MIN(disclosure_date) AS first_date,
                   MAX(disclosure_date) AS latest_date,
                   MAX(imported_at) AS last_import
            FROM disclosures
            WHERE disclosure_date IS NOT NULL
            GROUP BY source
            ORDER BY source
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_imports() -> list[dict[str, object]]:
    with connect() as db:
        rows = db.execute(
            """
            SELECT source, filename, imported_at, total_rows, added_rows,
                   duplicate_rows, incomplete_rows, missing_mode_rows
            FROM imports
            ORDER BY imported_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def _cross_exchange_events(records: list[sqlite3.Row]) -> list[dict[str, object]]:
    # shortcut: cross-exchange matching uses normalized names and exact trade fields; upgrade to ISIN matching when an ISIN map is available.
    groups: dict[tuple[object, ...], dict[str, list[sqlite3.Row]]] = defaultdict(lambda: {"BSE": [], "NSE": []})
    for row in records:
        event_key = (
            row["company_key"], row["person_key"], row["trade_date"],
            row["side"], row["mode_key"], row["quantity"],
        )
        groups[event_key][row["source"]].append(row)

    events: list[dict[str, object]] = []
    for sources in groups.values():
        bse_rows = sources["BSE"]
        nse_rows = sources["NSE"]
        paired = min(len(bse_rows), len(nse_rows))
        for index, row in enumerate(bse_rows):
            event = dict(row)
            event["sources"] = ("BSE", "NSE") if index < paired else ("BSE",)
            events.append(event)
        for row in nse_rows[paired:]:
            event = dict(row)
            event["sources"] = ("NSE",)
            events.append(event)
    return events


def get_latest_clusters() -> list[dict[str, object]]:
    with connect() as db:
        records = db.execute(
            """
            SELECT * FROM disclosures
            WHERE side IN ('buy', 'sell')
              AND quantity > 0
              AND trade_date IS NOT NULL
              AND person_key != ''
              AND mode_key IN ('market purchase', 'market sale')
              AND ((side = 'buy' AND mode_key = 'market purchase')
                   OR (side = 'sell' AND mode_key = 'market sale'))
            """
        ).fetchall()

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for event in _cross_exchange_events(records):
        grouped[str(event["company_key"])].append(event)

    latest: list[dict[str, object]] = []
    for company_events in grouped.values():
        company_events.sort(key=lambda event: (event["trade_date"], event["person_key"]))
        window: deque[dict[str, object]] = deque()
        net_by_person: dict[str, int] = defaultdict(int)
        winner: dict[str, object] | None = None
        index = 0
        while index < len(company_events):
            end_date = date.fromisoformat(str(company_events[index]["trade_date"]))
            while index < len(company_events) and company_events[index]["trade_date"] == end_date.isoformat():
                event = company_events[index]
                window.append(event)
                sign = 1 if event["side"] == "buy" else -1
                net_by_person[str(event["person_key"])] += sign * int(event["quantity"])
                index += 1

            lower_bound = end_date - timedelta(days=29)
            while window and date.fromisoformat(str(window[0]["trade_date"])) < lower_bound:
                expired = window.popleft()
                sign = 1 if expired["side"] == "buy" else -1
                net_by_person[str(expired["person_key"])] -= sign * int(expired["quantity"])

            buyers = {person: amount for person, amount in net_by_person.items() if amount > 0}
            if len(buyers) < 3:
                continue

            evidence = [event for event in window if event["person_key"] in buyers]
            participants: dict[str, dict[str, object]] = {}
            for event in evidence:
                person = str(event["person_key"])
                participant = participants.setdefault(
                    person,
                    {
                        "name": event["person_name"],
                        "category": event["category"],
                        "net_shares": buyers[person],
                        "buy_shares": 0,
                        "sell_shares": 0,
                    },
                )
                participant["buy_shares"] += int(event["quantity"]) if event["side"] == "buy" else 0
                participant["sell_shares"] += int(event["quantity"]) if event["side"] == "sell" else 0

            purchases = [event for event in evidence if event["side"] == "buy"]
            purchase_values = [Decimal(str(event["value"])) for event in purchases if event["value"]]
            total_value = sum(purchase_values, Decimal(0)) if len(purchase_values) == len(purchases) else None
            latest_purchase = max(
                purchases,
                key=lambda event: (event["disclosure_date"] or "", event["disclosure_time"] or ""),
                default=None,
            )
            winner = {
                "company_key": company_events[0]["company_key"],
                "company_name": company_events[0]["company_name"],
                "company_code": company_events[0]["source_code"],
                "window_start": min(str(event["trade_date"]) for event in evidence),
                "window_end": end_date.isoformat(),
                "distinct_people": len(buyers),
                "purchase_rows": len(purchases),
                "net_shares": sum(buyers.values()),
                "purchase_value": str(total_value) if total_value is not None else None,
                "latest_disclosure_date": latest_purchase["disclosure_date"] if latest_purchase else None,
                "latest_disclosure_time": latest_purchase["disclosure_time"] if latest_purchase else None,
                "participants": sorted(participants.values(), key=lambda person: str(person["name"]).lower()),
                "evidence": sorted(
                    evidence,
                    key=lambda event: (event["trade_date"], str(event["person_name"]).lower()),
                ),
            }

        if winner:
            latest.append(winner)

    latest.sort(
        key=lambda alert: (
            alert["latest_disclosure_date"] or "",
            alert["latest_disclosure_time"] or "",
            alert["company_name"] or "",
        ),
        reverse=True,
    )
    return latest
