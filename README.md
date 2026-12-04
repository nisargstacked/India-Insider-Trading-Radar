# India Insider Radar

Local tool for analyzing public NSE and BSE insider disclosures. Imports remain manual; alerts are review leads, not proof of wrongdoing or investment advice.

## Current working prototype

The existing root-level `app.py` and `radar.py` still run the manual CSV importer and rolling 30-day cluster alert. Install with `python -m pip install -r requirements.txt`, then start with `streamlit run app.py`.

## New package (being built step by step)

The new `src/insider_radar/` package starts with environment configuration, SQLAlchemy models, and an Alembic schema migration. Its database defaults to `data/insider_radar_v2.sqlite3` so setup cannot collide with or alter the prototype database. Raw imports and source-row provenance are part of the schema.

Set up the new package from this folder:

1. `python -m pip install -e .`
2. Copy `.env.example` to `.env` if you want to change the database URL.
3. Run `alembic upgrade head` to create the new schema.

The new package is not wired to the UI yet. Next stages: NSE/BSE importers, import/provenance service, search feed, company identity, cluster service, then UI and focused tests.

## Cluster rule in the prototype

A company qualifies when at least three distinct disclosed people have net positive market-purchase shares within one rolling 30-calendar-day window. Market sales reduce each person's net shares. Pledges, ESOPs, gifts, off-market activity, and rows with unknown mode do not count.

## Data limits

- Imports are manual; no exchange downloads or notification delivery.
- Coverage reflects dates present in imported files, not the filename.
- BSE reported dates may lack intraday precision.
- Cross-exchange deduplication uses normalized names and trade fields because the CSVs do not provide an ISIN map.
