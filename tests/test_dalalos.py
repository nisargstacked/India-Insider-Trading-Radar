from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Company, CompanyAlias, Disclosure, DisclosureOccurrence, ImportRun
from insider_radar.services.dalalos import sync_insider_trades


def make_sessions():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def sample_payload():
    return {
        "rows": [{
            "isin": "INE000A01000",
            "nse_symbol": "ALPHA",
            "name": "Alpha Industries Limited",
            "person_name": "A Person",
            "person_category": "promoter_director",
            "category_raw": "Promoter and Director",
            "side": "buy",
            "shares": 100,
            "value_inr": 25000,
            "mode": "market",
            "trade_from": "2026-11-20",
            "trade_to": "2026-11-20",
            "reported_on": "2026-11-21",
            "source": "bse-formc",
        }],
        "from_date": "2026-11-20",
        "to_date": "2026-12-04",
        "coverage_note": "BSE disclosures",
        "cached_at": "2026-12-04T12:00:00Z",
    }


def test_sync_normalizes_dalalos_rows_and_is_idempotent(tmp_path):
    sessions = make_sessions()
    with sessions.begin() as session:
        session.add(Company(company_key="nse:ALPHA", display_name="Alpha Industries", created_at="now"))
        session.add(CompanyAlias(source="NSE", source_code="ALPHA", company_key="nse:ALPHA", observed_name="Alpha Industries Limited", link_method="exchange_code"))

    def fetcher(days, api_key):
        assert days == 14
        assert api_key is None
        return sample_payload()

    first = sync_insider_trades(14, sessions, tmp_path, fetcher=fetcher)
    second = sync_insider_trades(14, sessions, tmp_path, fetcher=fetcher)
    assert first["status"] == "imported"
    assert first["added"] == 1
    assert second["status"] == "already imported"
    with sessions() as session:
        disclosure = session.scalars(select(Disclosure)).one()
        assert disclosure.source == "BSE"
        assert disclosure.company_key == "nse:ALPHA"
        assert disclosure.side == "buy"
        assert disclosure.mode_key == "market purchase"
        assert disclosure.quantity == 100
        assert session.scalars(select(DisclosureOccurrence)).one().source_row == 1
        assert session.scalars(select(ImportRun)).one().source == "BSE"


def test_sync_deduplicates_overlapping_api_windows(tmp_path):
    sessions = make_sessions()
    with sessions.begin() as session:
        session.add(Company(company_key="nse:ALPHA", display_name="Alpha Industries", created_at="now"))
        session.add(CompanyAlias(source="NSE", source_code="ALPHA", company_key="nse:ALPHA", observed_name="Alpha Industries Limited", link_method="exchange_code"))

    payloads = [sample_payload(), sample_payload()]
    new_row = dict(payloads[1]["rows"][0])
    new_row.update({"person_name": "Another Person", "shares": 50, "trade_from": "2026-12-03", "trade_to": "2026-12-03"})
    payloads[1]["rows"].append(new_row)
    payloads[1] = dict(payloads[1], to_date="2026-12-05")
    def fetcher(days, api_key):
        return payloads.pop(0)

    first = sync_insider_trades(14, sessions, tmp_path, fetcher=fetcher)
    second = sync_insider_trades(14, sessions, tmp_path, fetcher=fetcher)
    assert first["added"] == 1
    assert second["added"] == 1
    assert second["duplicates"] == 1
    with sessions() as session:
        assert len(session.scalars(select(Disclosure)).all()) == 2
        assert len(session.scalars(select(DisclosureOccurrence)).all()) == 3


def test_fetch_requests_all_trade_categories_and_rejects_truncated_response(monkeypatch):
    import json
    from urllib.request import Request
    import pytest
    from insider_radar.services import dalalos

    captured = {}
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({
                "status": "success",
                "cached_at": "2026-12-04T12:00:00Z",
                "data": {
                    "results": [{"person_name": "A Person"}],
                    "from_date": "2026-11-20",
                    "to_date": "2026-12-04",
                    "total_matched": 501,
                    "truncated": True,
                },
            }).encode()

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(dalalos, "urlopen", fake_urlopen)
    with pytest.raises(ValueError, match="truncated"):
        dalalos.fetch_insider_trades(days=14, api_key="test-key")
    request = captured["request"]
    assert isinstance(request, Request)
    assert "category=all" in request.full_url
    assert "limit=500" in request.full_url
    assert request.get_header("Authorization") == "Bearer test-key"
    assert captured["timeout"] == 30


def test_fetch_requires_local_api_key():
    import pytest
    from insider_radar.services.dalalos import fetch_insider_trades

    with pytest.raises(ValueError, match="DALALOS_API_KEY"):
        fetch_insider_trades(days=14, api_key="")
