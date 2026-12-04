from datetime import datetime, timezone
from typing import Optional, List, Tuple, Dict

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from insider_radar.importers.common import company_key as normalized_company_key, key as normalize_key
from insider_radar.models import Company, CompanyAlias, CompanyMatchCandidate, Disclosure


def resolve_company_key(
    session: Session,
    source: str,
    source_code: str,
    company_name: str,
    isin: Optional[str] = None,
) -> str:
    if source not in {"NSE", "BSE"}:
        raise ValueError("source must be NSE or BSE")
    code = source_code.strip()
    if code:
        alias = session.get(CompanyAlias, (source, code))
        if alias is None:
            alias = next(
                (
                    item for item in session.new
                    if isinstance(item, CompanyAlias)
                    and item.source == source
                    and item.source_code == code
                ),
                None,
            )
        if alias is not None:
            return alias.company_key

    if isin:
        isin = isin.strip().upper()
        company = session.scalars(select(Company).where(Company.isin == isin)).first()
        canonical_key = company.company_key if company else "isin:" + isin
    else:
        listing_id = code.upper() if code else normalized_company_key(company_name, code, source)
        canonical_key = source.lower() + ":" + listing_id
        company = session.get(Company, canonical_key)
        if company is None:
            company = next(
                (item for item in session.new
                 if isinstance(item, Company) and item.company_key == canonical_key),
                None,
            )

    if company is None:
        company = next(
            (item for item in session.new
             if isinstance(item, Company) and item.company_key == canonical_key),
            None,
        )

    if company is None:
        company = Company(
            company_key=canonical_key,
            display_name=company_name.strip() or canonical_key,
            isin=isin,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        session.add(company)

    if code:
        session.add(
            CompanyAlias(
                source=source,
                source_code=code,
                company_key=canonical_key,
                observed_name=company_name.strip() or None,
                link_method="isin" if isin else "exchange_code",
            )
        )
    return canonical_key


def link_company_alias(
    session: Session,
    source: str,
    source_code: str,
    target_company_key: str,
    display_name: Optional[str] = None,
) -> List[str]:
    """Manually map an exchange listing to a canonical company and update its disclosures."""
    if source not in {"NSE", "BSE"}:
        raise ValueError("source must be NSE or BSE")
    code = source_code.strip()
    if not code:
        raise ValueError("source_code is required")

    target = session.get(Company, target_company_key)
    if target is None:
        target = next(
            (item for item in session.new
             if isinstance(item, Company) and item.company_key == target_company_key),
            None,
        )
    if target is None:
        target = Company(
            company_key=target_company_key,
            display_name=display_name or target_company_key,
            isin=None,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        session.add(target)

    alias = session.get(CompanyAlias, (source, code))
    if alias is None:
        alias = next(
            (
                item for item in session.new
                if isinstance(item, CompanyAlias)
                and item.source == source
                and item.source_code == code
            ),
            None,
        )
    old_key = alias.company_key if alias else None
    if alias is None:
        alias = CompanyAlias(
            source=source,
            source_code=code,
            company_key=target_company_key,
            observed_name=display_name,
            link_method="manual",
        )
        session.add(alias)
    else:
        alias.company_key = target_company_key
        alias.link_method = "manual"

    session.flush()
    filters = [Disclosure.source == source, Disclosure.source_code == code]
    if old_key:
        filters.append(Disclosure.company_key == old_key)
    session.execute(
        update(Disclosure)
        .where(*filters)
        .values(company_key=target_company_key)
    )
    return sorted({key for key in (old_key, target_company_key) if key})


def _match_name(value: str) -> str:
    suffixes = {"limited", "ltd", "private", "pvt", "company", "co", "corporation", "corp"}
    return " ".join(part for part in normalize_key(value).split() if part not in suffixes)


def refresh_company_match_candidates(
    touched_aliases: List[Tuple[str, str]],
    session_factory,
) -> int:
    touched = set(touched_aliases)
    if not touched:
        return 0
    session = session_factory()
    added = 0
    try:
        with session.begin():
            aliases = session.scalars(select(CompanyAlias)).all()
            by_name = {}
            by_code = {(alias.source, alias.source_code): alias for alias in aliases}
            for alias in aliases:
                normalized = _match_name(alias.observed_name or "")
                if normalized:
                    by_name.setdefault((alias.source, normalized), []).append(alias)

            pending_keys = set()
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for source, code in touched:
                alias = by_code.get((source, code))
                if alias is None:
                    continue
                normalized = _match_name(alias.observed_name or "")
                if not normalized:
                    continue
                other_source = "BSE" if source == "NSE" else "NSE"
                for other in by_name.get((other_source, normalized), []):
                    if alias.company_key == other.company_key:
                        continue
                    left, right = (alias, other) if source == "BSE" else (other, alias)
                    pair_key = "{}:{}|{}:{}".format(
                        left.source, left.source_code, right.source, right.source_code
                    )
                    if pair_key in pending_keys or session.get(CompanyMatchCandidate, pair_key):
                        continue
                    pending_keys.add(pair_key)
                    session.add(CompanyMatchCandidate(
                        pair_key=pair_key,
                        left_source=left.source,
                        left_code=left.source_code,
                        left_name=left.observed_name or "",
                        right_source=right.source,
                        right_code=right.source_code,
                        right_name=right.observed_name or "",
                        normalized_name=normalized,
                        status="pending",
                        created_at=now,
                    ))
                    added += 1
        return added
    finally:
        session.close()


def get_company_match_candidates(
    status: str = "pending",
    limit: int = 100,
    session_factory=None,
) -> List[Dict[str, object]]:
    if session_factory is None:
        from insider_radar.db import SessionLocal
        session_factory = SessionLocal
    session = session_factory()
    try:
        rows = session.scalars(
            select(CompanyMatchCandidate)
            .where(CompanyMatchCandidate.status == status)
            .order_by(CompanyMatchCandidate.created_at, CompanyMatchCandidate.pair_key)
            .limit(min(max(int(limit), 1), 500))
        ).all()
        return [
            {
                "pair_key": row.pair_key,
                "left_source": row.left_source,
                "left_code": row.left_code,
                "left_name": row.left_name,
                "right_source": row.right_source,
                "right_code": row.right_code,
                "right_name": row.right_name,
                "normalized_name": row.normalized_name,
                "status": row.status,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    finally:
        session.close()


def review_company_match_candidate(
    pair_key: str,
    approve: bool,
    session_factory=None,
) -> str:
    if session_factory is None:
        from insider_radar.db import SessionLocal
        session_factory = SessionLocal
    affected = []
    session = session_factory()
    try:
        with session.begin():
            candidate = session.get(CompanyMatchCandidate, pair_key)
            if candidate is None:
                raise ValueError("Company match candidate was not found.")
            if candidate.status != "pending":
                return candidate.status
            if approve:
                left = session.get(CompanyAlias, (candidate.left_source, candidate.left_code))
                if left is None:
                    raise ValueError("The source listing no longer exists.")
                affected = link_company_alias(
                    session,
                    candidate.right_source,
                    candidate.right_code,
                    left.company_key,
                    candidate.left_name,
                )
                candidate.status = "approved"
            else:
                candidate.status = "rejected"
            candidate.reviewed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            status = candidate.status
    finally:
        session.close()
    if affected:
        from insider_radar.services.clusters import refresh_company_clusters
        refresh_company_clusters(affected, session_factory)
    return status



def get_company_identity(session_factory):
    session = session_factory()
    try:
        rows = session.execute(
            select(CompanyAlias, Company.display_name, Company.isin)
            .join(Company, CompanyAlias.company_key == Company.company_key)
            .order_by(Company.display_name, CompanyAlias.source, CompanyAlias.source_code)
        ).all()
        aliases = [
            {
                "source": alias.source,
                "source_code": alias.source_code,
                "company_key": alias.company_key,
                "company_name": alias.observed_name or display_name,
                "link_method": alias.link_method,
                "isin": isin,
            }
            for alias, display_name, isin in rows
        ]
        companies = session.scalars(
            select(Company).order_by(Company.display_name, Company.company_key)
        ).all()
        return {
            "aliases": aliases,
            "companies": [
                {
                    "company_key": company.company_key,
                    "display_name": company.display_name,
                    "isin": company.isin,
                }
                for company in companies
            ],
        }
    finally:
        session.close()
