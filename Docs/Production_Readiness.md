# Agentic Routing - Production Readiness

*Code-aligned release plan. Updated December 24, 2026.*

## Decision

Keep the current release a synthetic-data demonstration. It is not approved for passenger
rebooking, dispatch, or airline operations.

## Current baseline

| Area | Current behavior |
|---|---|
| Application | Gradio 5.50.0; local `run.sh` launcher opens the local app in Chrome. |
| Routing | NetworkX path enumeration, OR-Tools integer allocation, independent validator. |
| Models | Three checked synthetic pre-trained models; inference does not train. |
| LLM features | Optional note summary and scenario text-to-JSON conversion; Chat uses Chroma retrieval over `Data/` and `Docs/`, cites sources, and is constrained to retrieved knowledge. |
| Scenarios | Editable JSON presets in root `Scenarios/`, loaded or created from Optimize tab; effective settings and exact inputs are saved per run. |
| Plots and outputs | Nine HTML and nine SVG plots, plus run-specific solution, report, and log artifacts. |
| Tests | 73 passing tests in the latest verified local run; check `Docs/VERIFICATION.md`. |
| Deployment | CI and an opt-in Hugging Face upload workflow exist; production operation is not verified. |

## 1. Current code and gaps

The app feeds explicit scenario controls into typed shared state, nine LangGraph nodes, and a
deterministic optimization backend. An optional LLM can interpret a planning note into reviewable
Scenario JSON or answer system-help questions. Users review converted JSON before applying it.
LLMs cannot mutate authoritative controls silently, allocate passengers, or validate solutions.

| Component | Current behavior | Work needed before operational use |
|---|---|---|
| Data | Reproducible synthetic CSVs and editable UI tables. | Authorized real data, provenance, freshness, privacy, and quality controls. |
| Routing | Fixed flight-leg graph and connection allowance. | Flight instances, timetables, transfer rules, delays, and live changes. |
| Solver | Integer CP-SAT allocation with explicit status and independent checks. | Scale benchmarks, bounded workloads, service objectives, and operational integrations. |
| Models | Synthetic demand, risk, and cost predictors with release metadata. | Representative data, calibration, drift monitoring, and domain approval. |
| Reports | Per-run local HTML/SVG plots and output snapshots. | Per-user access, durable storage, retention, and audit policy. |
| Chat | Provider-backed, source-cited RAG answers using a persistent Chroma index that refreshes when source files change. | Authentication, abuse limits, privacy review, and service monitoring. |

A passing synthetic test suite is not production qualification. Do not connect live reservations
until operational, legal, privacy, security, and safety reviews are complete.

## 2. Priority 1 - Data, access, and safe failure

Before connecting operational data, establish who can submit a scenario, which records users may
access, and which outputs they may download. Add authentication and authorization at the service
boundary, not only in the UI.

- Document contracts for passengers, flight instances, capacities, fares, delay inputs, and
  timestamps. Validate freshness, units, duplicates, and missing values on ingestion.
- Keep credentials in a managed secret store. Never bundle API keys, passenger data, or private
  schedules in source, prompts, logs, or sample reports.
- Bound request size, row counts, total demand, concurrency, solver time, and memory. Return useful
  errors without leaking sensitive input or stack traces.
- Define audit events for scenario submission, model version, solver status, validation result,
  user review, and any external action.
- Keep the independent validator and add domain checks for schedules, connections, passenger rules,
  and policy constraints before releasing any decision.

**Gate:** security and privacy reviews, synthetic penetration and adversarial-input tests, and
documented incident response must pass before real data is enabled.

## 3. Priority 2 - Timetables, solver performance, and human review

- Replace airport-to-airport legs with dated flight instances, departure and arrival times, minimum
  connection times, inventory, and disruption state.
- Define service priorities, fairness rules, and recovery policy with operations owners. Keep hard
  constraints explicit; never silently relax them when a solve is infeasible.
- Benchmark path growth, memory, solve time, and recovery on representative peak-size scenarios.
  Keep feasible, optimal, infeasible, and time-limited statuses distinct.
- Make each proposal reviewable by an authorized operator. Require separate confirmation and
  idempotency checks before a booking or rebooking API is called.
- Test concurrent inventory and schedule changes. Revalidate against live state immediately before
  committing an operational action.

The current app has no booking or rebooking integration. Adding one is a separate high-impact
project requiring independent authorization and transaction safeguards.

## 4. Priority 3 - Model release and LLM boundaries

The shipped models are synthetic demonstration artifacts. Operational use requires new datasets,
independent evaluation, and named model approval. Training remains offline and separate from route
requests.

| Release step | Required control |
|---|---|
| Dataset | Document origin, permitted use, representativeness, label quality, and time coverage. |
| Evaluation | Use chronological and route/region holdouts; report calibration, cohort errors, and severe failures. |
| Approval | Record reviewer, intended use, limitations, immutable checksum, and rollback target. |
| Monitoring | Detect missing inputs, calibration drift, outages, and subgroup regressions; define stop-use thresholds. |
| Inference | Serve approved artifacts only. Never train, promote, or overwrite a release during a route request. |

All prompt files live in `Prompts/`. Optional LLM features are narrowly scoped to supervisor
summaries, proposed scenario settings, and knowledge-base-grounded system help. Scenario JSON is schema
validated and displayed for user review. Allocation and independent validation remain deterministic
backend work. Keep private input data and secrets out of prompts and provider context.

## 5. Priority 4 - Reports, local launcher, and operations

Each completed optimization writes its own result directory, named with the computer's local
timestamp and numeric UTC offset in `YYYYMMDDTHHMMSS±HHMM` form. Report metadata also stores the
creation time in UTC.
`Outputs/Runs/` holds the solution, report, log, a `scenario.json` with effective settings and
exact input rows, plus a nested `plots/` directory with the nine HTML/SVG chart pairs and bundle.
Run folders are generated locally and ignored by Git. Hosted disk may be ephemeral.

The GitHub Actions workflow `keep-space-awake.yml` pings the public Hugging Face Space every ten
minutes to reduce free-tier inactivity sleeps. This is best-effort because scheduled GitHub Actions
may be delayed, dropped, or disabled after prolonged repository inactivity. The source is uploaded
to `irajkoohi/Agentic_Routing` and configured as Gradio, but the Hub currently reports the runtime
paused with a CPU Basic quota error; pings cannot override the account quota. The `DEPLOY_HF` GitHub
variable remains false until `HF_TOKEN` is configured as an Actions secret.

- Choose a durable report store, access policy, retention period, deletion process, and user-scoped
  download authorization before using private inputs.
- Keep a deployment allowlist so uploads cannot include `.env`, `.venv`, local reports, or
  unapproved data.
- Pin and test installation on supported operating systems. Add health checks, sanitized logs,
  error metrics, and an alert owner.
- Treat the Mac launcher as local developer convenience, not cloud process management.
- Review current Gradio deprecation warnings before upgrading the pinned Gradio version.

Deploy an immutable source revision and approved model release. Test in staging, record artifact
IDs, and keep a known-good application and model bundle ready for rollback. Do not overwrite a live
model release in place.

## 6. Suggested release gates

| Gate | Pass condition | Owner |
|---|---|---|
| Local engineering | Pinned install, automated tests, solver edge cases, and HTML/SVG generation pass. | Engineering |
| Security and privacy | Threat model, access controls, secrets, logging, and retention approved. | Security / privacy |
| Data and models | Data rights and quality documented; evaluation and rollback approved. | Data / model owner |
| Operations | Timetable feasibility, solver bounds, monitoring, and incident procedures proven in staging. | Operations |
| Human review | Operator training, decision visibility, and explicit action confirmation pass. | Operations / product |
| Production readiness | Required domain, legal, safety, and reliability reviews signed off. | Accountable owner |

Until these gates pass, deploy only with synthetic data and label the interface as a demonstration.
See `ARCHITECTURE.md`, `MATHEMATICAL_MODEL.md`, `DATA_SCHEMA.md`, `AGENT_DESIGN.md`,
`DEPLOYMENT.md`, and `VERIFICATION.md` for repository details.
