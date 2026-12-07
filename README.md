# India Insider Radar

**A local research dashboard that detects clusters of insider market purchases across NSE and BSE disclosures.** It turns individual filings into explainable, source-backed leads that investors can investigate.

<table>
  <tr>
    <td width="50%">
      <img src="docs/overview.png" width="100%" alt="Dashboard Overview" />
      <p align="center"><strong>Dashboard Overview</strong></p>
    </td>
    <td width="50%">
      <img src="docs/cluster-alerts.png" width="100%" alt="Cluster Alerts" />
      <p align="center"><strong>Cluster Alerts</strong></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/cluster-review.png" width="100%" alt="Cluster Review" />
      <p align="center"><strong>Cluster Review</strong></p>
    </td>
    <td width="50%">
      <img src="docs/import-sync.png" width="100%" alt="Import and Sync" />
      <p align="center"><strong>Import & Sync</strong></p>
    </td>
  </tr>
</table>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=61DAFB" />
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat&logo=typescript&logoColor=white" />
  <img src="https://img.shields.io/badge/SQLite-003B57?style=flat&logo=sqlite&logoColor=white" />
  <img src="https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white" />
</p>

<p align="center">
  <a href="https://india-insider-radar-landing.vercel.app/">Project Landing Page</a> ·
  <a href="https://github.com/nisargstacked/India-Insider-Trading-Radar">GitHub Repository</a>
</p>

---

## The Problem

Insider trading disclosures are published as individual filings across NSE and BSE. Looking at these filings separately makes it difficult to identify patterns involving multiple people buying shares of the same company.

India Insider Radar addresses this by collecting and normalizing disclosure records, identifying groups of people with positive net market purchases within a rolling 30-day period, and presenting the underlying evidence in one place.

The goal is to make potentially interesting activity easier to discover and investigate — not to determine whether insider trading has occurred.

## Tech Stack

| Area | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Motion, Lenis |
| Backend | Python, FastAPI |
| Database | SQLite, SQLAlchemy |
| Migrations | Alembic |
| Data processing | Python, Pandas |
| Prototype UI | Streamlit |
| Testing | Pytest |
| Containerization | Docker, Docker Compose |

## Key Features

- **Insider Cluster Detection:** Finds companies where at least three distinct people have positive net market purchases within a rolling 30-day window.
- **Review Priority Score:** A transparent 0–100 rules-based score based on participation, historical rarity, and evidence completeness.
- **Disclosure Explorer:** Search and inspect imported NSE/BSE disclosure records.
- **Company Identity Resolution:** Review and manually link exchange listings belonging to the same company.
- **Source Traceability:** Preserve original filenames, source rows, and disclosure evidence for each alert.
- **Import & Sync:** Import NSE/BSE CSVs and optionally fetch recent BSE disclosures through DalalOS.
- **Market Context:** Import company-event and daily-price data to add context to cluster reviews.

## How It Works

The system processes disclosure records through a sequence of data-cleaning, identity-resolution, and analysis steps.

1. **Import:** NSE and BSE disclosure CSVs are parsed into a common structure.
2. **Normalize:** Transaction fields, dates, quantities, people, and company identifiers are standardized.
3. **Resolve identities:** Exchange listings are linked using ISINs or user-confirmed matches. Similar names alone do not trigger automatic merging.
4. **Detect clusters:** For each company, the system examines rolling 30-day windows, subtracts market sales from market purchases for each person, and identifies groups of at least three people with positive net shares.
5. **Score alerts:** Qualifying clusters are evaluated using historical activity and source-field completeness.
6. **Review:** The local API serves alerts and supporting evidence to the React dashboard.

### Pipeline / Data Flow

```mermaid
flowchart TD
    A["NSE / BSE CSV Files"] --> B["Import & Parse"]
    C["Optional DalalOS BSE Sync"] --> B
    B --> D["Normalize Disclosure Records"]
    D --> E["SQLite Database"]
    E --> F["Company Identity Resolution"]
    F --> G["Rolling 30-Day Cluster Detection"]
    G --> H["Historical Baseline Comparison"]
    H --> I["Rules-Based Priority Scoring"]
    I --> J["FastAPI Backend"]
    J --> K["React + TypeScript Dashboard"]

    L["Optional Event & Price CSVs"] --> E
```

### Cluster Detection Logic

A cluster qualifies when:

- At least **3 distinct people** have qualifying transactions.
- Transactions are recognized market purchases or market sales.
- Each participant has positive net market-purchase shares within the same rolling 30-day window.

For each person:

`Net shares = Market purchase shares − Market sale shares`

The system also handles matching NSE/BSE disclosure rows to reduce duplicate counting while retaining the original source occurrences.

### Review Priority Score

| Component | Maximum points |
|---|---:|
| Participation | 40 |
| Historical rarity | 30 |
| Evidence completeness | 30 |
| **Total** | **100** |

The score is a review-priority mechanism, not a probability of misconduct, fraud classification, or investment recommendation.

## What I Learned

- **Data Engineering:** Building import pipelines to handle different exchange CSV formats, normalize records, and preserve data provenance.
- **Database Design:** Working with SQLAlchemy, SQLite, database migrations, deduplication, and source-occurrence tracking.
- **Algorithm Design:** Implementing rolling-window analysis using sorting, queues, and per-person net transaction calculations.
- **Entity Resolution:** Handling company identity across exchanges without relying on potentially misleading name similarity.
- **Backend Development:** Designing API endpoints and connecting data-processing services to a frontend.
- **Full-Stack Development:** Building a React and TypeScript dashboard around a Python backend.
- **Testing:** Writing tests for data import, cluster detection, identity resolution, and scoring logic.

## How to Run Locally

### Prerequisites

- Python 3.9+
- Node.js 20.19+ or 22.12+
- npm

### 1. Clone the repository

```bash
git clone https://github.com/nisargstacked/India-Insider-Trading-Radar.git
cd India-Insider-Trading-Radar
```

### 2. Set up the Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### 3. Configure environment variables

Create a `.env` file in the project root:

```env
DATABASE_URL=sqlite:///./data/insider_radar_v2.sqlite3
DALALOS_API_KEY=
```

The DalalOS key is optional and only required for its BSE sync integration. Use your own credentials if you have access.

### 4. Initialize the database

```bash
alembic upgrade head
```

### 5. Start the backend

```bash
PYTHONPATH=src python -m uvicorn insider_radar.api:app --host 127.0.0.1 --port 8000
```

### 6. Start the frontend

Open another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173).

### Optional: Run with Docker

The included Docker Compose configuration runs the Streamlit interface:

```bash
docker compose up --build
```

Open [http://localhost:8501](http://localhost:8501).

### Data Setup

The repository does not include the full disclosure dataset or populated local database.

Import your permitted NSE/BSE disclosure CSV files through the dashboard's **Import & Sync** section. Optional company-event and daily-price CSVs can also be imported.

## Results

Example local dataset snapshot (December 5, 2026):

| Metric | Result |
|---|---:|
| Disclosures stored | 239,117 |
| Company identities | 5,397 |
| Source-file occurrences | 242,569 |
| Latest qualifying cluster leads | 708 |

The dashboard provides an overview of imported disclosures, company coverage, monthly activity, cluster alerts, participant details, and the original disclosure evidence.


*Dataset figures are a snapshot of locally imported data, not live exchange statistics. The dashboard does not continuously monitor exchanges.*

## Demo Video

**Coming soon.**

<!-- Add your demonstration video link here when available. -->
