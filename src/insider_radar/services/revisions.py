"""Find filings that a later revised filing corrects.

Exchanges mark a revision but do not link it to its original, so the pair is inferred.
Stored disclosures are never changed; superseded ones are only left out of calculations.
"""
from collections import defaultdict
import json
import re
from typing import Iterable, Set

from sqlalchemy import or_, select

from insider_radar.models import Disclosure

PRIOR_FIELDS = (
    "Number of Securities held Prior to acquisition/Disposed",
    "NO. OF SECURITY (PRIOR)",
    "SecuritiesHeldPriorToAcquisitionOrDisposalNumberOfSecurity",
)
POST_FIELDS = (
    "Number of Securities held Post acquisition/Disposed/Pledge etc",
    "NO. OF SECURITY (POST)",
    "SecuritiesHeldPostAcquistionOrDisposalNumberOfSecurity",
)


def without_revised(name: str) -> str:
    """BSE marks a revised filing by adding "Revised" to the person's name."""
    return re.sub(r"\s+\(?revised\)?$", "", name or "", flags=re.IGNORECASE)


def _is_revision(record: Disclosure, raw: dict) -> bool:
    return record.person_key.endswith(" revised") or raw.get("RevisedFilling", "").lower() == "true"


def _match_score(revision, original) -> int:
    """0 when the two filings do not look like the same trade."""
    (new, new_raw), (old, old_raw) = revision, original

    def same_holding(fields):
        value = next((new_raw[name] for name in fields if new_raw.get(name)), None)
        return value is not None and value in [old_raw.get(name) for name in fields]

    same_day = new.trade_date is not None and (new.trade_date, new.side) == (old.trade_date, old.side)
    quantity = new.quantity is not None and new.quantity == old.quantity
    prior, post = same_holding(PRIOR_FIELDS), same_holding(POST_FIELDS)
    if not (same_day and (quantity or prior or post)) and not (quantity and prior and post):
        return 0
    return 2 * same_day + 2 * quantity + prior + post + (new.mode_key == old.mode_key)


def get_superseded_hashes(session, company_keys: Iterable[str]) -> Set[str]:
    company_keys = list(company_keys)
    revised_people = select(Disclosure.company_key).where(
        Disclosure.company_key.in_(company_keys),
        or_(
            Disclosure.person_key.like("% revised"),
            Disclosure.raw_json.like('%"RevisedFilling": "true"%'),
        ),
    )
    people = defaultdict(list)
    for record in session.scalars(select(Disclosure).where(
        Disclosure.company_key.in_(revised_people), Disclosure.person_key.is_not(None),
    )):
        person = (record.source, record.company_key, without_revised(record.person_key))
        people[person].append((record, json.loads(record.raw_json)))

    superseded = set()
    for filings in people.values():
        matches = []
        for revision in filings:
            if not _is_revision(*revision):
                continue
            revised_on = revision[0].disclosure_date or ""
            for original in filings:
                filed_on = original[0].disclosure_date or ""
                # A revision may itself be revised, but only by a later filing.
                if filed_on > revised_on or (_is_revision(*original) and filed_on == revised_on):
                    continue
                score = _match_score(revision, original)
                if score:
                    matches.append((revised_on, -score, revision[0].record_hash, original[0].record_hash))
        used = set()
        # Oldest revision first, best match first; each revision replaces one filing.
        for _, _, revision_hash, original_hash in sorted(matches):
            if revision_hash not in used and original_hash not in superseded:
                used.add(revision_hash)
                superseded.add(original_hash)
    return superseded
