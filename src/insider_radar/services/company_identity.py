from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from insider_radar.importers.common import company_key as normalized_company_key
from insider_radar.models import Company, CompanyAlias, Disclosure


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
) -> None:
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
