# India Insider Radar

Local tool for analyzing public NSE and BSE insider disclosures. Alerts are review leads, not proof of wrongdoing or investment advice.

## Run locally

```sh
python -m pip install '.[dev]'
cp .env.example .env   # optional; configure only settings you need
alembic upgrade head
PYTHONPATH=src streamlit run src/insider_radar/ui.py
```

### React interface

The local React dashboard uses the same SQLite database through a small local API. Install the project dependencies above, then in two terminals run:

```sh
PYTHONPATH=src .venv/bin/python -m uvicorn insider_radar.api:app --host 127.0.0.1 --port 8000
```

```sh
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. To run the built interface from the local API instead, run `npm run build` in `frontend`, then start Uvicorn; the API serves `frontend/dist` on `http://127.0.0.1:8000`.

The app uses `data/insider_radar_v2.sqlite3`, separate from the original prototype database. Raw disclosure imports are archived under `data/raw/`.

## What the app does

- Imports NSE/BSE disclosure CSVs and preserves source-file/row provenance.
- Offers a user-triggered DalalOS REST sync for recent BSE insider trades. Set `DALALOS_API_KEY` in the ignored local `.env` first. The connector checks for truncated responses and will not import a partial response.
- Stores normalized disclosures once while retaining duplicate source occurrences; matching API records are checked against existing BSE rows.
- Keeps listings separate by exchange code unless linked using ISIN or manual review. Exact-name matches create suggestions only; they are never auto-merged.
- Refreshes cached cluster alerts only for companies touched by an import or identity change. The first migration backfills snapshots once.
- Shows a transparent rolling 30-calendar-day rule: at least 3 distinct people with positive net market-purchase shares. Market sales reduce a person's net shares; unknown, off-market, pledge, gift, and ESOP activity do not count.
- Compares activity with the prior 365 days where enough imported history exists. A rules-based 0–100 review priority combines participation, historical rarity, and source-field completeness. It is triage, not a probability of misconduct or investment advice.
- Supports optional manual company-event and daily-price CSV context. Daily price rows can include NIFTY 50 closes to show relative return during an alert window. Context does not affect the cluster rule or score.

### DalalOS coverage and limits

DalalOS insider trades cover BSE-listed companies and up to 365 trade-date days per request. BSE-only context comes from that API; NSE-only listings remain outside this feed. REST access requires a plan that includes REST, and rate limits/quotas apply. This integration adds a **Fetch latest BSE disclosures** button; it does not run a background schedule. DalalOS terms permit private/internal research and local retention, but prohibit public redistribution without the required rights. Check the current [terms](https://dalalos.in/terms) before use.

### Context CSV formats

Company events require `exchange,company_code,event_date,event_type,summary`; `source_url` is optional. Dates use `YYYY-MM-DD`. Listing codes must already exist in imported disclosures.

Daily prices require `exchange,company_code,trade_date,close`; `nifty50_close` is optional. Dates use `YYYY-MM-DD`, prices must be positive, and the listing code must already exist. Use data you have permission to store and use. Price context is descriptive and is not part of the alert score.

## Current data coverage

The existing v2 database contains 242,569 source rows (NSE 108,239; BSE 134,330), 239,117 unique disclosures, and 3,452 duplicate rows retained as source occurrences. Earlier cluster computation found 708 latest qualifying company clusters. Coverage ends 2026-05-02 for NSE and 2026-08-31 for BSE. These are historical leads based on imported data, not live activity. The original prototype database remains untouched.

## Not included

No scheduled ingestion, notifications, or exchange downloads are enabled. The DalalOS sync is local and user-triggered. Keep the API key out of source code and do not commit `.env`.
