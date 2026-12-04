from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Disclosure, ImportRun
from insider_radar.services.search import search_disclosures


def test_search_filters_and_returns_source_provenance():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with sessions.begin() as session:
        session.add(ImportRun(
            file_sha256="a" * 64,
            source="BSE",
            filename="bse-export.csv",
            imported_at="2026-09-01T00:00:00+00:00",
            total_rows=1,
        ))
        session.add(Disclosure(
            record_hash="b" * 64,
            import_file_sha256="a" * 64,
            source="BSE",
            source_code="500001",
            company_name="Alpha Industries",
            company_key="alpha industries",
            person_name="A Person",
            person_key="a person",
            transaction_type="Buy",
            side="buy",
            mode="Market Purchase",
            mode_key="market purchase",
            trade_date=date(2026, 8, 17),
            disclosure_date="2026-08-18",
            disclosure_time=None,
            disclosure_precision="date",
            quantity=125,
            value=2500,
            source_row=2,
            xbrl_link="",
            raw_json="{\"Company\": \"Alpha Industries\"}",
        ))

    result = search_disclosures(
        query="Alpha",
        source="BSE",
        side="buy",
        from_date=date(2026, 8, 1),
        to_date=date(2026, 8, 31),
        session_factory=sessions,
    )
    assert result["total"] == 1
    record = result["records"][0]
    assert record["company"] == "Alpha Industries"
    assert record["filename"] == "bse-export.csv"
    assert record["source_row"] == 2
