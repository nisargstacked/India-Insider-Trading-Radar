# India Insider Radar

Local tool for analyzing public NSE and BSE insider disclosures. Imports remain manual; alerts are review leads, not proof of wrongdoing or investment advice.

## Current working prototype

The existing root-level `app.py` and `radar.py` still run the manual CSV importer and rolling 30-day cluster alert. Install with `python -m pip install -r requirements.txt`, then start with `streamlit run app.py`.

## New package

The `src/insider_radar/` package includes environment configuration, SQLAlchemy models, Alembic migrations, importers, provenance, search, company identity, clusters, and a Streamlit UI. Its database defaults to `data/insider_radar_v2.sqlite3` so setup cannot collide with or alter the prototype database. Raw imports and source-row provenance are part of the schema.

Set up the new package from this folder:

1. `python -m pip install '.[dev]'` (regular install works with the project’s current pip)
2. Copy `.env.example` to `.env` if you want to change the database URL.
3. Run `alembic upgrade head` to create the new schema.

Listings stay separate by exchange code unless an ISIN or explicit manual mapping links them; same-name matching alone does not merge companies. Start it from the project root with `PYTHONPATH=src .venv/bin/streamlit run src/insider_radar/ui.py`. The existing root-level prototype remains available.

## Deferred checks

Completed: dependencies installed; Alembic migrations through revision 0003 applied; all 10 tests pass; and all four pages passed Streamlit smoke checks against the populated database. The full 11-file import yielded 242,569 source rows (NSE 108,239; BSE 134,330), 239,117 unique disclosures, and 3,452 exact duplicates retained as 242,569 source occurrences. The new app found 708 latest qualifying company clusters. The v2 SQLite database is about 640 MB, plus archived source CSVs.

Coverage ends on 2026-05-02 for NSE and 2026-08-31 for BSE. These are historical clusters from manually imported data, not today's live trading activity. The old prototype database remains untouched.

Still pending: add Compose/deployment when a hosting setup is chosen; add unusual-activity baselines, market/event context, and scored alerts; and consider scheduled ingestion/notifications only after data rights are clear.

## Cluster rule

A company qualifies when at least three distinct disclosed people have net positive market-purchase shares within one rolling 30-calendar-day window. Market sales reduce each person's net shares. Pledges, ESOPs, gifts, off-market activity, and rows with unknown mode do not count.

## Data limits

- Imports are manual; no exchange downloads or notification delivery.
- Coverage reflects dates present in imported files, not the filename.
- BSE reported dates may lack intraday precision.
- Cross-exchange duplicates are paired only after verified company identity links exist. The CSV exports lack ISINs, so matching listings need manual mapping; otherwise each exchange code remains separate.
