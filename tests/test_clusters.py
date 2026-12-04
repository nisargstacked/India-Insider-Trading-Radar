from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Disclosure, ImportRun
from insider_radar.services.clusters import get_latest_clusters


def make_sessions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def add_run(session, file_hash, source, filename):
    session.add(ImportRun(
        file_sha256=file_hash,
        source=source,
        filename=filename,
        imported_at="2026-09-01T00:00:00+00:00",
        total_rows=1,
    ))


def add_trade(session, file_hash, source, code, person, trade_day, side="buy", quantity=100, mode="Market Purchase"):
    session.add(Disclosure(
        record_hash="{}-{}-{}-{}".format(source, person, side, trade_day.isoformat()),
        import_file_sha256=file_hash,
        source=source,
        source_code=code,
        company_name="Alpha Industries",
        company_key="alpha industries",
        person_name=person,
        person_key=person.lower(),
        category="Director",
        transaction_type="Buy" if side == "buy" else "Sale",
        side=side,
        mode=mode,
        mode_key=mode.lower(),
        trade_date=trade_day,
        disclosure_date=trade_day.isoformat(),
        disclosure_time=None,
        disclosure_precision="date",
        quantity=quantity,
        value=Decimal(quantity * 20),
        source_row=2,
        xbrl_link="",
        raw_json="{}",
    ))


def test_three_people_with_net_buys_create_explainable_cluster():
    sessions = make_sessions()
    with sessions.begin() as session:
        add_run(session, "a" * 64, "BSE", "bse.csv")
        for index, person in enumerate(("One", "Two", "Three")):
            add_trade(session, "a" * 64, "BSE", "500001", person, date(2026, 8, 1) + timedelta(days=index * 10))
    alerts = get_latest_clusters(sessions)
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["distinct_people"] == 3
    assert alert["net_shares"] == 300
    assert len(alert["evidence"]) == 3
    assert "rolling 30-day" in alert["rule"]


def test_market_sales_reduce_net_and_cross_exchange_duplicates_count_once():
    sessions = make_sessions()
    with sessions.begin() as session:
        add_run(session, "a" * 64, "BSE", "bse.csv")
        add_run(session, "c" * 64, "NSE", "nse.csv")
        trade_day = date(2026, 8, 1)
        for person in ("One", "Two", "Three"):
            add_trade(session, "a" * 64, "BSE", "500001", person, trade_day)
            add_trade(session, "c" * 64, "NSE", "ALPHA", person, trade_day)
        add_trade(session, "a" * 64, "BSE", "500001", "One", trade_day + timedelta(days=1), side="sell", quantity=25, mode="Market Sale")
    alerts = get_latest_clusters(sessions)
    assert len(alerts) == 1
    assert alerts[0]["distinct_people"] == 3
    assert alerts[0]["net_shares"] == 275
    assert len(alerts[0]["evidence"]) == 4
    cross_exchange = next(item for item in alerts[0]["evidence"] if item["person_name"] == "One" and item["side"] == "buy")
    assert {origin["source"] for origin in cross_exchange["occurrences"]} == {"BSE", "NSE"}


def test_activity_outside_rolling_window_does_not_create_cluster():
    sessions = make_sessions()
    with sessions.begin() as session:
        add_run(session, "a" * 64, "BSE", "bse.csv")
        add_trade(session, "a" * 64, "BSE", "500001", "One", date(2026, 8, 1))
        add_trade(session, "a" * 64, "BSE", "500001", "Two", date(2026, 8, 31))
        add_trade(session, "a" * 64, "BSE", "500001", "Three", date(2026, 8, 31))
    assert get_latest_clusters(sessions) == []


def test_cached_snapshots_update_only_requested_company():
    from insider_radar.models import ClusterSnapshot
    from insider_radar.services.clusters import get_cached_clusters, refresh_company_clusters

    sessions = make_sessions()
    with sessions.begin() as session:
        add_run(session, "a" * 64, "BSE", "bse.csv")
        for index, person in enumerate(("One", "Two", "Three")):
            add_trade(session, "a" * 64, "BSE", "500001", person, date(2026, 8, 1) + timedelta(days=index))
    refresh_company_clusters(["alpha industries"], sessions)
    cached = get_cached_clusters(sessions)
    assert len(cached) == 1
    with sessions() as session:
        snapshot = session.get(ClusterSnapshot, "alpha industries")
        assert snapshot.alert_count == 1
        original_timestamp = snapshot.updated_at
    refresh_company_clusters(["unrelated"], sessions)
    with sessions() as session:
        snapshot = session.get(ClusterSnapshot, "alpha industries")
        assert snapshot.updated_at == original_timestamp
