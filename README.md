# ClaimFlow

A healthcare claims recovery management application built
for the ERISA Recovery Developer Challenge.

ClaimFlow is designed to help claims analysts manage denied
and underpaid hospital claims, track actual financial recovery,
prioritize appeal deadlines, and maintain an accountable
history of claim-related work.

## Development Status

The frontend and backend foundation, relational database,
database migrations, financial calculation service, and
database-level integrity constraints are implemented.

Authentication, CSV imports, analyst workflows, recovery
dashboards, and AI features are under development.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Testing | Pytest |
| AI integration | OpenAI-compatible Chat Completions API (planned) |

## Prerequisites

- Python 3.12
- Node.js 22
- npm
- Git

## Quick Start

Clone the repository and open its root directory.

### 1. Initialize the backend

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m alembic upgrade head
```

The migration creates the local SQLite database automatically.
No external database server is required.

The default database location is `backend/claimflow.db`.

### 2. Start the backend

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Backend: http://127.0.0.1:8000

API documentation: http://127.0.0.1:8000/docs

Health endpoint: http://127.0.0.1:8000/api/health

### 3. Start the frontend

Open a separate terminal from the repository root.

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Frontend: http://127.0.0.1:5173

The frontend currently displays application connectivity
information. Business features will be added incrementally.

## Sample Data

The original fictional challenge datasets are available
under `data/`.

- accounts.csv
- claims.csv
- payments.csv
- activities.csv

The CSV import engine is under development. Database
initialization currently creates an empty database.

Sample-data loading instructions will be added when the
import workflow is implemented.

## Configuration

The backend supports the DATABASE_URL environment variable
to override the default database location.

The planned AI integration will use:

```dotenv
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1
LLM_API_KEY=not-needed-for-local
```

These AI settings are reserved for the upcoming integration.

## Testing

From the backend directory, with the virtual environment active:

```bash
python -m pytest -q
```

At the database foundation milestone, 204 automated backend
tests passed, including 15 migration integration tests.

To verify the initialized database schema:

```bash
python ../scripts/verify_migrated_schema.py
python -m alembic check
```

Migration tests use isolated temporary databases.

To verify the frontend:

```bash
cd frontend
npm run lint
npm run build
```

Run these frontend commands from the repository root.

## Repository Structure

```text
claimflow-erisa/
├── backend/
│   ├── alembic/
│   ├── app/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   └── services/
│   └── tests/
├── frontend/
├── data/
├── docs/
├── scripts/
├── DECISIONS.md
└── README.md
```

## Documentation

- [Engineering Decisions](DECISIONS.md)
- [Business Rules and Data Contracts](docs/BUSINESS_RULES.md)
- [Original Challenge Requirements](docs/CHALLENGE.md)

## Security and Data Handling

The supplied datasets are fictional but are treated as
sensitive healthcare information.

Local database files, environment secrets, virtual
environments, and generated files are excluded from Git.

The current implementation is a development-stage
application, not a production healthcare system.
Authentication, authorization, sensitive-data handling,
and additional security controls are still under development.

Do not use real patient information with this development build.


## Analyst authentication

After installing the backend dependencies and applying
the database migrations, create an analyst account:

```bash
cd backend
source .venv/bin/activate
python -m alembic upgrade head
python -m app.cli.create_analyst
```

The CLI prompts for an email address, full name,
password, and password confirmation.

No default analyst credentials are included in the
repository.

Start the backend:

```bash
python -m uvicorn app.main:app --reload --port 8000
```

In a separate terminal, start the frontend from the
repository root:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open http://127.0.0.1:5173 and sign in using the
analyst credentials created through the CLI.

### Authentication endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| POST | /api/auth/login | Establish an analyst session |
| GET | /api/auth/me | Retrieve the authenticated analyst |
| POST | /api/auth/logout | Revoke the current session |

Login and logout require the configured trusted Origin.

The default local frontend origin is
http://127.0.0.1:5173.

Authentication uses HttpOnly session cookies.
Passwords and raw session tokens are not stored
in the database or browser localStorage.

See `.env.example` for authentication configuration.
Environment overrides must be exported into the
backend process environment.

### Authentication milestone

Implemented:

- Analyst account provisioning
- Argon2id password hashing
- Server-side session authentication
- Login, logout, and session restoration
- Authentication auditing
- Login rate limiting
- Baseline API security headers
- Responsive React login interface

The authenticated workspace currently provides the
application shell. Claims import, work queues,
claim management, recovery analytics, and AI features
are implemented in subsequent milestones.

### Verification

Run backend tests:

```bash
cd backend
python -m pytest -q
```

Run frontend checks from the repository root:

```bash
cd frontend
npm run build
npm run lint
```

The authentication milestone establishes a baseline
of 497 passing backend automated tests, a successful
frontend production build, and a passing ESLint check.

## Importing hospital datasets

After initializing the database, provisioning an analyst
and starting both application servers, sign in at:

http://127.0.0.1:5173

The authenticated workspace provides a Data Imports page.

Import the supplied files from the `data/` directory in
the following order:

| Dataset | File |
| --- | --- |
| Hospital accounts | accounts.csv |
| Claims | claims.csv |
| Payments | payments.csv |
| Activities | activities.csv |

Select the corresponding dataset type before uploading
each file. The maximum upload size is 5 MiB.

Each import reports inserted, updated, skipped and
rejected rows. Import history and issue details remain
available after processing.

### Expected sample results

Starting with an empty business database:

| Dataset | Source rows | Inserted | Skipped | Rejected |
| --- | ---: | ---: | ---: | ---: |
| Accounts | 8 | 8 | 0 | 0 |
| Claims | 65 | 65 | 0 | 0 |
| Payments | 16 | 13 | 1 | 2 |
| Activities | 135 | 135 | 0 | 0 |

Five claim data quality warnings are expected:

- Two missing payer names.
- Two inconsistent denial date combinations.
- One missing denial receipt date.

The two rejected payment rows reference unknown claims.

### Financial reconciliation

| Description | Amount |
| --- | ---: |
| Raw source payments | $111,843.79 |
| Duplicate payment excluded | $2,780.55 |
| Unmatched payments excluded | $2,400.00 |
| Validated recovered money | $106,663.24 |
| Reconciliation difference | $0.00 |

Reimporting the payments file inserts zero additional
payments, skips fourteen rows and rejects the same two
unmatched rows.

### Import API

All import endpoints require an authenticated analyst.

| Method | Endpoint |
| --- | --- |
| POST | /api/imports/{dataset} |
| GET | /api/imports |
| GET | /api/imports/{run_id}/issues |

The upload endpoint accepts a raw CSV request body,
a text/csv content type and an X-Filename header.
Mutation requests require the configured trusted origin.

A created import run can have a failed processing status.
Clients must inspect the returned import status rather
than relying only on the HTTP status code.

### Independent sample verification

From the backend directory, with the virtual environment
activated:

    python ../scripts/verify_sample_import.py

The verification script uses an isolated temporary
database and does not populate the application database.

Run the automated backend suite with:

    python -m pytest -q

## Analyst Work Queue

After signing in, analysts are directed to the prioritized
claims work queue.

The workspace supports:

- Financially eligible claim prioritization.
- Appeal deadline and outstanding recovery ordering.
- Deadline urgency indicators.
- Missing and inconsistent deadline warnings.
- Paid status discrepancy detection.
- Claim, hospital, account and payer search.
- Workflow status and deadline filters.
- Paginated results.
- Navigation to recurring CSV imports.

### Claims Queue API

Authenticated endpoint:

    GET /api/claims/queue

Supported query parameters:

| Parameter | Description |
|---|---|
| search | Claim number, hospital, account or payer |
| status | Workflow status |
| deadline_bucket | Deadline classification |
| account_id | Hospital account identifier |
| offset | Pagination offset |
| limit | Page size, from 1 to 100 |

The response includes global queue summary metrics and
filtered, paginated claim results.

### Sample Queue Verification

With the supplied sample datasets imported, the verified
queue baseline as of December 5, 2026 is:

| Metric | Value |
|---|---:|
| Eligible claims | 57 |
| Outstanding recovery | $1,242,655.04 |
| Confirmed overdue claims | 1 |
| Deadlines requiring verification | 3 |
| Paid status discrepancies | 1 |

Deadline classifications change as the calendar advances.

The backend test suite contains 703 passing tests at this
development milestone.

## Claim Detail Workspace

Analysts can open claims directly from the prioritized
work queue or search the complete inventory using
the All Claims workspace.

The claim detail workspace includes:

- Hospital, payer and claim information.
- Denial information and appeal deadline validation.
- Expected, recovered and outstanding amounts.
- Financial and data-quality warnings.
- Paginated payment history.
- Activity history with preserved corrections.
- Historical source claim versions.

Closed and fully recovered claims remain accessible
through All Claims.

### Claim Detail API

All endpoints require an authenticated analyst.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/claims | Search the complete claim inventory |
| GET | /api/claims/{claim_id} | Retrieve claim details |
| GET | /api/claims/{claim_id}/payments | Payment history |
| GET | /api/claims/{claim_id}/activities | Activity history |
| GET | /api/claims/{claim_id}/versions | Source version history |

Claim inventory supports search, status filtering and
pagination. Historical endpoints support offset and
limit parameters.

The backend regression suite contains 753 passing tests
at this development milestone.
