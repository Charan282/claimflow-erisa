# ClaimFlow Hosted Demonstration

## Purpose

The hosted demonstration provides reviewers with browser
access to ClaimFlow without installing local dependencies.

The original application remains available through the
main branch and its documented local setup instructions.

## Architecture

- React and TypeScript production frontend
- FastAPI backend
- SQLite database
- Multi-stage Docker build
- Non-root application runtime
- Single Uvicorn worker
- Same-origin frontend and API
- Render free web service

## Initialization

At container startup:

1. Apply Alembic database migrations.
2. Create the configured demonstration analyst.
3. Import the supplied fictional sample datasets.
4. Start the application server.

Initial sample baseline:

- 8 hospital accounts
- 65 claims
- 65 claim versions
- 13 validated payments
- 135 activities
- $106,663.24 recovered

## Security controls

- Authenticated analyst access
- Secure cookies over HTTPS
- Trusted origin validation
- Session revocation
- Sample-only CSV uploads in demo mode
- Upload size limits
- Non-root container execution
- API cache prevention
- Baseline HTTP security headers

Credentials are configured through environment variables
and must never be committed to Git.

## Hosted AI availability

Hosted AI is disabled by default and requires explicit
activation through CLAIMFLOW_DEMO_AI_ENABLED=true.

The hosted demonstration supports advisory claim summaries
and dashboard narratives through Groq's OpenAI-compatible
endpoint using openai/gpt-oss-20b.

The original local application continues to support Ollama
or a configurable OpenAI-compatible endpoint.

### Hosted AI configuration

- CLAIMFLOW_DEMO_AI_ENABLED=true
- LLM_BASE_URL=https://api.groq.com/openai/v1
- LLM_MODEL=openai/gpt-oss-20b
- LLM_API_KEY: server-side secret

Never commit provider credentials or expose them to the
frontend.

### Hosted AI privacy controls

Only restricted fictional financial and workflow facts
are transmitted to the external provider.

Patient identifiers, hospital and payer identities,
communication notes, and unrestricted source records
are excluded from the hosted AI context.

The demonstration must never receive real patient data.
It is not a production healthcare or HIPAA-compliant
deployment.

### Hosted AI resource controls

- One request per minute across the application instance.
- Thirty requests per rolling 24 hours per instance.
- One concurrent AI generation.
- 4,000-byte hosted input limit.
- 64 KiB provider response body limit.
- 1,800 maximum completion tokens.
- Configured provider timeout of 30 seconds.
- No automatic provider retries.
- HTTP 429 and Retry-After for rate-limit responses.

Quotas are process-local and reset when the instance
restarts. The byte limit is not an exact token count.
The HTTP timeout is not a strict end-to-end deadline.

Stopping a browser request does not guarantee that
provider processing stops.

AI outputs are advisory, require human review and do
not modify claim records or financial totals.

The selected hosting and inference plans are free-tier
plans. Provider limits and availability may change.

## Free hosting limitations

- The service may sleep after inactivity.
- Initial requests may experience a cold-start delay.
- SQLite storage is temporary.
- Changes and sessions may be lost when the instance resets.
- The demonstration workspace is shared.
- CPU and memory resources are limited.

Only fictional sample information may be used.

This demonstration is not a production healthcare
environment and must not receive real patient information.

## Verification

Before final cloud deployment:

- 982 automated tests passed.
- 15 production API security checks passed.
- 9 original production browser checks passed.
- 7 secured browser checks passed.
- Database integrity checks passed.
- ARM64 and AMD64 Docker builds passed before the
  final security changes.
- Frontend build and lint checks passed.

The final deployment configuration requires additional
cloud verification.

## Previous container verification (AI disabled)

- 982 automated regression tests passed.
- 15 production API security checks passed.
- 11 final cloud API checks passed.
- Final AMD64 container executed successfully.
- Non-root runtime verified: UID 999.
- Memory limit: 512 MiB.
- CPU allocation: 0.1 CPU.
- Observed memory after API testing: 83.4 MiB.
- No out-of-memory termination observed.
- Browser authentication and claims queue verified.
- Both hosted AI endpoints return HTTP 503 intentionally.

### Performance observations

Measured under AMD64 emulation with 0.1 CPU:

- Health endpoint: 0.01 seconds.
- Readiness endpoint: 0.02 seconds.
- Authentication: 5.71 seconds.
- Claims queue: 0.69 seconds.
- Recovery dashboard: 0.60 seconds.

Startup required a temporary increase to 1 CPU under
local AMD64 emulation. After startup, the original
0.1 CPU allocation was restored successfully.

These measurements are not production benchmarks.
Native cloud startup and HTTPS behavior remain
subject to deployment verification.


## Hosted AI backend verification

The hosted AI implementation passed 1,092 automated
backend tests with zero failures and two existing
dependency deprecation warnings.

Verification covers provider configuration, restricted
context, global quotas, response limits, authenticated
access, trusted origins, upstream rate-limit handling
and preservation of local AI behavior.

Local hosted AI Docker acceptance is complete.
Public deployment acceptance is complete.


## Final hosted AI Docker acceptance

The final Linux AMD64 production image was built and
verified locally using Docker.

Verification results:

- Backend automated tests: 1,092 passed, zero failures.
- Two existing dependency deprecation warnings.
- Frontend production build and ESLint: passed.
- Docker image reported size: 73.6 MB.
- Runtime user: non-root, UID 999.
- Runtime memory allocation: 512 MiB.
- Runtime CPU allocation after startup: 0.1 CPU.
- Observed memory after application activity: 92.11 MiB.
- No unexpected container restarts or OOM termination.
- Database integrity check: passed.
- Foreign key violations: zero.
- Sample accounts: 8.
- Sample claims: 65.
- Validated payments: 13.
- Sample activities: 135.
- Financial reconciliation difference: $0.00.

Hosted AI context verification:

- All 65 sample claim contexts passed.
- Four dashboard reporting periods passed.
- Maximum claim input: 1,567 bytes.
- Maximum dashboard input: 3,544 bytes.
- Configured input limit: 4,000 bytes.
- Oversized contexts: zero.
- No external inference requests consumed by context testing.

Live provider verification:

- Provider: Groq.
- Model: openai/gpt-oss-20b.
- Claim summary endpoint: HTTP 200.
- Dashboard narrative endpoint: HTTP 200.
- Controlled claim request duration: 2.29 seconds.
- Immediate subsequent dashboard request: HTTP 429.
- Retry-After: 58 seconds.
- Application-level shared quota confirmed.
- Browser rate-limit message confirmed.

These measurements represent local acceptance testing,
not production performance or peak-load benchmarks.

Public Render hosted AI acceptance is complete.


## Final public deployment acceptance

Acceptance date: December 6, 2026.

Public application:
https://claimflow-erisa.onrender.com

Deployment branch:
deployment/free-demo

Verified application commit:
b3fdff9bb6528f19c0057d87aa67a6a7976ae462

### Deployment verification

- Render Free web service.
- Docker production runtime.
- HTTPS application access.
- Successful database migrations.
- Automatic fictional dataset initialization.
- Healthy application and database readiness endpoints.

### Public API verification

- Public health and access-control checks: 9/9 passed.
- Analyst authentication: HTTP 200.
- Secure and HttpOnly session cookie attributes verified.
- Authenticated claims queue and dashboard access verified.
- Claim AI summary: HTTP 200.
- Dashboard AI narrative: HTTP 200.
- AI model: openai/gpt-oss-20b.
- Observed claim AI request duration: 1.61 seconds.
- Observed dashboard AI request duration: 2.18 seconds.
- Shared cross-endpoint quota: HTTP 429.
- Retry-After header: 59 seconds.
- AI availability after quota expiration verified.
- Logout and subsequent unauthorized access verified.

### Public browser acceptance

All 12 manual browser acceptance checks were completed
successfully by the developer:

1. Public login page.
2. Fictional demonstration notice.
3. Analyst authentication.
4. Claims queue and priority ordering.
5. All Claims page.
6. Claim details, payments and communication history.
7. Import history.
8. Recovery dashboard financial totals.
9. Hosted claim AI summary.
10. Hosted dashboard AI narrative.
11. Rate-limit warning.
12. Logout and protected access rejection.

### Final verification summary

- Backend automated tests: 1,092 passed.
- Frontend production build and lint: passed.
- Local Docker acceptance: 11/11 completed.
- Hosted context-size checks: 69/69 passed.
- Public health and access-control checks: 9/9 passed.
- Public browser acceptance: 12/12 completed.
- Sample financial reconciliation difference: $0.00.
- Selected monthly hosting plans: $0.00.

### Demonstration access

Demo analyst email:
demo@claimflow.example.com

The demonstration password is supplied privately to
authorized reviewers. API keys and passwords are not
included in the repository.

### Operational limitations

The free hosting instance may experience cold starts.
SQLite storage is ephemeral, and demonstration data
may reset following instance replacement or redeployment.

Application-level AI quotas are process-local and
reset when the application restarts.

AI-generated recommendations require analyst review.
Deterministic application calculations remain authoritative.

Observed response times are individual measurements,
not production performance benchmarks.

This deployment is intended exclusively for fictional
demonstration data and is not a production healthcare
system or a claim of regulatory compliance.
