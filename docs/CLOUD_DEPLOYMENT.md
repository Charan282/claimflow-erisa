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

AI generation is temporarily disabled in hosted demo mode.

The original local application supports AI claim summaries
and dashboard narratives through Ollama or a configurable
OpenAI-compatible endpoint.

External AI integration requires separate privacy,
availability and spending-control verification.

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

## Final container verification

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
