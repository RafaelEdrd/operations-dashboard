# Operations Dashboard

[![CI](https://github.com/RafaelEdrd/operations-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/RafaelEdrd/operations-dashboard/actions/workflows/ci.yml)

Operational analytics dashboard built with React, TypeScript, FastAPI and SQLite.

The application turns service-ticket records into measurable operational indicators, with explicit metric definitions, CSV ingestion controls, historical snapshots and data-lineage information.

**Version:** 1.1.0 RC1  
**Status:** Technical portfolio demonstration, not production-certified.

## Overview

Operational dashboards should make their numbers explainable.

Operations Dashboard combines a read-only analytics API with a lightweight web interface for monitoring service-ticket activity, response performance, workload distribution and data quality.

Instead of relying solely on visualizations, the project preserves information about imported datasets, rejected records and recorded metric snapshots.

All included demonstration data is synthetic.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| Data ingestion | Python standard library |
| Testing | pytest |
| Code quality | Ruff, TypeScript |
| CI | GitHub Actions |

## Features

### Operational indicators

The dashboard provides:

- Total tickets opened in a selected period
- Current open, resolved and cancelled statuses
- First-response SLA performance
- Average first-response time
- Tickets without a recorded response
- Unassigned tickets
- Activity grouped by operational queue
- Daily opened and resolved ticket series

The frontend supports date and team filters.

### CSV ingestion

The importer accepts a defined CSV schema and validates:

- Ticket identifiers
- Required fields
- Status and queue values
- ISO 8601 timestamps with timezone offsets
- Temporal consistency
- Duplicate identifiers
- Row structure

A single write transaction protects each import batch against partial application.

Imported records are not silently overwritten when an identifier already exists.

The input file receives a SHA-256 fingerprint for traceability.

### Import history and data quality

The API exposes previous ingestion batches, including accepted, rejected and duplicate counts.

Sanitized import issues can be inspected through a paginated endpoint.

### Historical snapshots

Metric snapshots are created explicitly by a maintenance command.

Each snapshot records its analytical period, queue, associated ingestion batch, JSON payload and SHA-256 fingerprint.

Repeated capture of the same period, queue and ingestion identifier returns the existing snapshot.

Snapshots preserve previously captured values. They do not reconstruct historical ticket state changes that were never recorded.

### Read-only analytics API

The API reads SQLite data in read-only mode.

Dataset generation, import, migration and snapshot capture are separate CLI operations.

## Architecture

```text
backend/
  app/
    db.py          SQLite connection management
    importer.py    Validated CSV ingestion
    main.py        FastAPI endpoints
    metrics.py     SQL metrics and ticket queries
    migrate.py     Explicit schema upgrades
    seed.py        Synthetic dataset generation
    snapshots.py   Historical metric capture
  examples/        Example CSV input
  tests/           Backend regression tests

frontend/
  src/
    api.ts         API contracts and HTTP requests
    main.tsx       React dashboard
    styles.css     Responsive interface
  package.json
  package-lock.json

docs/
  decisions.md     Engineering decisions
```

## Getting Started

### Requirements

- Python 3.11 or newer
- Node.js 22 or newer
- npm

### 1. Clone

```bash
git clone https://github.com/RafaelEdrd/operations-dashboard.git
cd operations-dashboard
```

### 2. Configure backend

Create a Python virtual environment:

```powershell
python -m venv .venv
```

Install dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

For Linux or macOS, use the virtual environment's `bin/python` executable instead.

### 3. Create a synthetic dataset

In PowerShell:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.seed --output data/demo.sqlite
```

The seed command refuses to overwrite an existing database.

### 4. Start the API

From the repository root:

```powershell
$env:PYTHONPATH = "backend"
$env:DATA_PATH = "data/demo.sqlite"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API documentation:

`http://127.0.0.1:8000/docs`

### 5. Start the frontend

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Dashboard:

`http://127.0.0.1:5173`

The Vite development server proxies `/api` requests to the locally running backend.

## Import a CSV Dataset

The expected columns are:

```text
id,opened_at,first_response_at,resolved_at,due_at,status,queue,assignee
```

Example import:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.importer --input backend/examples/tickets.csv --db data/imported.sqlite --source example-batch
```

Use a separate database for import experiments.

The importer limits individual CSV files to 50 MiB.

Accepted queue values are `commercial`, `support` and `billing`.

Accepted statuses are `open`, `resolved` and `cancelled`.

## Capture a Metric Snapshot

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.snapshots --db data/demo.sqlite --start 2026-11-01 --end 2026-11-22
```

Optionally filter by queue using `--queue`.

Snapshots are explicit operations, not scheduled background tasks.

## Database Migration

For an existing database:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.migrate --db data/demo.sqlite
```

The migration command refuses to initialize a missing database.

Back up valuable databases before applying schema changes.

## API Reference

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Health response |
| `GET /api/overview` | Aggregated metrics |
| `GET /api/tickets` | Paginated ticket records |
| `GET /api/imports` | Import history |
| `GET /api/imports/{id}/issues` | Import validation issues |
| `GET /api/snapshots` | Historical snapshot listing |
| `GET /api/snapshots/{id}` | Captured metric payload |

The overview and ticket endpoints support date-range and queue filters.

The reporting period is limited to 366 days.

## Metric Definitions and Limitations

### Ticket cohort

Ticket totals are selected by ticket creation date.

The status of each ticket represents its current stored status, not necessarily its status on the selected historical date.

### Resolution activity

The daily resolution series groups resolved tickets by their actual resolution timestamp.

It is not restricted to the same creation-date cohort as the headline ticket totals.

### Response SLA

The denominator includes tickets with a recorded first response or a due time that has already passed.

Tickets with no first response after their deadline count as SLA failures.

This is a first-response SLA definition, not a resolution SLA.

### Historical interpretation

A snapshot preserves the calculated indicators at capture time.

It does not prove why metrics changed or reconstruct individual state transitions.

See `docs/decisions.md` for further detail.

## Quality Checks

Backend:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m ruff check backend
```

Frontend:

```powershell
cd frontend
npm ci
npm run build
npm audit --audit-level=high
```

GitHub Actions validates the backend and frontend separately.

## Security and Operational Boundaries

This is a local technical demonstration.

The API does not implement production authentication or authorization.

Do not expose it publicly or connect it to confidential company/customer datasets without introducing appropriate access controls, privacy safeguards and deployment security.

SQLite is appropriate for the demonstration workload. Scaling to a multi-user production environment requires additional architectural assessment.

No live integrations, enterprise identity provider or automated data synchronization are included.

## Engineering Notes

See [Design decisions](docs/decisions.md) for the rationale behind metric definitions, read-only API access, import integrity and snapshots.

See [Changelog](CHANGELOG.md) for version history.

## License

No open-source license has been assigned. All rights are reserved unless a license is explicitly added.
