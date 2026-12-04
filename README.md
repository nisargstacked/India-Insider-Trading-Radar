# India Insider Radar MVP

Local, manual-import prototype. It scans all imported NSE and BSE disclosure rows and shows the latest qualifying purchase cluster for each company.

## Run it

From this folder:

1. Create and activate a Python virtual environment.
2. Install dependencies with: python -m pip install -r requirements.txt
3. Start the app with: streamlit run app.py
4. Open the local address Streamlit prints.
5. Expand Import disclosures and click Import existing project CSVs, or upload new exchange CSVs.

The database and archived source files stay under data/. They are excluded from Git.

## Alert rule

A company qualifies when at least three distinct disclosed people have net positive market-purchase shares within one rolling 30-calendar-day window. Market sales reduce that person's net shares. Pledges, ESOPs, gifts, off-market activity, and rows with unknown acquisition mode do not count.

The feed shows the latest qualifying window per company. It scans all imported companies automatically; company and date search are not required.

## Data limits

- Imports are manual. The app does not download exchange data or send email/push alerts.
- The app reports dates present in uploaded files; filenames do not define coverage.
- BSE provides a reported date without an intraday time. NSE timestamps are shown when present.
- Cross-exchange duplicates are matched by normalized company, person, trade date, side, mode, and share count. This is a candidate match, not an ISIN-level guarantee.
- Missing mode, company, person, date, or quantity can keep a row out of cluster detection. Import counts make these visible.
- A cluster is a public-disclosure pattern for review. It does not prove illegal trading or predict returns.
