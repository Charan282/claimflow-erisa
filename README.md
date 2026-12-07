# ClaimFlow

## Live demonstration

**Try ClaimFlow:** https://claimflow-erisa.onrender.com

An optional cloud-hosted demonstration is available
with the supplied fictional claims dataset.

Demo analyst email: `demo@claimflow.example.com`

The demonstration password is supplied privately to reviewers.

The original coding challenge implementation and local
setup instructions are preserved on this branch.

The optional hosted AI implementation, deployment
configuration and cloud acceptance documentation are
available on the
[deployment/free-demo branch](https://github.com/Charan282/claimflow-erisa/tree/deployment/free-demo).

The hosted application uses free-tier infrastructure
and may experience cold starts. AI-generated
recommendations require human review.

Do not upload real patient information.

---



A healthcare claims recovery CRM built for the ERISA Recovery Developer Challenge.

ClaimFlow helps analysts manage denied and underpaid hospital claims, prioritize appeal deadlines, track actual financial recovery, and maintain an accountable history of claim-related work.

## Features

- Secure analyst authentication and session management.
- Recurring CSV imports with validation and duplicate detection.
- Deadline-first prioritized claims work queue.
- Alternative highest-outstanding-balance sorting.
- Searchable claim inventory and historical claim versions.
- Payment history and financial reconciliation.
- Call, email, chat and note management.
- Audited communication corrections.
- Claim status management and reason-based reopening.
- Recovery analytics by month, hospital and payer.
- On-demand AI claim summaries and dashboard narratives.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Authentication | Argon2id, server-side sessions |
| AI | OpenAI-compatible Chat Completions API |
| Testing | pytest, FastAPI TestClient |

## Quick Start

### Prerequisites

- Python 3.12
- Node.js 22.13 or newer within the Node 22 release line
- npm and Git

SQLite requires no separate database server.

### 1. Clone and configure

    git clone https://github.com/Charan282/claimflow-erisa.git
    cd claimflow-erisa
    cp .env.example .env

The backend loads the root .env file automatically.
Exported environment variables take precedence.

### 2. Backend setup

From the repository root:

    cd backend
    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m alembic upgrade head
    python -m app.cli.create_analyst
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

The analyst setup command prompts for an email, full name,
password and password confirmation.

Use a password containing at least 15 characters.
No default credentials are committed to the repository.

### 3. Frontend setup

Open a separate terminal from the repository root:

    cd frontend
    npm ci
    npm run dev -- --host 127.0.0.1 --port 5173 --strictPort

Open http://127.0.0.1:5173 and sign in using the
analyst credentials created above.

### 4. Import sample data

Navigate to Data imports and upload the supplied CSV files
from the data directory in the following order.

| Order | Dataset | File |
|---|---|---|
| 1 | Accounts | accounts.csv |
| 2 | Claims | claims.csv |
| 3 | Payments | payments.csv |
| 4 | Activities | activities.csv |

Expected results from an empty database:

| Dataset | Source rows | Inserted | Skipped | Rejected |
|---|---:|---:|---:|---:|
| Accounts | 8 | 8 | 0 | 0 |
| Claims | 65 | 65 | 0 | 0 |
| Payments | 16 | 13 | 1 | 2 |
| Activities | 135 | 135 | 0 | 0 |

The sample includes five claim data quality warnings,
one duplicate payment and two unmatched payments.

Import issues are available through the import history.
Unmatched payments do not contribute to actual recovery.

## Analyst Workflow

### Work Queue

The default queue prioritizes reliable appeal deadlines,
then outstanding recovery amounts.

Metric cards provide shortcuts to overdue claims,
upcoming deadlines and claims requiring deadline review.

Select Outstanding recovery to sort eligible claims
by highest outstanding balance.

Select Eligible claims or Clear to restore default priority.

### Claim Workspace

Open any claim to review financial balances, denial details,
appeal deadlines, payments, communication history,
historical source versions and workflow status.

All claims includes closed and fully recovered records.

Analysts can record calls, emails, chats and notes.
Corrections preserve original records and capture the
correction reason, analyst identity and timestamp.

Final denial closes a claim. Reopening requires a reason
and is recorded in the workflow audit history.

### Recovery Dashboard

The dashboard reports current-month recovery, historical
monthly recovery, hospital and payer performance,
outstanding balances and workflow status distribution.

Filters support payment dates, hospitals and payers.

AI-generated narratives are available on demand.

## Business Rules

| Rule | Implementation |
|---|---|
| Appeal deadline | 180 calendar days after denial receipt |
| Claim identity | Hospital account and claim number |
| Claim versions | Latest valid source timestamp |
| Actual recovery | Validated, deduplicated payments |
| Outstanding balance | Expected minus recovered, floored at zero |
| Final denial | Excluded from actionable work queue |
| Reopening | Requires analyst identity and reason |
| Activity corrections | Original records preserved |
| Missing deadline | Flagged for analyst verification |
| Paid with outstanding balance | Financial discrepancy warning |

Money is stored as integer cents.

Payer promises and claim status do not establish actual
financial recovery.

## Sample Financial Reconciliation

| Description | Amount |
|---|---:|
| Raw source payments | $111,843.79 |
| Duplicate payment excluded | $2,780.55 |
| Unmatched payments excluded | $2,400.00 |
| Validated recovery | $106,663.24 |
| Reconciliation difference | $0.00 |

| Metric | Value |
|---|---:|
| Total claims | 65 |
| Hospital accounts | 8 |
| Expected recovery | $1,435,804.38 |
| Actual recovery | $106,663.24 |
| Total outstanding | $1,329,141.14 |
| Eligible work queue claims | 57 |
| Eligible outstanding recovery | $1,242,655.04 |

Deadline classifications and monthly recovery metrics
change with the calendar.

Reimporting sample payments inserts no additional payments,
skips fourteen records and rejects two unmatched records.

## AI Configuration

ClaimFlow supports configurable OpenAI-compatible
Chat Completions endpoints.

Default environment configuration:

    LLM_BASE_URL=http://localhost:11434/v1
    LLM_MODEL=llama3.1
    LLM_API_KEY=not-needed-for-local

### Local inference

Install Ollama from https://ollama.com.

Start the service if it is not already running:

    ollama serve

In a separate terminal:

    ollama pull llama3.1
    ollama list
    curl http://localhost:11434/v1/models

Alternatively, configure another compatible provider
through the root .env file.

Non-loopback provider URLs require HTTPS.

Restart the backend after configuration changes.

### AI safeguards

AI generation is initiated explicitly by the analyst.
AI responses are advisory and do not modify claims,
payments or workflow status.

Financial calculations and deadlines remain deterministic.

Communication notes and denial reasons are excluded
from non-loopback provider requests.

Context minimization is not complete de-identification.
Do not submit real patient information to this application
or an unapproved model provider.

The core application remains usable without an AI server.

## API Documentation

Interactive OpenAPI documentation:

http://127.0.0.1:8000/docs

| Endpoint | Purpose |
|---|---|
| GET /api/health | Application liveness |
| GET /api/ready | Database connectivity |
| POST /api/auth/login | Analyst sign-in |
| GET /api/auth/me | Current analyst |
| POST /api/auth/logout | Session revocation |
| POST /api/imports/{dataset} | CSV import |
| GET /api/imports | Import history |
| GET /api/imports/{run_id}/issues | Import issues |
| GET /api/claims/queue | Prioritized work queue |
| GET /api/claims | Claim inventory |
| GET /api/claims/{claim_id} | Claim details |
| GET /api/claims/{claim_id}/payments | Payment history |
| GET /api/claims/{claim_id}/activities | Activity history |
| POST /api/claims/{claim_id}/activities | Record activity |
| POST /api/claims/{claim_id}/activities/{activity_id}/corrections | Correct activity |
| GET /api/claims/{claim_id}/versions | Source versions |
| PATCH /api/claims/{claim_id}/status | Update status |
| POST /api/claims/{claim_id}/reopen | Reopen claim |
| GET /api/claims/{claim_id}/status-history | Workflow history |
| GET /api/dashboard | Recovery analytics |
| POST /api/ai/claims/{claim_id}/summary | AI claim summary |
| POST /api/ai/dashboard/narrative | AI dashboard narrative |

Business endpoints require authentication.
Mutation requests require a trusted origin.

## Architecture

    React / TypeScript
            |
       Vite API Proxy
            |
         FastAPI
            |
    Authentication and Validation
            |
       Business Services
            |
         SQLAlchemy
            |
          SQLite

    AI Advisory Services
            |
    OpenAI-compatible Model Endpoint

Business rules are implemented in backend services.
AI is separate from transactional claim management
and financial calculations.

## Repository Structure

    backend/       API, models, services, migrations, tests
    frontend/      React application
    data/          Supplied sample datasets
    docs/          Challenge and business rules
    scripts/       Dataset analysis and verification
    .env.example   Environment configuration template
    DECISIONS.md   Engineering decisions and tradeoffs

## Testing

From the backend directory with the virtual environment active:

    python -m pytest -q
    python -m pip check
    python -m alembic check

Latest verified baseline: 970 passing backend tests,
zero failures and two dependency deprecation warnings.

Tests cover authentication, recurring imports, financial
reconciliation, claim versioning, queue prioritization,
activity corrections, lifecycle transitions, recovery
analytics, AI endpoint behavior and database readiness.

AI endpoint tests use mocked provider responses.
Seven additional regression tests verify deterministic
monthly recovery trend calculations.

Live local-model verification was also completed using
Ollama and Llama 3.1 for both claim summaries and
recovery dashboard narratives.

Manual browser acceptance covered activity creation,
activity correction, final denial, queue exclusion,
claim reopening with a recorded reason, and preservation
of workflow history.

The sample datasets reconcile to $106,663.24 in validated
recovery, with a $0.00 reconciliation difference.

Independent sample verification:

    python ../scripts/verify_sample_import.py

This script uses an isolated temporary database.

From the frontend directory:

    npm run build
    npm run lint

Operational checks:

    curl http://127.0.0.1:8000/api/health
    curl http://127.0.0.1:8000/api/ready

Readiness verifies database connectivity rather than
complete schema integrity.

## Security and Data Handling

Implemented safeguards include:

- Argon2id password hashing.
- HttpOnly session cookies.
- Hashed server-side session tokens.
- Session expiration and revocation.
- Trusted-origin validation.
- Login and AI rate limiting.
- Baseline security headers.
- Authenticated business endpoints.
- Audited analyst actions.
- Sanitized validation and provider errors.
- AI context minimization.
- Git exclusion of secrets and local databases.

The supplied data is fictional but treated as sensitive.

This application is a development challenge implementation,
not a certified production healthcare system.

## Limitations and Future Improvements

- PostgreSQL and distributed coordination for larger deployments.
- Automated reconciliation of unmatched import records.
- Recovery of interrupted import jobs.
- Additional structured logging, metrics and tracing.
- Automated browser end-to-end tests.
- Stronger AI output validation and privacy controls.
- Live model verification covers representative scenarios,
  not every possible model response.
- AI recommendations may omit relevant follow-up actions
  or contain unsupported qualitative judgments.
- Browser print layouts may clip wide charts and tables
  or wrap large financial values.
- Production healthcare deployment requires additional
  encryption, monitoring, privacy and security assessment.

## Additional Documentation

- [Engineering Decisions](DECISIONS.md)
- [Business Rules](docs/BUSINESS_RULES.md)
- [Original Challenge](docs/CHALLENGE.md)

## Author

Sri Naga Charan Gampala

Built for the ERISA Recovery Software Engineer,
Claims Platform developer challenge.
