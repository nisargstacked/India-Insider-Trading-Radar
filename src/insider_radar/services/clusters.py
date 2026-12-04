from collections import defaultdict, deque
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Dict, List

from sqlalchemy import select

from insider_radar.db import SessionLocal
from insider_radar.models import Disclosure, DisclosureOccurrence, ImportRun


def _event(disclosure: Disclosure, filename: str) -> Dict[str, object]:
    return {
        "record_hash": disclosure.record_hash,
        "occurrences": [{
            "source": disclosure.source,
            "filename": filename,
            "source_row": disclosure.source_row,
        }],
        "company_key": disclosure.company_key,
        "company_name": disclosure.company_name,
        "source": disclosure.source,
        "source_code": disclosure.source_code,
        "person_key": disclosure.person_key or "",
        "person_name": disclosure.person_name,
        "category": disclosure.category,
        "side": disclosure.side,
        "mode": disclosure.mode,
        "mode_key": disclosure.mode_key,
        "trade_date": disclosure.trade_date,
        "quantity": disclosure.quantity,
        "value": Decimal(str(disclosure.value)) if disclosure.value is not None else None,
        "disclosure_date": disclosure.disclosure_date,
        "disclosure_time": disclosure.disclosure_time,
        "disclosure_precision": disclosure.disclosure_precision,
        "filename": filename,
        "source_row": disclosure.source_row,
        "filing_link": disclosure.xbrl_link,
    }


def _deduplicate_exchange_rows(events: List[Dict[str, object]]) -> List[Dict[str, object]]:
    grouped = defaultdict(lambda: {"BSE": [], "NSE": []})
    for event in events:
        key = (
            event["company_key"], event["person_key"], event["trade_date"],
            event["side"], event["mode_key"], event["quantity"],
        )
        grouped[key][event["source"]].append(event)

    deduplicated = []
    for sources in grouped.values():
        bse_rows = sources["BSE"]
        nse_rows = sources["NSE"]
        paired = min(len(bse_rows), len(nse_rows))
        for index, event in enumerate(bse_rows):
            if index < paired:
                event["sources"] = ("BSE", "NSE")
                event["occurrences"] += nse_rows[index]["occurrences"]
            else:
                event["sources"] = ("BSE",)
            deduplicated.append(event)
        for event in nse_rows[paired:]:
            event["sources"] = ("NSE",)
            deduplicated.append(event)
    return deduplicated


def get_latest_clusters(session_factory: Callable = SessionLocal) -> List[Dict[str, object]]:
    session = session_factory()
    try:
        rows = session.execute(
            select(Disclosure, ImportRun.filename)
            .join(ImportRun, Disclosure.import_file_sha256 == ImportRun.file_sha256)
            .where(
                Disclosure.side.in_(("buy", "sell")),
                Disclosure.quantity > 0,
                Disclosure.trade_date.is_not(None),
                Disclosure.person_key.is_not(None),
                Disclosure.person_key != "",
                Disclosure.mode_key.in_(("market purchase", "market sale")),
            )
        ).all()
        eligible_rows = [
            (disclosure, filename)
            for disclosure, filename in rows
            if (disclosure.side == "buy" and disclosure.mode_key == "market purchase")
            or (disclosure.side == "sell" and disclosure.mode_key == "market sale")
        ]
        record_hashes = [disclosure.record_hash for disclosure, _ in eligible_rows]
        occurrences_by_record = defaultdict(list)
        if record_hashes:
            occurrence_rows = session.execute(
                select(
                    DisclosureOccurrence.record_hash,
                    ImportRun.source,
                    ImportRun.filename,
                    DisclosureOccurrence.source_row,
                )
                .join(Disclosure, DisclosureOccurrence.record_hash == Disclosure.record_hash)
                .join(ImportRun, DisclosureOccurrence.import_file_sha256 == ImportRun.file_sha256)
                .where(
                    Disclosure.side.in_(("buy", "sell")),
                    Disclosure.quantity > 0,
                    Disclosure.trade_date.is_not(None),
                    Disclosure.person_key.is_not(None),
                    Disclosure.person_key != "",
                    Disclosure.mode_key.in_(("market purchase", "market sale")),
                )
            ).all()
            for record_hash, origin_source, origin_file, source_row in occurrence_rows:
                occurrences_by_record[record_hash].append({
                    "source": origin_source,
                    "filename": origin_file,
                    "source_row": source_row,
                })
        events = []
        for disclosure, filename in eligible_rows:
            item = _event(disclosure, filename)
            item["occurrences"] = occurrences_by_record.get(
                disclosure.record_hash, item["occurrences"]
            )
            events.append(item)
    finally:
        session.close()

    companies = defaultdict(list)
    for event in _deduplicate_exchange_rows(events):
        companies[event["company_key"]].append(event)

    latest = []
    for company_events in companies.values():
        company_events.sort(key=lambda item: (item["trade_date"], item["person_key"]))
        window = deque()
        net_by_person = defaultdict(int)
        winner = None
        index = 0

        while index < len(company_events):
            end_date = company_events[index]["trade_date"]
            while index < len(company_events) and company_events[index]["trade_date"] == end_date:
                event = company_events[index]
                window.append(event)
                sign = 1 if event["side"] == "buy" else -1
                net_by_person[event["person_key"]] += sign * int(event["quantity"])
                index += 1

            lower_bound = end_date - timedelta(days=29)
            while window and window[0]["trade_date"] < lower_bound:
                expired = window.popleft()
                sign = 1 if expired["side"] == "buy" else -1
                net_by_person[expired["person_key"]] -= sign * int(expired["quantity"])

            positive_people = {
                person: shares for person, shares in net_by_person.items() if shares > 0
            }
            if len(positive_people) < 3:
                continue

            evidence = [
                item for item in window if item["person_key"] in positive_people
            ]
            participants = {}
            for item in evidence:
                person = item["person_key"]
                participant = participants.setdefault(person, {
                    "name": item["person_name"],
                    "category": item["category"],
                    "net_shares": positive_people[person],
                    "buy_shares": 0,
                    "sell_shares": 0,
                })
                if item["side"] == "buy":
                    participant["buy_shares"] += int(item["quantity"])
                else:
                    participant["sell_shares"] += int(item["quantity"])

            purchases = [item for item in evidence if item["side"] == "buy"]
            values = [item["value"] for item in purchases]
            purchase_value = (
                str(sum(values, Decimal(0)))
                if purchases and all(value is not None for value in values)
                else None
            )
            latest_purchase = max(
                purchases,
                key=lambda item: (item["disclosure_date"] or "", item["disclosure_time"] or ""),
                default=None,
            )
            codes = {}
            for item in evidence:
                if item["source_code"]:
                    codes[item["source"]] = item["source_code"]
            winner = {
                "company_key": company_events[0]["company_key"],
                "company_name": next(
                    (item["company_name"] for item in evidence if item["company_name"]),
                    None,
                ),
                "company_codes": codes,
                "window_start": min(item["trade_date"].isoformat() for item in evidence),
                "window_end": end_date.isoformat(),
                "distinct_people": len(positive_people),
                "purchase_rows": len(purchases),
                "net_shares": sum(positive_people.values()),
                "purchase_value": purchase_value,
                "latest_disclosure_date": latest_purchase["disclosure_date"] if latest_purchase else None,
                "latest_disclosure_time": latest_purchase["disclosure_time"] if latest_purchase else None,
                "rule": "3+ distinct people with positive net market-purchase shares in a rolling 30-day window",
                "participants": sorted(participants.values(), key=lambda person: (person["name"] or "").lower()),
                "evidence": sorted(
                    evidence,
                    key=lambda item: (item["trade_date"], (item["person_name"] or "").lower()),
                ),
            }

        if winner:
            latest.append(winner)

    return sorted(
        latest,
        key=lambda alert: (
            alert["latest_disclosure_date"] or "",
            alert["latest_disclosure_time"] or "",
            alert["company_name"] or "",
        ),
        reverse=True,
    )
