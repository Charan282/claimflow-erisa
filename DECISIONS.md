# Engineering Decisions — ClaimFlow

This document explains the technical decisions I have taken while developing ClaimFlow, why I have taken those decisions, the challenges I faced, and the trade-offs I considered during development.

## 001 — Application Architecture

**Decision:** I decided to use React with TypeScript for the frontend and FastAPI with Python for the backend. I am maintaining both the frontend and backend in a single repository.

**Why I chose this approach:** I wanted to keep the frontend and backend separate so that I could develop and maintain them independently. I chose TypeScript because it helps me identify type-related issues during development itself. I went with FastAPI because it makes API development straightforward, provides built-in request validation, and automatically generates API documentation.

Keeping everything in a single repository also makes it easier for me and anyone reviewing the project to understand the structure and set up the application locally.

**Trade-off:** The only additional effort with this approach is that I need to run two separate servers during local development. Considering the flexibility and maintainability it provides, I felt this was a reasonable trade-off.

## 002 — Local Development API Communication

**Decision:** I configured Vite's development proxy to forward all `/api` requests from the frontend to the FastAPI backend.

**Why I chose this approach:** I did not want to hardcode the backend URL in different parts of the frontend. By using the Vite proxy, I can make API calls using relative paths. It also helps me avoid unnecessary CORS configuration during local development.

**Trade-off:** I understand that the Vite proxy is only meant for development. When I deploy the application to production, I will need to configure API routing separately.

## 003 — Frontend API Service Layer

**Decision:** I created a separate API service module instead of writing API calls directly inside React components. I am using the native Fetch API for communication with the backend.

**Why I chose this approach:** As the application grows, there will be multiple components communicating with the backend. If I write API calls inside every component, it becomes difficult to maintain the code and handle errors consistently.

By keeping API communication in a separate module, I can reuse the same logic across different components and make changes in one place.

I also decided not to introduce additional libraries at this stage because the native Fetch API is sufficient for my current requirements.

**Trade-off:** If I need features like request timeouts, caching, or advanced request handling in the future, I will have to implement them separately or introduce a suitable library based on the requirement.

## 004 — Backend Connectivity and Failure Handling

**Decision:** I implemented a health check endpoint in the backend and added a connectivity status indicator with a manual retry option in the frontend.

**Why I chose this approach:** Before building the actual business features, I wanted to make sure that the frontend and backend were communicating properly. I also wanted to check how the frontend behaves when the backend is unavailable.

Instead of allowing the application to crash or leaving the user confused, I wanted the frontend to clearly show that the backend is not reachable and provide an option to retry.

**How I tested it:** I first ran both servers and verified that the frontend was able to communicate with the backend. Then I manually stopped the backend server and checked whether the frontend was showing the connectivity failure correctly.

After that, I restarted the backend and used the retry option. I was able to establish the connection again without refreshing the browser.

**Trade-off:** Currently, the application checks backend connectivity when the page loads or when the user clicks the retry button. I have not implemented continuous polling because I felt it was not necessary at this stage.

## 005 — Dependency Management

**Decision:** I am using a Python virtual environment, a pinned `requirements.txt` file for backend dependencies, and an npm lock file for frontend dependencies.

**Why I chose this approach:** I wanted to make sure that anyone cloning this repository could install the required dependencies and run the application without facing unnecessary version-related issues.

It also helps me maintain a consistent development environment across different machines.

**Issue I faced:** During the initial frontend setup, the npm installation failed because some files in my existing npm cache were owned by the root user.

Instead of using sudo, forcing the installation, or changing global system permissions, I created a separate npm cache that my user account could access. This resolved the issue, and I was able to continue the installation without changing any application dependencies.

## 006 — Repository Hygiene

**Decision:** I configured the `.gitignore` file to exclude unnecessary local and generated files from the repository.

These include Python virtual environments, installed npm dependencies, generated build files, local databases, environment secrets, logs, and local uploads.

**Why I chose this approach:** I wanted to keep the repository clean and include only the files that are actually required to understand, develop, and run the project.

There is no point in committing files that can be generated again by installing dependencies or running the application. I also wanted to make sure that sensitive information and unnecessary local data do not accidentally get committed to Git.

The repository will mainly contain the application source code, required configuration files, documentation, and relevant challenge datasets.

## 007 — Incremental Verification

**Decision:** I decided to develop the application step by step and verify each milestone before moving to the next one.

**Why I chose this approach:** Rather than building the entire application and testing everything at the end, I wanted to identify and fix issues as early as possible.

This makes debugging easier because I know what changes I have recently made and where a particular issue might be coming from.

**What I have verified so far:**

- All three automated backend tests passed.
- Frontend TypeScript compilation passed.
- Frontend production build completed successfully.
- ESLint validation passed without errors.
- Frontend and backend communication is working properly.
- Backend connectivity failure and recovery scenarios were manually tested successfully.

**Current progress:** The database foundation, database integration tests, financial calculation tests, and migration lifecycle tests have now been implemented. At the completion of the database foundation milestone, all 204 automated backend tests passed.

**What is still pending:** Automated frontend tests, authentication, CSV import workflows, complete business-rule enforcement, and end-to-end application testing will be implemented as the corresponding features are developed.

My approach is to make sure that the existing functionality is stable before introducing new features, rather than adding everything at once and dealing with multiple issues later.

## 008 — Dataset Analysis Before Implementation

**Decision:** Before designing the database or implementing the import engine, I decided to inspect and profile all four supplied CSV datasets.

**Why I chose this approach:** I did not want to design the database based only on column names or assumptions. Understanding the actual data helped me identify relationships, missing values, duplicate records, inconsistent formats, and potential financial reconciliation problems.

I created separate Python scripts for dataset profiling, detailed data quality analysis, and inspection of dirty values.

**Findings:**

| Dataset | Source records |
|---|---:|
| Accounts | 8 |
| Claims | 65 |
| Activities | 135 |
| Payments | 16 |
| Total | 224 |

The analysis identified:

- 81 non-ISO date values.
- 11 monetary values requiring normalization.
- Two claims with missing payer names.
- One claim with a missing denial receipt date.
- Eight claims with missing follow-up dates.
- One duplicate payment record.
- Two payment records referencing unknown claims.
- A claim number shared by two different hospital accounts.

All observed non-ISO dates could be interpreted using the US month/day/year convention. However, 36 of those dates were ambiguous without a known source convention.

**Trade-off:** This analysis required additional effort before feature development, but it helped me avoid incorrect assumptions about claim identity, payment accuracy, and date handling.

The supplied datasets are examples, not a complete definition of every possible future input. The import engine must therefore validate incoming records independently rather than rely on these specific findings.

## 009 — SQLite, SQLAlchemy and Alembic

**Decision:** I selected SQLite as the local relational database, SQLAlchemy as the ORM, and Alembic for database schema migrations.

**Why I chose this approach:** The challenge requires an application that can run locally without unnecessary infrastructure setup. SQLite allows a reviewer to initialize the database without installing or configuring a separate database server.

SQLAlchemy provides a structured way to define models, relationships, constraints, queries, and transactions.

I selected Alembic because I wanted database schema changes to be explicit, reproducible, and version-controlled instead of automatically creating or modifying tables during application startup.

**Implementation:** The database location is configurable through DATABASE_URL. The default database is stored locally under backend/claimflow.db.

I enabled SQLite foreign key enforcement on database connections and configured a busy timeout to reduce immediate failures during temporary database locking.

**Trade-off:** SQLite has limitations around concurrent writes, type enforcement, and production-scale workloads. A future deployment with higher concurrency may require PostgreSQL and additional migration testing.

The local database is not encrypted, and this implementation should not be treated as a production-ready healthcare data environment.

## 010 — Claim Identity and Version History

**Decision:** I use the combination of account_id and claim_number as the external business identity of a claim, while maintaining an internal database-generated claim ID.

**Why I chose this approach:** The supplied data contains the same claim number under two different hospital accounts. Treating claim_number as globally unique would incorrectly merge unrelated claims and could associate payments or activities with the wrong hospital.

I also created a separate claim_versions table to preserve source claim history.

**Intended import behavior:**

- A newer valid source version updates the current source claim information.
- An older version must not overwrite newer information.
- An identical version can be skipped.
- Conflicting records with the same source timestamp require review.
- Historical source versions remain available for investigation.

I separated source_status from the application's workflow status so that incoming hospital data does not automatically erase an analyst's decisions.

**Trade-off:** Maintaining both a current claim record and historical versions introduces additional storage and synchronization requirements.

The database structure and uniqueness constraints are implemented. Version selection, conflict resolution, and workflow precedence must still be enforced by the import and workflow services.

## 011 — Monetary Precision and Financial Recovery

**Decision:** I store monetary amounts as integer cents rather than floating-point numbers.

**Why I chose this approach:** Financial calculations must remain accurate when processing payments, expected recovery, outstanding balances, and dashboard totals. Floating-point arithmetic can introduce rounding differences that are undesirable in financial reconciliation.

I use Decimal where decimal arithmetic is required, including recovery percentage calculations.

The financial service calculates recovery from actual recorded payments rather than claim status or promises mentioned in activity notes.

The current calculation rules are:

- Recovered amount equals the sum of accepted payments.
- Outstanding amount equals expected amount minus recovered amount, with a minimum of zero.
- Overpayment equals recovered amount minus expected amount, with a minimum of zero.
- Recovery percentage is undefined when the expected amount is zero.

**Trade-off:** Integer cents assume a two-decimal currency representation. Multi-currency support and currencies with different precision requirements would require additional design.

The current payment model supports positive payments. Refunds, reversals, and other financial adjustments are not yet supported.

## 012 — Payment Deduplication and Reconciliation

**Decision:** I use the combination of the internal claim ID and payment reference to identify a payment uniquely.

**Why I chose this approach:** Duplicate payment records must not increase the reported amount of money recovered.

The source data contains an exact duplicate payment and two payments referencing claims that do not currently exist.

My independent dataset analysis produced the following reconciliation baseline:

| Description | Amount |
|---|---:|
| Raw source payments | $111,843.79 |
| Duplicate payment | $2,780.55 |
| Unique payments | $109,063.24 |
| Unmatched payments | $2,400.00 |
| Matched payments | $106,663.24 |
| Reconciliation difference | $0.00 |

These figures are source-data analysis results, not amounts already imported into the application.

The planned import behavior is to skip identical duplicate payments, report conflicting payment references, and retain unmatched records as import issues for later investigation.

**Assumption:** A payment reference is unique within a claim. The same reference may appear under different claims. This assumption should be confirmed with the business before production use.

**Trade-off:** Unmatched payments are excluded from recognized claim recovery until they can be associated with a valid claim. This avoids overstating recovery but requires a reconciliation workflow.

## 013 — Appeal Deadlines and Missing Information

**Decision:** I calculate the appeal deadline as 180 calendar days after the denial receipt date, following the challenge's stated business rule.

**Why I chose this approach:** The denial date and the date the hospital received the denial are different business events. Using the denial date as a substitute could produce an incorrect deadline.

The source data includes a claim without a denial receipt date. I therefore allow the receipt date to be nullable and represent the corresponding appeal deadline as unknown.

I also preserve missing payer and follow-up information instead of inventing replacement values.

**Trade-off:** Claims with unknown deadlines cannot be prioritized using an exact deadline. The future work queue must clearly identify these records so that analysts can investigate them.

The 180-day calculation follows the challenge specification and is not intended as a general legal deadline calculator.

## 014 — Import Tracking and Data Quality Issues

**Decision:** I created separate import_runs and import_issues tables.

**Why I chose this approach:** Hospital files may contain valid records alongside invalid, duplicate, or incomplete records. I wanted to preserve visibility into what happened during each import rather than silently discard problematic information.

The import run model records the dataset type, filename, file hash, importing user, processing status, timestamps, and row counts.

The import issue model records the affected row, error code, severity, message, optional source payload, and resolution information.

The database includes constraints for nonnegative row counts, completed import reconciliation, and issue resolution attribution.

**Trade-off:** Retaining source payloads improves troubleshooting but may also retain sensitive information. Access to these records must be restricted, and raw payloads should not be written to ordinary application logs.

The import engine, retry behavior, issue resolution workflow, and unmatched payment reconciliation remain to be implemented.

## 015 — Activity History and Corrections

**Decision:** I created separate activities and activity_corrections tables rather than designing corrections as destructive updates to original notes.

**Why I chose this approach:** A payer representative may provide incorrect information, and an analyst may later need to correct an entry. Preserving the original activity and its correction history makes it possible to understand what was originally recorded and what subsequently changed.

The activity model supports calls, emails, chats, and notes.

I distinguish imported author names from authenticated application users so that historical source authors do not automatically become application accounts.

For imported activities, I introduced a source fingerprint field to support duplicate detection. Manual activities are not subject to the same fingerprint requirement.

**Trade-off:** A fingerprint based on source content could treat two genuinely identical interactions as duplicates. This is a limitation when the source does not provide a stable activity identifier.

The correction service must still enforce allowed fields, correction reasons, user attribution, effective history reconstruction, and transactional consistency.

Separate history tables alone do not guarantee immutability.

## 016 — Audit Logging and Claim Reopening

**Decision:** I created a centralized audit_logs table to record significant application operations.

**Why I chose this approach:** Changes to claims, financial records, import issues, and activity history may need to be investigated later. A centralized audit model provides a consistent structure for recording the actor, action, affected entity, relevant changes, reason, and timestamp.

The database requires a user and a nonempty reason for the canonical CLAIM_REOPENED audit action.

I also tested that a claim update and its audit record can be committed together, and that an invalid audit record causes the associated transaction to be rolled back.

**Trade-off:** The centralized entity reference is flexible but does not provide a database foreign key to every possible audited entity.

The service layer must enforce canonical actions, authorization, correct actor attribution, sensitive-data redaction, and append-only audit behavior.

Passwords, authentication tokens, and unnecessary patient information must not be included in audit records.

## 017 — UTC Timestamps and Business Dates

**Decision:** I distinguish business dates from application event timestamps.

**Why I chose this approach:** Dates such as service dates, denial receipt dates, payment dates, and appeal deadlines represent calendar-based business events.

Application events such as imports, audit entries, and corrections require consistent timestamps for historical ordering.

I implemented a custom SQLAlchemy UTCDateTime type that requires timezone-aware datetime values, normalizes them to UTC for storage, and restores UTC timezone information when they are read through the ORM.

Alembic renders this custom application type as a standard database DateTime column.

**Trade-off:** SQLite does not independently enforce the application's timezone normalization rules. Direct database writes outside the ORM could bypass those rules.

The import engine must still apply an explicit timezone policy when source timestamps do not contain timezone information.

## 018 — Database Constraints and Transaction Boundaries

**Decision:** I use database-level constraints in addition to planned application-level validation.

**Why I chose this approach:** Application validation provides useful error messages, but database constraints provide another layer of protection against invalid or inconsistent records.

The schema contains ten application tables, 95 columns, 51 check constraints, 14 foreign keys, five unique constraints, and 17 explicit indexes.

I selected restrictive foreign key deletion behavior for records whose removal could damage historical or financial relationships.

Database sessions are managed through a shared dependency, while transaction commits are controlled explicitly by the relevant application service.

**Trade-off:** SQLite does not enforce every declared string length or application type restriction. API schemas and service-level validation are still necessary.

Database constraints also cannot enforce every business workflow, such as selecting the latest claim version or authorizing a status transition.

## 019 — Migration Reproducibility and Testing Strategy

**Decision:** I test database models using isolated temporary databases and separately test the actual Alembic migration lifecycle.

**Why I chose this approach:** SQLAlchemy model tests verify model behavior, but they do not independently prove that a reviewer can initialize the database using the migration files.

I therefore added subprocess-based integration tests that execute Alembic commands against temporary SQLite databases.

The initial migration revision is 99e8cd4b233d.

I also created a schema verification script that compares the migrated database against SQLAlchemy metadata, including column types, nullability, defaults, keys, constraints, and indexes.

**Verified results at the database foundation milestone:**

- 204 automated backend tests passed.
- All 15 migration integration tests passed.
- Zero schema differences were detected.
- SQLite integrity checks passed.
- No foreign key violations were detected.
- Fresh database initialization succeeded.
- Downgrade and re-upgrade succeeded on an empty test database.
- Repeated upgrade commands succeeded.
- The actual application database remained empty after testing.

**Trade-off:** Migration integration tests take longer because they execute separate Python processes. I considered this acceptable because they verify the actual installation mechanism.

Downgrade testing verifies schema recreation on an empty database, not preservation of existing application data.

## 020 — Database Foundation Scope and Future Work

**Decision:** I am treating the database foundation as a completed engineering milestone rather than a completed claims management application.

**Why I chose this approach:** A reliable database is necessary, but the challenge ultimately evaluates whether claims analysts can perform their daily work efficiently.

The next development priorities are:

- Authentication and authorization.
- CSV normalization, validation, and import processing.
- Claim version selection and conflict handling.
- Deadline-based claim prioritization.
- Claim details and payment history.
- Activity logging and correction workflows.
- Status transitions and claim reopening.
- Recovery analytics.
- Configurable AI-generated summaries and narratives.
- Frontend integration and end-to-end verification.

**Known limitations at this milestone:**

- The application database is initialized but contains no imported records.
- Authentication and authorization are not yet implemented.
- The existing health endpoint does not yet verify database readiness.
- Service-level workflow and audit enforcement remain incomplete.
- SQLite encryption is not configured.
- Two dependency deprecation warnings remain outstanding.
- A complete clean-clone installation test remains necessary.
- Production security, scalability, backup, and recovery requirements have not been validated.

I intend to address these limitations according to the needs of the remaining application features rather than add infrastructure that is not required by the current challenge.


## Authentication and authorization

### Context

ClaimFlow handles sensitive healthcare claims information.
Analysts must authenticate before accessing protected
business functionality.

### Decisions

- Use Argon2id for password hashing, with randomly
  generated salts and configurable hashing parameters
  maintained in the security module.
- Require passwords between 15 and 128 characters
  during analyst provisioning.
- Provision analyst accounts through an interactive CLI
  rather than public registration or default credentials.
- Generate opaque session tokens using cryptographically
  secure randomness with 256 bits of entropy.
- Store only SHA-256 session token hashes in SQLite.
- Use server-side sessions with a configurable fixed
  lifetime, defaulting to eight hours.
- Deliver session tokens through host-only HttpOnly
  cookies with SameSite=Lax and a restricted API path.
- Support Secure cookies for HTTPS deployments.
- Revoke sessions on logout and make repeated logout
  requests idempotent.
- Require an exact trusted Origin for authentication
  requests that change server state.
- Centralize session authentication in a reusable
  FastAPI dependency for future protected endpoints.
- Return generic credential errors and sanitized
  request validation errors.
- Limit login attempts to ten requests per client IP
  within a rolling sixty-second window.
- Record analyst provisioning, successful login,
  failed credential verification, and session
  revocation through audit events.
- Apply baseline security headers and disable caching
  for API responses.
- Use React hooks, native Fetch, TypeScript, and CSS
  for frontend authentication without additional
  state-management or HTTP client dependencies.
- Restore authentication through GET /api/auth/me
  instead of storing credentials or tokens in browser
  localStorage or sessionStorage.

### Tradeoffs and limitations

- The rate limiter is process-local and resets when
  the backend restarts. A distributed deployment
  requires shared rate-limiting infrastructure.
- SQLite is suitable for this local challenge but
  production healthcare workloads require additional
  infrastructure and security controls.
- Local development uses HTTP; deployed environments
  must use HTTPS and Secure cookies.
- Session expiration is fixed rather than sliding.
- Account reactivation may restore previously issued
  unexpired sessions unless those sessions are revoked.
- Password rehash detection exists, but automatic
  rehashing during login is not yet integrated.
- Session retention and expired-session cleanup remain
  future improvements.
- Frontend authentication has been manually verified
  in the browser; automated frontend tests remain
  future work.
- Production request-size limits, distributed rate
  limiting, trusted proxy configuration, and frontend
  Content Security Policy require further hardening.
- This implementation does not claim HIPAA compliance.

### Verification

Authentication is covered by password security tests,
session token tests, analyst provisioning tests,
database constraints, migration tests, authentication
service tests, HTTP integration tests, and API security
tests.

The backend regression baseline at this milestone is
497 passing automated tests.

The frontend production build and ESLint checks pass.
The browser verification checklist covers login,
invalid credentials, session restoration, logout,
password visibility, responsive layout, and backend
connection recovery.

## CSV import and data quality decisions

### CSV parsing and normalization

Use Python's standard CSV library rather than introducing
a dataframe dependency for transactional imports.

Accept UTF-8 files, including UTF-8 BOM, normalize header
whitespace and case, and allow additional source columns.

Required headers are dataset-specific. Missing or
duplicate normalized headers fail the file-level import.

Malformed row widths are recorded as row-level issues
when the surrounding CSV structure remains parseable.

Preserve identifier leading zeros. Normalize monetary
values to integer cents and accept supported ISO and
US month/day/year date formats.

Timezone-naive source timestamps are interpreted as UTC.
This is an assumption because the source does not provide
an explicit timezone contract for naive timestamps.

### Claim identity and history

Claims are identified by account ID and claim number,
rather than claim number alone.

Source versions are retained separately from the current
claim record. Older versions must not overwrite newer
source facts. Identical versions are skipped, while
conflicting content at the same timestamp requires review.

Source status and analyst workflow status are separate
concepts. Imported payment status is not evidence that
money has actually been received.

### Payment integrity

Payments are deduplicated using claim identity and
payment reference.

Identical payment records are skipped. Conflicting
records require review rather than silently overwriting
previously accepted financial transactions.

Unmatched payments are excluded from recovered revenue
and recorded as import issues.

The supplied sample contains one duplicate payment
worth $2,780.55 and two unmatched payments totaling
$2,400.00.

Validated recovered money is $106,663.24, with a
reconciliation difference of zero.

### Activity history

Imported activities use normalized source fingerprints
for duplicate prevention.

Imported author names are historical attribution and
do not automatically create authenticated users.

Identical source communications may be indistinguishable
without a stable upstream activity identifier.

### Import orchestration

Import attempts are registered independently of their
business processing transaction.

Accepted records, row issues and completion audit records
are committed together. Unexpected processing failures
roll back the business transaction and record a failed run.

Imports are serialized within the backend process.
This is not a distributed locking mechanism.

The API uses raw CSV request bodies with a 5 MiB upload
limit and synchronous processing in a worker thread.

Import history and issue responses require authentication.
Raw rejected source payloads are not exposed through
the import issue API.

### Frontend import experience

Use native React and TypeScript components without
additional frontend dependencies.

Provide dataset selection, file upload, processing
results, import history, issue inspection and pagination.

Display completed-with-issues separately from completed
and failed imports.

### Verification

The sample datasets were imported through both isolated
verification scripts and the authenticated browser UI.

The persistent database contained:

- 8 hospital accounts.
- 65 claims and 65 claim versions.
- 13 validated payments.
- 135 historical activities.
- $106,663.24 in actual recovered payments.

SQLite integrity and foreign key checks passed.

An incorrect dataset selection was rejected and retained
in import history. Repeated payment imports did not
increase recovered money.

### Known limitations and future improvements

- Automatic reconciliation of previously unmatched
  payment issues is not implemented.
- Repeated rejected rows create separate issue occurrences.
- Interrupted import runs may remain in processing status.
- Import serialization is limited to one backend process.
- Large imports are processed in memory.
- Payment reversals and negative adjustments require a
  defined source contract.
- Frontend automated tests and centralized session
  expiration handling remain pending.
- SQLite is appropriate for the local challenge but this
  implementation does not claim production healthcare
  regulatory compliance.
- The populated application database is excluded from Git.

## Prioritized Analyst Work Queue

### Queue eligibility

I decided to determine queue eligibility using both the
workflow status and the actual financial position of a claim.

Claims with a final denial are excluded from the active queue.
Claims without an outstanding balance are also excluded.

A claim marked Paid can remain eligible when its actual
recorded payments do not cover the expected recovery amount.
Such claims display a financial discrepancy warning.

This prevents an imported status from incorrectly representing
money that has not actually been recovered.

### Deadline prioritization

The queue prioritizes claims using:

1. Earliest reliable appeal deadline.
2. Highest outstanding amount for equal deadlines.
3. Stable internal claim identifier for equal priorities.

Appeal deadlines are calculated using 180 calendar days
from the denial receipt date.

Missing, inconsistent or unrepresentable deadlines are
classified as requiring verification.

### Handling inconsistent source dates

During browser testing, I observed two claims with
historical denial receipt dates that preceded their
recorded denial dates.

Although their calculated deadlines were mathematically
valid, the underlying date relationships were inconsistent.

I decided not to invent corrected dates or remove these
claims from the queue.

Instead, unreliable deadlines are excluded from confirmed
deadline prioritization and exposed through a dedicated
deadline review filter.

Original source dates and financial balances remain unchanged.

This is an explicit engineering interpretation of the
challenge's dirty-data and prioritization requirements.

### Financial calculations

Payment totals are aggregated in a database subquery
rather than queried individually for each claim.

Financial values are represented using integer cents.

Outstanding recovery is calculated from expected recovery
minus recorded payments, with a minimum value of zero.

### Workspace usability

The authenticated workspace opens directly to the work queue.

Analysts can search claims, filter by workflow status and
deadline category, navigate paginated results, and access
the existing data import interface.

Summary cards represent the entire eligible queue.
Clicking a deadline summary card clears unrelated filters.

### Security

The queue endpoint requires an authenticated analyst session.

The response excludes patient references and denial narratives
because these are not required for queue prioritization.

API responses are marked as non-cacheable.

### Verification

The supplied sample data produced the following results
as of December 5, 2026:

- Eligible claims: 57
- Outstanding recovery: $1,242,655.04
- Confirmed overdue claims: 1
- Deadlines requiring verification: 3
- Paid status discrepancies: 1

The complete backend suite passed 703 automated tests.

Frontend production build, lint, browser acceptance checks,
dependency validation and Alembic consistency checks passed.

### Trade-offs and future improvements

The current queue aggregates payments in SQL but performs
final eligibility evaluation, filtering, sorting and pagination
in Python.

This is suitable for the challenge dataset but should move
toward database-side processing for larger workloads.

The current date is determined by the backend server.
A configurable business timezone is a future improvement.

Frontend navigation currently uses React state rather than
URL-based routing.

Frontend browser acceptance checks are manual.
Automated browser coverage remains a future improvement.

## Claim Detail Workspace and Historical Records

### Design decisions

I implemented a separate claim lookup and detail workspace
so analysts can investigate any claim, including claims
that are no longer eligible for the daily work queue.

The priority queue is intended for actionable work,
whereas All Claims provides access to the complete
claim inventory.

I use the internal claim identifier for detail endpoints
because the same external claim number can exist across
different hospital accounts.

### Financial integrity

Claim financial summaries are calculated from recorded
payments rather than workflow status or payer statements.

Outstanding balances are floored at zero, while
overpayments are reported separately.

Claims marked Paid with outstanding balances remain
visible with a financial discrepancy warning.

### Historical integrity

Payment records, activities, activity corrections and
source claim versions are exposed through separate
paginated endpoints.

Original activity records remain unchanged when
corrections exist. Source versions are ordered by their
source timestamps, and the current version is identified
explicitly.

### Deadline validation

Missing denial receipt dates and inconsistent denial
dates require analyst verification rather than producing
potentially misleading appeal deadlines.

### Privacy and performance

All claim endpoints require an authenticated analyst.

Claim inventory responses exclude unnecessary patient
references and detailed denial information.

Historical records are retrieved on demand using
database-level pagination.

Activity corrections are retrieved in batches for the
requested activity page rather than through individual
queries for every activity.

### Frontend usability

The analyst workspace supports navigation between the
priority queue, all claims, imports and claim details.

List state is preserved when navigating into and out of
claim details.

The detail workspace separates financial information,
payments, activities and source versions.

### Verification

- 50 additional claim detail integration tests passed.
- Full backend regression suite: 753 passing tests.
- Frontend production build and lint passed.
- Dependency integrity check passed.
- Alembic detected no schema differences.

### Current limitations

Activity creation and correction write operations are
implemented in the subsequent development milestone.

Claim lifecycle changes and reopening are not yet
available through the analyst workspace.

Frontend browser acceptance has been performed manually.
Automated frontend end-to-end coverage remains pending.

Two upstream dependency deprecation warnings remain.
Neither currently causes a test failure.

## Activity Management and Correction History

### Decision

I implemented activity creation and correction through
a separate service rather than placing the business
logic directly inside the API routes.

I chose append-only correction records so that the
original activity is never overwritten.

### Reasoning

Analysts may enter incorrect information while recording
payer communications. I wanted them to correct mistakes
without losing the original information or historical
context.

Each correction records the previous values, corrected
values, reason, analyst identity and timestamp.

### Concurrency and security

I introduced an expected correction ID to reject
corrections submitted against outdated activity history.

The backend obtains analyst identity from the authenticated
session. Both write endpoints require a trusted origin.

For SQLite, I used an immediate write transaction to
serialize competing writes.

### Audit and financial integrity

Activity changes and their corresponding audit records
are saved in the same database transaction.

If either operation fails, the transaction is rolled back.

Activity notes and corrections do not modify recovered
or outstanding amounts. Financial calculations remain
based on validated payment records.

### Testing

I added 32 service regression tests and 30 API integration
tests after completing 12 initial verification scenarios.

The complete backend regression suite passed all 815
tests in 44.48 seconds after route import consolidation.

Alembic reported no new upgrade operations. Compilation
and Git whitespace checks also passed.

Two existing dependency deprecation warnings remain.

### Trade-offs

Append-only corrections require additional storage and
history retrieval logic, but provide better traceability.

Frontend integration and dedicated concurrent-request
testing remain separate development tasks.

## Claim Lifecycle and Analyst Workspace

### Implementation
- Added authenticated claim status transitions.
- Added final denial and reopening with mandatory reopening reasons.
- Preserved analyst-controlled workflow across recurring imports.
- Added optimistic concurrency checks using workflow status and revision timestamp.
- Serialized SQLite import and lifecycle write transactions.
- Added attributed lifecycle audit history.
- Integrated React activity creation and append-only corrections.
- Displayed effective activity values while preserving original records.
- Added final denial confirmation and workflow management controls.
- Refreshed claim inventory after successful mutations.

### Business Guarantees
- Workflow status does not determine actual financial recovery.
- Final denial removes claims from the actionable queue.
- Closed claims remain accessible through the claim inventory.
- Reopening preserves historical records.
- Payer statements do not create payment records.

### Verification
- 919 backend tests passed.
- Both concurrent import and lifecycle execution orders passed.
- TypeScript compilation and production build passed.
- ESLint validation passed.
- Alembic reported no pending schema changes.

### Known Limitations
- SQLite serializes write transactions, limiting write concurrency.
- Inventory filters reset after successful mutations.
- Activity ordering follows original activity dates.
- Two upstream dependency deprecation warnings remain.
- Final browser acceptance and automated frontend testing remain pending.

## Recovery Analytics Dashboard

### Implementation
- Added authenticated recovery analytics endpoint.
- Aggregated payments before joining claim records.
- Reused claim-level financial calculations.
- Separated lifetime balances from payment-period metrics.
- Added current and previous calendar-month recovery.
- Added monthly recovery trends with zero-filled months.
- Added hospital and payer recovery breakdowns.
- Combined payer capitalization variants for reporting.
- Preserved original imported payer values and snapshots.
- Retained unknown payers as a separate reporting group.
- Added responsive React analytics and reporting filters.

### Financial Guarantees
- Only validated payment records contribute to recovery.
- Multiple payments do not duplicate expected claim amounts.
- Overpayments cannot offset another claim's outstanding balance.
- Date filters do not modify lifetime financial balances.
- Closed claims remain included in lifetime analytics.

### Known Limitations
- Monthly aggregation targets SQLite.
- Claim-level grouping currently occurs in Python.
- Payer aliases beyond ASCII capitalization require review.
- Analytics use current payer attribution.
- Multi-query snapshot consistency requires further hardening.
- Appeal-risk reporting remains available through the work queue.
- Automated browser testing remains pending.

---

## Advisory AI Architecture

**Decision:** Implement AI as an optional, read-only advisory
layer using an OpenAI-compatible Chat Completions endpoint.

**Why:** Analysts benefit from summarized claim histories and
recovery narratives, but probabilistic model output must not
replace deterministic financial calculations or workflow rules.

### Implementation

- Configurable LLM base URL, model and API key.
- Local Ollama support without requiring a paid API.
- On-demand claim summaries and dashboard narratives.
- Authenticated endpoints with trusted-origin validation.
- Five requests per analyst per minute.
- One concurrent generation per backend process.
- Database transactions released before provider inference.
- Bounded communication history and context size.
- Corrected activity values included in claim summaries.
- Free-text communication notes and denial reasons excluded
  from non-loopback provider requests.
- Sanitized provider errors.
- Safe React rendering of generated content with basic
  headings, bold text, paragraphs and bullet points.
- No raw HTML injection or additional rendering dependency.
- No persistent storage of generated AI responses.
- No AI-driven changes to claims, payments or workflow status.

### Business safeguards

Validated payments remain the source of truth for recovery.
Payer promises and communication notes are not payment evidence.
Appeal deadlines and financial balances are calculated by
application code rather than delegated to the language model.

Generated recommendations require analyst verification.

### Verification

- 14 automated AI endpoint regression tests passed.
- Full backend regression suite: 954 passed, zero failures.
- Python dependency integrity check passed.
- Alembic schema consistency check passed.

### Limitations and future improvements

- Live local-model verification was subsequently completed
  using Ollama and Llama 3.1. See the final verification
  section below.
- Mocked provider tests do not establish model factual accuracy.
- Prompt instructions reduce but cannot eliminate hallucinations
  or prompt-injection risks.
- Context minimization is not complete de-identification.
- Loopback endpoints do not guarantee that downstream
  inference remains local.
- External providers require an appropriate privacy and
  security assessment before processing sensitive data.
- Rate limiting and concurrency controls are process-local.
- Cancelling a browser request may not stop backend inference.
- Production deployments would require distributed limits,
  stronger output validation, monitoring and privacy controls.

---

## Interactive Outstanding Recovery Shortcut

**Finding:** During manual browser acceptance testing,
the outstanding recovery metric was identified as
a non-interactive display.

**Decision:** Introduce an alternative server-side
sorting mode based on descending outstanding balances.

### Implementation

- Preserve deadline-first sorting as the default.
- Sort the entire eligible inventory before pagination.
- Preserve financial totals and claim eligibility.
- Provide visual feedback for the selected sorting mode.
- Restore default priority through existing deadline
  shortcuts and the Eligible claims card.
- Retain deadline warnings in the financial sorting view.

### Verification

Manual browser testing confirmed that selecting
Outstanding recovery displays the highest outstanding
claims first while preserving the financial summary.

No database schema changes or additional dependencies
were required.

---

## Final AI Grounding and Application Verification

### Findings

Live local-model testing identified several limitations:

- The dashboard narrative incorrectly described November
  as the only month with recorded recovery.
- Claim summaries could misinterpret known workflow status
  or confuse existing validated payments with unconfirmed
  additional payments.
- Generated Markdown symbols reduced readability.
- UTC reporting dates and unapplied date inputs could
  cause reporting-period ambiguity.

### Decisions and implementation

- Calculate monthly recovery trend facts deterministically
  before truncating the monthly history sent to the model.
- Supply the number of months with recorded recovery,
  peak recovery month, peak contribution and recovery
  outside the peak month.
- Supply explicit verified claim status and payment facts.
- Strengthen prompts to distinguish financial evidence
  from communication statements and recommendations.
- Render basic AI formatting safely using React elements
  without injecting raw HTML.
- Explicitly label UTC reporting dates and applied payment
  periods.
- Preserve separate draft and applied dashboard filters.
- Retain deterministic application calculations as the
  authoritative source of financial and deadline information.

### Final verification

- Full backend regression suite: 970 passed, zero failures.
- Seven new deterministic AI trend regression tests passed.
- Two existing dependency deprecation warnings remain.
- Python dependency integrity check passed.
- Alembic schema consistency check passed.
- Frontend production build and ESLint passed.
- Backend health and database readiness checks passed.
- Fresh repository installation was verified before the
  final refinement changes.
- Initial and recurring sample import verification passed.
- Live Ollama/Llama 3.1 claim summary and dashboard
  narrative generation were verified in the browser.
- Manual activity creation and correction checks passed.
- Manual final-denial, queue exclusion, reopening and
  workflow history checks passed.

### Sample financial reconciliation

| Item | Amount |
|---|---:|
| Raw payment records | $111,843.79 |
| Duplicate payment excluded | $2,780.55 |
| Unmatched payments excluded | $2,400.00 |
| Validated recovery | $106,663.24 |
| Reconciliation difference | $0.00 |

### Live AI verification

The revised dashboard narrative correctly identified:

- October 2026 recovery: $5,704.50.
- November 2026 recovery: $100,958.74.
- Two months with recorded recovery.
- November contribution: 94.65 percent.

The revised claim narrative correctly identified the
Appealed workflow status, existing validated payment,
remaining outstanding balance and appeal deadline.

### Remaining limitations

Deterministic context improves factual grounding but
does not guarantee accurate model-generated responses.

The model can still produce generic recommendations,
unsupported qualitative judgments or omit important
follow-up considerations.

The lightweight formatter supports basic formatting,
not the complete Markdown specification.

Browser acceptance was performed manually. Automated
browser end-to-end coverage remains future work.

Print layouts may clip horizontally scrollable content,
wrap large financial values or display date inputs
differently from the applied reporting period.

SQLite, process-local coordination, privacy controls and
observability require additional hardening before a
production healthcare deployment.

No new database migrations or application dependencies
were required for these final refinements.

## Optional hosted demonstration

### Decision: Single-container deployment

Package the compiled React frontend and FastAPI backend
in one Docker image to simplify deployment and avoid
cross-origin configuration complexity.

### Decision: Temporary SQLite storage

Use SQLite on a free hosting instance rather than introduce
a paid database dependency. Automatically initialize the
fictional sample datasets when a new instance starts.

Trade-off: Demonstration changes are not durable across
instance replacement.

### Decision: Restricted demonstration imports

Accept only byte-for-byte copies of the original sample
datasets when hosted demo mode is enabled.

Trade-off: Reviewers must run the original local application
to evaluate imports using modified or unseen datasets.

### Decision: Disable hosted AI initially

Preserve the complete local AI implementation while
preventing external inference requests from the hosted
demonstration until privacy and spending controls are
verified.

### Decision: Separate deployment branch

Keep optional hosting changes on deployment/free-demo
without changing the original challenge submission
on main.

### Future improvements

- Persistent database storage
- Individual reviewer accounts
- Stronger abuse prevention
- Production monitoring
- Automated browser acceptance tests
- Privacy-reviewed hosted AI integration
- Durable import and audit history

## Optional hosted AI demonstration

The original challenge submission remains on main.
Hosted deployment enhancements are maintained on
deployment/free-demo.

Groq was selected for the optional fictional-data
demonstration using its free-tier OpenAI-compatible
inference service.

Hosted AI requires explicit activation, a restricted
provider configuration and server-side credentials.

A dedicated allowlist restricts outbound AI context.
Unrestricted patient identifiers, communication notes,
hospital identities and payer identities are excluded.

Application-level request quotas, bounded input and
response sizes, single-generation concurrency and
sanitized provider errors reduce resource consumption
and exposure.

Trade-offs:

- Hosted AI receives less context than local AI.
- Hospital-specific and payer-specific AI observations
  are intentionally limited.
- Quotas reset with the application process.
- Free-tier availability is not guaranteed.
- Browser cancellation does not guarantee cancellation
  of upstream inference.
- The deployment is for fictional demonstration data,
  not production healthcare use.

Backend regression verification: 1,092 tests passed.
Local hosted AI acceptance is complete.
Public hosted deployment acceptance is complete.


## Observed hosted AI limitations

Live hosted inference was evaluated using the supplied
fictional claims dataset.

The reviewed claim summary reproduced the expected
financial amounts, workflow status, payment count,
appeal deadline and communication count.

The reviewed dashboard narrative reproduced the
compared financial totals and monthly recovery amounts.

However, the generated narratives demonstrated
reasoning and presentation limitations:

- An overdue follow-up was not explicitly recognized.
- Some dashboard conclusions contradicted the supplied
  monthly recovery facts.
- The model incorrectly identified the largest
  workflow backlog.
- Some causal explanations were unsupported by the data.
- Lifetime and selected-period totals were occasionally
  interpreted inconsistently.
- Markdown tables and some formatting markers were
  displayed as plain text.

Decision:

Accept hosted AI for fictional demonstration purposes
with these documented limitations.

Deterministic application calculations remain the
authoritative source of financial and workflow facts.

AI-generated recommendations require human review
and must not be treated as verified operational,
financial or legal decisions.

Future improvements could include structured output,
deterministic factual validation, explicit overdue
follow-up indicators and improved response rendering.

No additional feature development is required for
the current demonstration scope.


## Final deployment and acceptance decision

The original coding challenge implementation remains
on the main branch.

The optional hosted demonstration is maintained on
deployment/free-demo to preserve the original local
development and evaluation workflow.

The hosted implementation successfully completed:

- 1,092 automated backend tests.
- Frontend production build and lint.
- Local Docker acceptance.
- Public API acceptance.
- Both live hosted AI endpoints.
- Shared application-level AI quota verification.
- All 12 manual public browser acceptance checks.

The sample financial reconciliation difference is $0.00.

The selected infrastructure and inference plans have
a combined monthly subscription cost of $0.00.

Decision:

Accept the application for coding challenge submission
with the documented demonstration limitations.

No additional infrastructure or feature expansion is
required for the current submission scope.

Future production work would require durable database
storage, distributed rate limiting, stronger operational
monitoring, authorization refinement, comprehensive
security assessment and appropriate healthcare privacy
and compliance controls.

The application is a fictional demonstration and
must not be used to process real patient information.
