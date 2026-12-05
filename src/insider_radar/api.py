"""Local-only HTTP API for the React interface."""
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from insider_radar.config import ROOT, settings
from insider_radar.db import SessionLocal
from insider_radar.models import Disclosure
from insider_radar.services.baselines import get_activity_baselines, score_alert
from insider_radar.services.clusters import get_cached_clusters, refresh_company_clusters
from insider_radar.services.company_identity import (
    get_company_identity,
    get_company_match_candidates,
    link_company_alias,
    review_company_match_candidate,
)
from insider_radar.services.context import (
    get_context_for_alert,
    get_market_performance,
    import_context_csv,
    import_market_prices_csv,
)
from insider_radar.services.dalalos import sync_insider_trades
from insider_radar.services.imports import (
    get_coverage,
    get_import_history,
    get_stats,
    import_csv,
)
from insider_radar.services.search import search_disclosures

app = FastAPI(title="India Insider Radar Local API", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Filename"],
)


class ReviewPayload(BaseModel):
    pair_key: str
    approve: bool


class LinkPayload(BaseModel):
    source: str
    source_code: str
    target_company_key: str
    display_name: Optional[str] = None


class SyncPayload(BaseModel):
    days: int = Field(default=14, ge=1, le=365)


def _summary(alert, baseline):
    priority = score_alert(alert, baseline)
    return {
        "company_key": alert["company_key"],
        "company_name": alert["company_name"],
        "company_codes": alert["company_codes"],
        "window_start": alert["window_start"],
        "window_end": alert["window_end"],
        "latest_disclosure_date": alert["latest_disclosure_date"],
        "latest_disclosure_time": alert["latest_disclosure_time"],
        "distinct_people": alert["distinct_people"],
        "purchase_rows": alert["purchase_rows"],
        "net_shares": alert["net_shares"],
        "purchase_value": alert["purchase_value"],
        "rule": alert["rule"],
        "priority": priority,
        "baseline": baseline,
        "evidence_count": len(alert["evidence"]),
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "local SQLite", "dalalos_configured": bool(settings.dalalos_api_key)}


@app.get("/api/overview")
def overview():
    alerts = get_cached_clusters()
    session = SessionLocal()
    try:
        latest_trade_date = session.scalar(
            select(func.max(Disclosure.trade_date)).where(Disclosure.trade_date <= date.today())
        )
        activity_by_month = {}
        if latest_trade_date:
            end_month = latest_trade_date.year * 12 + latest_trade_date.month - 1
            start_month = end_month - 11
            year, month_zero = divmod(start_month, 12)
            start_date = date(year, month_zero + 1, 1)
            rows = session.execute(
                select(
                    func.strftime("%Y-%m", Disclosure.trade_date),
                    Disclosure.side,
                    func.count(Disclosure.record_hash),
                )
                .where(Disclosure.trade_date >= start_date, Disclosure.trade_date <= latest_trade_date)
                .group_by(func.strftime("%Y-%m", Disclosure.trade_date), Disclosure.side)
            ).all()
            for month, side, count in rows:
                month_counts = activity_by_month.setdefault(month, {"buy": 0, "sell": 0, "other": 0})
                month_counts[side if side in ("buy", "sell") else "other"] += int(count)
            activity = []
            for offset in range(12):
                serial = start_month + offset
                year, month_zero = divmod(serial, 12)
                month = "{:04d}-{:02d}".format(year, month_zero + 1)
                counts = activity_by_month.get(month, {"buy": 0, "sell": 0, "other": 0})
                activity.append({"month": month, **counts, "total": sum(counts.values())})
        else:
            activity = []
    finally:
        session.close()
    return {
        "stats": get_stats(),
        "coverage": get_coverage(),
        "alerts": len(alerts),
        "imports": get_import_history()[:5],
        "activity": activity,
        "activity_latest_date": latest_trade_date.isoformat() if latest_trade_date else None,
    }


@app.get("/api/alerts")
def alerts(query: str = "", offset: int = 0, limit: int = 25):
    all_alerts = get_cached_clusters()
    needle = query.strip().casefold()
    if needle:
        all_alerts = [
            alert for alert in all_alerts
            if needle in (alert["company_name"] or "").casefold()
            or needle in alert["company_key"].casefold()
            or any(needle in str(code).casefold() for code in alert["company_codes"].values())
        ]
    safe_offset = max(0, offset)
    safe_limit = min(max(1, limit), 100)
    page = all_alerts[safe_offset:safe_offset + safe_limit]
    baselines = get_activity_baselines(page)
    return {
        "total": len(all_alerts),
        "offset": safe_offset,
        "limit": safe_limit,
        "records": [_summary(alert, baselines.get(alert["company_key"], {})) for alert in page],
    }


@app.get("/api/alert-detail")
def alert_detail(company_key: str):
    alert = next((item for item in get_cached_clusters() if item["company_key"] == company_key), None)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    baseline = get_activity_baselines([alert]).get(company_key, {})
    result = _summary(alert, baseline)
    result["participants"] = alert["participants"]
    result["evidence"] = alert["evidence"]
    result["context"] = get_context_for_alert(company_key, alert["window_start"], alert["window_end"])
    result["market"] = get_market_performance(company_key, alert["window_start"], alert["window_end"])
    return result


@app.get("/api/disclosures")
def disclosures(
    query: str = "",
    source: Optional[str] = None,
    side: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    offset: int = 0,
    limit: int = 50,
):
    try:
        start = date.fromisoformat(from_date) if from_date else None
        end = date.fromisoformat(to_date) if to_date else None
    except ValueError as exc:
        raise HTTPException(400, "Dates must use YYYY-MM-DD.") from exc
    if start and end and start > end:
        raise HTTPException(400, "Start date must be before end date.")
    return search_disclosures(
        query=query, source=source, side=side, from_date=start, to_date=end,
        offset=max(0, offset), limit=min(max(1, limit), 100),
    )


@app.get("/api/companies")
def companies(query: str = "", offset: int = 0, limit: int = 100):
    identity = get_company_identity(SessionLocal)
    needle = query.strip().casefold()
    aliases = [
        item for item in identity["aliases"]
        if not needle or needle in "{} {} {} {}".format(
            item["company_name"], item["source_code"], item["company_key"], item["source"]
        ).casefold()
    ]
    safe_offset = max(0, offset)
    return {
        "total": len(aliases),
        "records": aliases[safe_offset:safe_offset + min(max(1, limit), 200)],
        "companies": identity["companies"],
    }


@app.get("/api/matches")
def matches(limit: int = 100):
    return {"records": get_company_match_candidates(limit=min(max(1, limit), 200))}


@app.post("/api/matches/review")
def review_match(payload: ReviewPayload):
    try:
        status = review_company_match_candidate(payload.pair_key, payload.approve)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"status": status}


@app.post("/api/companies/link")
def link_listing(payload: LinkPayload):
    try:
        with SessionLocal.begin() as session:
            affected = link_company_alias(
                session, payload.source, payload.source_code,
                payload.target_company_key, payload.display_name,
            )
        refresh_company_clusters(affected)
        return {"status": "linked", "affected": affected}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/imports")
def imports():
    return {"records": get_import_history()}


async def _uploaded_file(request: Request):
    filename = request.headers.get("x-filename", "upload.csv")
    content = await request.body()
    if not content:
        raise HTTPException(400, "Choose a non-empty file first.")
    return filename, content


@app.post("/api/import/disclosures")
async def upload_disclosures(request: Request):
    filename, content = await _uploaded_file(request)
    try:
        return import_csv(filename, content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/import/context")
async def upload_context(request: Request):
    filename, content = await _uploaded_file(request)
    try:
        return import_context_csv(filename, content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/import/prices")
async def upload_prices(request: Request):
    filename, content = await _uploaded_file(request)
    try:
        return import_market_prices_csv(filename, content)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/sync/dalalos")
def sync_dalalos(payload: SyncPayload):
    try:
        return sync_insider_trades(days=payload.days)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/recent-disclosures")
def recent_disclosures(limit: int = 8):
    return search_disclosures(limit=min(max(1, limit), 20), offset=0)


FRONTEND_DIST = ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
