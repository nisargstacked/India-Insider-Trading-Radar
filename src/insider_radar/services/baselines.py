from collections import defaultdict, deque
from datetime import date, timedelta
from typing import Callable, Dict, List

from sqlalchemy import func, select

from insider_radar.db import SessionLocal
from insider_radar.models import Disclosure
from insider_radar.services.revisions import get_superseded_hashes, without_revised


def get_activity_baselines(
    alerts: List[Dict[str, object]],
    session_factory: Callable = SessionLocal,
) -> Dict[str, Dict[str, object]]:
    if not alerts:
        return {}

    cutoffs = {
        str(alert["company_key"]): date.fromisoformat(str(alert["window_start"]))
        for alert in alerts
    }
    keys = list(cutoffs)
    earliest_query = min(cutoffs.values()) - timedelta(days=394)
    session = session_factory()
    try:
        first_dates = dict(session.execute(
            select(Disclosure.company_key, func.min(Disclosure.trade_date))
            .where(
                Disclosure.company_key.in_(keys),
                Disclosure.trade_date.is_not(None),
            )
            .group_by(Disclosure.company_key)
        ).all())
        rows = session.execute(
            select(
                Disclosure.company_key,
                Disclosure.person_key,
                Disclosure.trade_date,
                Disclosure.side,
                Disclosure.mode_key,
                Disclosure.quantity,
                Disclosure.source,
                Disclosure.record_hash,
            )
            .where(
                Disclosure.company_key.in_(keys),
                Disclosure.trade_date >= earliest_query,
                Disclosure.trade_date < max(cutoffs.values()),
                Disclosure.person_key.is_not(None),
                Disclosure.person_key != "",
                Disclosure.quantity > 0,
                Disclosure.mode_key.in_(("market purchase", "market sale")),
                Disclosure.side.in_(("buy", "sell")),
            )
            .order_by(Disclosure.source, Disclosure.trade_date)
        ).all()
        superseded = get_superseded_hashes(session, keys)
    finally:
        session.close()

    grouped = defaultdict(lambda: {"BSE": [], "NSE": []})
    for company_key, person_key, trade_date, side, mode_key, quantity, source, record_hash in rows:
        if record_hash in superseded:
            continue
        person_key = without_revised(person_key)
        if (side == "buy" and mode_key != "market purchase") or (
            side == "sell" and mode_key != "market sale"
        ):
            continue
        event_key = (company_key, person_key, trade_date, side, mode_key, quantity)
        grouped[event_key][source].append({
            "company": company_key,
            "person": person_key,
            "date": trade_date,
            "side": side,
            "quantity": int(quantity),
        })

    by_company = defaultdict(list)
    for sources in grouped.values():
        paired = min(len(sources["BSE"]), len(sources["NSE"]))
        for event in sources["BSE"]:
            by_company[event["company"]].append(event)
        for event in sources["NSE"][paired:]:
            by_company[event["company"]].append(event)

    results = {}
    for company_key, cutoff in cutoffs.items():
        baseline_start = cutoff - timedelta(days=365)
        available_from = first_dates.get(company_key)
        available_days = (
            max(0, (cutoff - available_from).days)
            if available_from is not None else 0
        )
        relevant = [
            event for event in by_company.get(company_key, [])
            if baseline_start - timedelta(days=29) <= event["date"] < cutoff
        ]
        relevant.sort(key=lambda event: (event["date"], event["person"]))
        window = deque()
        net_by_person = defaultdict(int)
        peak_people = 0
        index = 0
        evaluation_dates = sorted(
            {event["date"] for event in relevant if event["date"] >= baseline_start}
            | {baseline_start}
        )
        for end_date in evaluation_dates:
            while index < len(relevant) and relevant[index]["date"] <= end_date:
                event = relevant[index]
                window.append(event)
                sign = 1 if event["side"] == "buy" else -1
                net_by_person[event["person"]] += sign * event["quantity"]
                index += 1
            lower_bound = end_date - timedelta(days=29)
            while window and window[0]["date"] < lower_bound:
                expired = window.popleft()
                sign = 1 if expired["side"] == "buy" else -1
                net_by_person[expired["person"]] -= sign * expired["quantity"]
            peak_people = max(
                peak_people,
                sum(1 for amount in net_by_person.values() if amount > 0),
            )

        results[company_key] = {
            "available_history_days": min(365, available_days),
            "baseline_available": available_days >= 365,
            "prior_365d_peak_buyers": peak_people,
            "comparison": (
                "No qualifying market-purchase activity in the observed prior year."
                if peak_people == 0
                else "Maximum {} net-positive market buyers in any observed 30-day window during the prior year.".format(
                    peak_people
                )
            ),
        }
    return results


def score_alert(alert: Dict[str, object], baseline: Dict[str, object]) -> Dict[str, object]:
    """Rules-based review priority; not a probability or finding of misconduct."""
    participants = int(alert["distinct_people"])
    participation_points = min(40, 20 + max(0, participants - 3) * 5)

    prior_peak = int(baseline.get("prior_365d_peak_buyers", 0))
    baseline_available = bool(baseline.get("baseline_available"))
    if not baseline_available:
        rarity_points = 0
        rarity_reason = "Insufficient observed history for a one-year comparison; no rarity points."
    elif prior_peak == 0:
        rarity_points = 30
        rarity_reason = "No qualifying market-purchase activity in the observed prior year."
    elif participants > prior_peak:
        rarity_points = min(30, round(30 * (participants / prior_peak - 1)))
        rarity_reason = "Current participant count exceeds the prior-year 30-day peak."
    else:
        rarity_points = 0
        rarity_reason = "Current participant count is at or below the prior-year 30-day peak."

    fields = ("person_name", "trade_date", "quantity", "mode", "disclosure_date", "source_code")
    evidence = alert.get("evidence", [])
    present = sum(
        bool(row.get(field))
        for row in evidence
        for field in fields
    )
    possible = len(evidence) * len(fields)
    evidence_points = round(30 * present / possible) if possible else 0

    explanations = [
        "{} points for {} distinct participants.".format(participation_points, participants),
        "{} points for historical rarity. {}".format(rarity_points, rarity_reason),
        "{} points for source-field completeness ({} of {} fields present).".format(
            evidence_points, present, possible
        ),
    ]
    return {
        "score": min(100, participation_points + rarity_points + evidence_points),
        "label": "Review priority",
        "breakdown": {
            "participation": participation_points,
            "historical_rarity": rarity_points,
            "evidence_completeness": evidence_points,
        },
        "explanations": explanations,
        "disclaimer": "Rules-based triage only; not a probability of misconduct or an investment recommendation.",
    }
