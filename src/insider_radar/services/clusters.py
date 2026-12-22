from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from typing import Callable, Dict, List, Optional

from sqlalchemy import func, select

from insider_radar.db import SessionLocal
from insider_radar.models import ClusterSnapshot, Disclosure, DisclosureOccurrence, ImportRun
from insider_radar.services.revisions import get_superseded_hashes, without_revised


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
        "person_key": without_revised(disclosure.person_key),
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


def get_latest_clusters(
    session_factory: Callable = SessionLocal,
    company_keys: Optional[List[str]] = None,
) -> List[Dict[str, object]]:
    if company_keys is not None and not company_keys:
        return []
    session = session_factory()
    try:
        query = (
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
        )
        if company_keys is not None:
            query = query.where(Disclosure.company_key.in_(company_keys))
        rows = session.execute(
            query
        ).all()
        superseded = get_superseded_hashes(session, {disclosure.company_key for disclosure, _ in rows})
        eligible_rows = [
            (disclosure, filename)
            for disclosure, filename in rows
            if disclosure.record_hash not in superseded and (
                (disclosure.side == "buy" and disclosure.mode_key == "market purchase")
                or (disclosure.side == "sell" and disclosure.mode_key == "market sale")
            )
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
                    Disclosure.record_hash.in_(record_hashes),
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
                    "name": without_revised(item["person_name"]),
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


def refresh_company_clusters(
    company_keys: List[str],
    session_factory: Callable = SessionLocal,
) -> None:
    keys = list(dict.fromkeys(company_keys))
    for offset in range(0, len(keys), 400):
        batch = keys[offset:offset + 400]
        alerts = get_latest_clusters(session_factory, batch)
        by_company = defaultdict(list)
        for alert in alerts:
            by_company[alert["company_key"]].append(alert)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        session = session_factory()
        try:
            with session.begin():
                for company_key in batch:
                    company_alerts = by_company.get(company_key, [])
                    latest_date = max(
                        (str(alert["latest_disclosure_date"]) for alert in company_alerts
                         if alert["latest_disclosure_date"]),
                        default=None,
                    )
                    snapshot = session.get(ClusterSnapshot, company_key)
                    if snapshot is None:
                        snapshot = ClusterSnapshot(company_key=company_key)
                        session.add(snapshot)
                    snapshot.alerts_json = json.dumps(
                        company_alerts, ensure_ascii=False, default=_json_default
                    )
                    snapshot.alert_count = len(company_alerts)
                    snapshot.latest_disclosure_date = latest_date
                    snapshot.updated_at = now
        finally:
            session.close()


def get_cached_clusters(session_factory: Callable = SessionLocal) -> List[Dict[str, object]]:
    session = session_factory()
    try:
        disclosure_count = session.scalar(select(func.count()).select_from(Disclosure)) or 0
        snapshot_keys = set(session.scalars(select(ClusterSnapshot.company_key)).all())
        disclosure_keys = set(session.scalars(
            select(Disclosure.company_key).distinct()
        ).all())
    finally:
        session.close()

    if disclosure_count and disclosure_keys - snapshot_keys:
        refresh_company_clusters(sorted(disclosure_keys - snapshot_keys), session_factory)

    session = session_factory()
    try:
        snapshots = session.scalars(
            select(ClusterSnapshot)
            .order_by(ClusterSnapshot.latest_disclosure_date.desc(), ClusterSnapshot.company_key)
        ).all()
        alerts = []
        for snapshot in snapshots:
            alerts.extend(json.loads(snapshot.alerts_json))
        return alerts
    finally:
        session.close()


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, tuple):
        return list(value)
    raise TypeError("Unsupported cluster snapshot value: {}".format(type(value).__name__))
