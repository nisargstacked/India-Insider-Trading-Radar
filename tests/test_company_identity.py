from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Company, CompanyAlias, Disclosure, ImportRun
from insider_radar.services.company_identity import link_company_alias, resolve_company_key


def make_sessions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_same_exchange_code_keeps_identity_when_name_changes():
    sessions = make_sessions()
    with sessions.begin() as session:
        first = resolve_company_key(session, "BSE", "500001", "Alpha Limited")
    with sessions.begin() as session:
        second = resolve_company_key(session, "BSE", "500001", "Alpha Industries Ltd")
    assert first == second


def test_manual_link_updates_existing_disclosure_to_canonical_company():
    sessions = make_sessions()
    with sessions.begin() as session:
        session.add_all([
            Company(company_key="alpha", display_name="Alpha Industries", created_at="now"),
            Company(company_key="beta", display_name="Beta Holdings", created_at="now"),
            ImportRun(
                file_sha256="a" * 64,
                source="NSE",
                filename="nse.csv",
                imported_at="now",
                total_rows=1,
            ),
            CompanyAlias(
                source="NSE",
                source_code="BETA",
                company_key="beta",
                observed_name="Beta Holdings",
                link_method="exchange_code",
            ),
            Disclosure(
                record_hash="b" * 64,
                import_file_sha256="a" * 64,
                source="NSE",
                source_code="BETA",
                company_name="Beta Holdings",
                company_key="beta",
                person_name="Person",
                person_key="person",
                source_row=2,
                raw_json="{}",
            ),
        ])
    with sessions.begin() as session:
        link_company_alias(session, "NSE", "BETA", "alpha", "Alpha Industries")
    with sessions() as session:
        record = session.get(Disclosure, "b" * 64)
        alias = session.get(CompanyAlias, ("NSE", "BETA"))
        assert record.company_key == "alpha"
        assert alias.company_key == "alpha"
        assert alias.link_method == "manual"



def test_same_name_on_two_exchanges_stays_separate_until_manually_linked():
    sessions = make_sessions()
    with sessions.begin() as session:
        bse_key = resolve_company_key(session, "BSE", "500001", "Alpha Industries")
        nse_key = resolve_company_key(session, "NSE", "ALPHA", "Alpha Industries")
        assert bse_key != nse_key
    with sessions.begin() as session:
        link_company_alias(session, "NSE", "ALPHA", bse_key, "Alpha Industries")
    with sessions() as session:
        assert resolve_company_key(session, "NSE", "ALPHA", "Alpha Industries") == bse_key
