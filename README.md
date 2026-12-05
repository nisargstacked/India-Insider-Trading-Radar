# India Insider Radar

India Insider Radar is a local research dashboard for reviewing public insider-trading disclosures from the NSE and BSE. It groups qualifying trades into transparent, source-backed review leads so a person can inspect the filings and decide what they mean.

> **A cluster is a lead to review, not proof of insider trading, a probability of misconduct, or investment advice.** The app analyzes only the records you import or manually sync; it does not monitor exchanges continuously.

## Public site and local dashboard

[Open the public landing page](https://india-insider-radar-landing.vercel.app/). It is a static introduction to the project. The dashboard, API, database, uploaded CSVs, and API credentials are **not** deployed to Vercel. Run the dashboard on your own computer to use your data.

## Why this project

Insider disclosures arrive as individual filings across companies and exchanges. One filing alone can be hard to interpret. This project normalizes those records, groups qualifying market purchases by person and company, and keeps the evidence trail beside each alert.

## What it does

- Imports NSE and BSE CSV disclosures, normalizes transaction fields, and archives the original file with its source-row provenance.
- Avoids storing the same disclosure twice while retaining every imported occurrence for traceability.
- Keeps NSE and BSE listings separate unless an ISIN or a user-confirmed company link connects them. Similar company names create review suggestions; they are never merged automatically.
- Finds qualifying purchase clusters in rolling 30-calendar-day windows and refreshes cached alerts for companies affected by an import or identity change.
- Shows a rules-based review-priority score with its component breakdown and explanations.
- Lets you search the disclosure feed, review company matches, and inspect people, transaction rows, source files, and filing links for each alert.
- Supports optional, manually imported company-event and daily-price CSVs to add context to an alert. Context does not change the cluster rule or score.
- Offers an optional, user-triggered DalalOS sync for recent BSE insider trades. It does not run on a schedule.

## How the pipeline works

```mermaid
flowchart LR
    A[Import NSE or BSE CSV] --> B[Parse and normalize rows]
    B --> C[Save disclosures and source provenance]
    C --> D[Resolve exchange listing identity]
    D --> E[Find 30-day purchase clusters]
    E --> F[Compare with prior-year activity]
    F --> G[Calculate review-priority score]
    G --> H[Local API]
    H --> I[React dashboard]
    J[Optional event and price CSVs] --> H
    K[Manual DalalOS BSE sync] --> B
```

When the dashboard is first opened, it creates any missing per-company alert snapshots. Later imports or company-link changes refresh only the affected companies. Records and raw import files stay in the local project data directory.

## Cluster rule

The app considers only transactions with a known person, a positive quantity, and a recognized **market purchase** or **market sale** mode. Other transaction types and unknown modes do not qualify.

For each linked company, it examines rolling 30-calendar-day windows:

1. Add each person's market purchases and subtract their market sales in the window.
2. Count people whose net market-purchase shares are still positive.
3. Create a cluster when at least **three distinct people** have positive net shares.

The app displays the latest qualifying cluster per company. Where the same transaction appears on both exchanges and the company identity is linked, matching rows are paired to reduce double counting while preserving both source occurrences.

## Review-priority score

The score ranges from **0 to 100**. It is a transparent triage aid, **not** a fraud classifier or a probability that misconduct occurred.

| Component | Maximum | What it measures |
| --- | ---: | --- |
| Participation | 40 | Starts at 20 points for three people; adds 5 per additional person, up to 40. |
| Historical rarity | 30 | Compares this cluster's participants with the largest qualifying 30-day buyer count in the prior 365 days. If a full year of history is unavailable, this component is 0. |
| Evidence completeness | 30 | Measures whether each evidence row includes a person, trade date, quantity, transaction mode, disclosure date, and exchange code. |

Each alert shows its component scores and the reasons behind them. A higher score means the rules rank the lead higher for review; it does not mean the trade is suspicious.

## Dashboard sections

- **Overview:** disclosure and company counts, latest clusters, imported coverage, monthly buy/sell activity, and recent disclosures.
- **Cluster alerts:** search alerts, compare their priority and baseline, then open the supporting people and transaction rows.
- **Disclosure feed:** filter imported records and inspect source and filing details.
- **Company identity:** view exchange listings and manually link listings that refer to the same company.
- **Match review:** confirm or reject suggested NSE/BSE company matches.
- **Import & sync:** import disclosure, event, and price CSV files; run the optional BSE sync; review import history.

## Data sources and optional context

### NSE and BSE disclosures

Use CSV files you are permitted to store and analyze. Upload them from **Import & sync**. The importer detects the supported exchange format, preserves each source filename and row number, and tracks added, duplicate, incomplete, and missing-mode records in import history.

The original CSVs are archived under `data/raw/`. The SQLite database is `data/insider_radar_v2.sqlite3` by default. These data paths are ignored by Git and are not part of the public landing-page deployment.

### DalalOS BSE sync

The **Fetch latest BSE disclosures** action is manual and requires a DalalOS plan that includes REST access. The connector requests up to 365 trade-date days per sync and checks for truncated responses before importing. It covers BSE data; NSE-only listings are not included in this feed.

Add your own key to the ignored local `.env` file as `DALALOS_API_KEY=...`. Never place the key in source code or commit it. Check DalalOS's current [terms](https://dalalos.in/terms), plan, and quotas before using the connector; scheduled ingestion and public redistribution are not enabled.

### Company-event CSV

Required columns:

```csv
exchange,company_code,event_date,event_type,summary
```

Optional column: `source_url`. Dates must use `YYYY-MM-DD`; `exchange` must be `NSE` or `BSE`; and the listing code must already exist in the imported disclosures. If included, `source_url` must be HTTPS.

### Daily-price CSV

Required columns:

```csv
exchange,company_code,trade_date,close
```

Optional column: `nifty50_close`. Dates must use `YYYY-MM-DD`, prices must be positive, and the listing code must already exist. When the NIFTY 50 close is supplied for the relevant dates, the alert detail can show descriptive stock and index returns. Price context is not part of the alert score.

## Technology

- **Backend:** Python, FastAPI, SQLAlchemy, Alembic, SQLite
- **Frontend:** React, TypeScript, Vite, Motion, Lenis
- **Local prototype:** Streamlit
- **Tests:** pytest

## Run locally

### Requirements

- Python 3.9 or newer
- Node.js 20.19+ or 22.12+, with npm

### 1. Set up Python and the database

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
```

The default database is `data/insider_radar_v2.sqlite3`. You can set `DATABASE_URL` in `.env` to use another local database. Keep `.env` private.

### 2. Start the local API

In Terminal 1, from the project root with the virtual environment active:

```bash
PYTHONPATH=src python -m uvicorn insider_radar.api:app --host 127.0.0.1 --port 8000
```

### 3. Start the React dashboard

Open Terminal 2, then run:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. Leave both terminals running while you use the app. The API is bound to `127.0.0.1` for local use.

To serve the compiled React app through the local API, run `npm run build` inside `frontend`, then start the API. The app will be available at **http://127.0.0.1:8000**.

### Optional Streamlit interface

The original Streamlit interface is also available:

```bash
PYTHONPATH=src streamlit run src/insider_radar/ui.py
```

## Current local dataset snapshot

The local database snapshot on **December 5, 2026** contains:

- **239,117** normalized disclosures from **5,397** company identities.
- **242,569** source-file occurrences, including **3,452** repeated occurrences retained for provenance.
- Disclosure-date coverage from **December 31, 2020** to **May 2, 2026** for NSE, and **December 31, 2020** to **August 31, 2026** for BSE.
- A SQLite database of approximately **640 MB**.

These are local-data figures, not data bundled with the code or public site. Results describe the rows currently imported and will not update until you import files or manually run the BSE sync.

### Known date-quality issue

The current imported data includes two records with impossible trade-date years (2924 and 3034). The overview activity chart excludes dates after today, but the cluster calculation does not automatically reject these records. Check their archived source rows before relying on alerts they may affect.

## What this tool does not do

- It does not determine whether anyone broke the law, prove insider trading, or recommend a stock trade.
- It does not provide live exchange monitoring, scheduled ingestion, or notifications.
- It does not automatically merge companies based only on similar names.
- It does not add company-event or price context to the score.
- It does not send your local database to Vercel. The Vercel site is only the static landing page.

## Project structure

```text
.
├── frontend/                   # React landing page and local dashboard
├── migrations/                 # Database schema migrations
├── src/insider_radar/
│   ├── api.py                  # Local API used by the React dashboard
│   ├── importers/              # NSE and BSE CSV parsers
│   └── services/               # Import, identity, search, cluster, and context logic
├── tests/                      # Importer, identity, cluster, baseline, context, and search tests
├── data/                       # Local SQLite database and raw CSV archives (not committed)
├── .env.example                # Local configuration template; no credentials
└── pyproject.toml              # Python dependencies and project configuration
```

## Run tests

```bash
python -m pytest -q
```

## Privacy and data rights

The full dashboard is designed to run on your computer. CSV imports and analysis use the local database. If you choose the optional DalalOS sync, the app contacts DalalOS for the selected BSE date range. `data/`, `.env`, `frontend/node_modules/`, and build output are ignored by Git. Import only records you are allowed to keep and analyze, and check each provider's current terms before using its API or redistributing its data.
