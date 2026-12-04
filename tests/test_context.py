from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Company, CompanyAlias
from insider_radar.services.context import get_context_for_alert, import_context_csv


def make_sessions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_context_import_is_deduplicated_and_attached_to_company():
    sessions = make_sessions()
    with sessions.begin() as session:
        session.add(Company(company_key="bse:500001", display_name="Alpha", created_at="now"))
        session.add(CompanyAlias(source="BSE", source_code="500001", company_key="bse:500001", observed_name="Alpha", link_method="exchange_code"))
    csv_data = b"exchange,company_code,event_date,event_type,summary,source_url\nBSE,500001,2026-08-10,Results,Board approved results,https://example.com/results\n"
    first = import_context_csv("events.csv", csv_data, sessions)
    second = import_context_csv("events-copy.csv", csv_data, sessions)
    assert first["added"] == 1
    assert second["duplicates"] == 1
    events = get_context_for_alert("bse:500001", "2026-08-01", "2026-08-30", sessions)
    assert len(events) == 1
    assert events[0]["event_type"] == "Results"
    assert events[0]["source_row"] == 2


def test_context_import_skips_unknown_listing_and_rejects_http_url():
    sessions = make_sessions()
    csv_data = b"exchange,company_code,event_date,event_type,summary,source_url\nBSE,missing,2026-08-10,Results,No alias,\nBSE,missing,2026-08-11,Results,Bad URL,http://example.com\n"
    result = import_context_csv("events.csv", csv_data, sessions)
    assert result["added"] == 0
    assert result["invalid"] == 2


def test_market_price_import_and_alert_window_performance():
    from insider_radar.services.context import get_market_performance, import_market_prices_csv

    sessions = make_sessions()
    with sessions.begin() as session:
        session.add(Company(company_key="bse:500001", display_name="Alpha", created_at="now"))
        session.add(CompanyAlias(source="BSE", source_code="500001", company_key="bse:500001", observed_name="Alpha", link_method="exchange_code"))
    data = b"exchange,company_code,trade_date,close,nifty50_close\nBSE,500001,2026-08-01,100,25000\nBSE,500001,2026-08-30,110,25500\n"
    result = import_market_prices_csv("prices.csv", data, sessions)
    assert result["added"] == 2
    performance = get_market_performance("bse:500001", "2026-08-01", "2026-08-30", sessions)
    assert round(performance["stock_return_pct"], 1) == 10.0
    assert round(performance["nifty50_return_pct"], 1) == 2.0
    assert round(performance["relative_return_pct"], 1) == 8.0
