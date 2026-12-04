# India Insider Radar

Local tool for analyzing public NSE and BSE insider disclosures. Imports stay manual; alerts are review leads, not proof of wrongdoing or investment advice.

## Run locally

```sh
python -m pip install '.[dev]'
cp .env.example .env   # optional, only if you want to change DATABASE_URL
alembic upgrade head
PYTHONPATH=src streamlit run src/insider_radar/ui.py
```

The package uses `data/insider_radar_v2.sqlite3`, separate from the original prototype database. Raw disclosure CSV files are archived under `data/raw/`.

## Run with Docker Compose

```sh
docker compose up --build
```

Open `http://localhost:8501`. Compose keeps SQLite and imported raw files in the local `data/` folder. This is a local single-user setup, not a production hosting configuration.

## What the app does

- Imports NSE/BSE disclosure CSVs manually and preserves source-file/row provenance.
- Stores the normalized disclosure once while retaining duplicate source occurrences.
- Keeps listings separate by exchange code unless linked using ISIN or a manual review. Exact-name matches create suggestions only; they are never auto-merged.
- Refreshes cached cluster alerts only for companies touched by a disclosure import or identity change. The first upgrade backfills snapshots once.
- Shows a transparent rolling 30-calendar-day rule: at least 3 distinct people with positive net market-purchase shares. Market sales reduce a person's net shares; unknown, off-market, pledge, gift, and ESOP activity do not count.
- Compares activity with the prior 365 days where enough imported history exists. A rules-based 0–100 review priority combines participation, historical rarity, and source-field completeness. It is triage, not a probability of misconduct or investment advice.
- Supports optional, manual company-event and daily-price CSV context imports. Daily price rows can include NIFTY 50 closes to show relative return during an alert window. Context does not affect the cluster rule or score.

### Context CSV formats

Company events require `exchange,company_code,event_date,event_type,summary`; `source_url` is optional. Dates use `YYYY-MM-DD`. Event rows need to refer to exchange codes already imported in disclosure data.

Daily market prices require `exchange,company_code,trade_date,close`; `nifty50_close` is optional. Dates use `YYYY-MM-DD`, prices must be positive, and the listing code must already exist. Use price data you have permission to store and use. Price context is descriptive and is not part of the alert score.

## Current data coverage

The existing v2 database contains 242,569 source rows (NSE 108,239; BSE 134,330), 239,117 unique disclosures, and 3,452 duplicate rows retained as source occurrences. Earlier cluster computation found 708 latest qualifying company clusters. Coverage ends 2026-05-02 for NSE and 2026-08-31 for BSE. These are historical leads based on imported data, not live activity. The original prototype database remains untouched.

## Not included

No polling, scheduled ingestion, alerts/notifications, or exchange downloads are enabled. Add those only after data rights are clear. The Compose file is for local use; public hosting needs authentication, secure storage/backups, and a deployment review.
