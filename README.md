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
