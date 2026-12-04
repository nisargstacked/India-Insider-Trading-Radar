from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Disclosure, ImportRun
from insider_radar.services.baselines import get_activity_baselines, score_alert


def make_sessions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def add_buy(session, file_hash, person, trade_date):
    session.add(Disclosure(
        record_hash="{}-{}".format(person, trade_date.isoformat()),
        import_file_sha256=file_hash,
        source="BSE",
        source_code="500001",
        company_name="Alpha Industries",
        company_key="bse:500001",
        person_name=person,
        person_key=person.lower(),
        category="Director",
        transaction_type="Buy",
        side="buy",
        mode="Market Purchase",
        mode_key="market purchase",
        trade_date=trade_date,
        disclosure_date=trade_date.isoformat(),
        disclosure_time=None,
        disclosure_precision="date",
        quantity=100,
        value=Decimal("2000"),
        source_row=2,
        xbrl_link="",
        raw_json="{}",
    ))


def test_baseline_reports_prior_year_peak_net_buyers():
    sessions = make_sessions()
    with sessions.begin() as session:
        session.add(ImportRun(
            file_sha256="a" * 64,
            source="BSE",
            filename="bse.csv",
            imported_at="now",
            total_rows=2,
        ))
        add_buy(session, "a" * 64, "One", date(2025, 9, 1))
        add_buy(session, "a" * 64, "Two", date(2025, 9, 5))

    result = get_activity_baselines(
        [{"company_key": "bse:500001", "window_start": "2026-09-10"}],
        sessions,
    )["bse:500001"]
    assert result["baseline_available"] is True
    assert result["prior_365d_peak_buyers"] == 2


def test_priority_score_explains_points_and_withholds_rarity_without_history():
    alert = {
        "distinct_people": 4,
        "evidence": [
            {
                "person_name": "A",
                "trade_date": "2026-09-01",
                "quantity": 100,
                "mode": "Market Purchase",
                "disclosure_date": "2026-09-02",
                "source_code": "500001",
            }
        ],
    }
    scored = score_alert(alert, {
        "baseline_available": False,
        "prior_365d_peak_buyers": 0,
    })
    assert scored["score"] == 55
    assert scored["breakdown"] == {
        "participation": 25,
        "historical_rarity": 0,
        "evidence_completeness": 30,
    }
    assert "no rarity points" in scored["explanations"][1]
