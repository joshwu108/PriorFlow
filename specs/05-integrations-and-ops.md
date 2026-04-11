# Integrations And Ops

## External Integrations

### Browser Use SDK

Used by all live agents.

Requirements:

- `BROWSER_USE_API_KEY`
- optional `BROWSER_USE_PROFILE_ID`
- optional `BROWSER_USE_LLM`, default `browser-use-2.0`

Usage pattern:

- create cloud session
- create task with portal-specific prompt
- stream steps
- fetch final task result
- stop session

### CoverMyMeds

Used by:

- PA form filler
- status monitor

Credentials:

- `CMM_USERNAME`
- `CMM_PASSWORD`

Operational note:

- current prompts assume email-based 2FA may occur
- profile reuse is important for reliability

### Stedi

Used by:

- eligibility checker

Credentials actually used by code:

- `STEDI_EMAIL`
- `STEDI_PASSWORD`

Important mismatch:

- `.env.example` and `server/config.py` mention `STEDI_API_KEY`
- live eligibility execution actually expects login credentials instead

Reimplementation guidance:

- normalize this to one documented auth model before shipping

### Convex

Purpose:

- shared persistence for patients, eligibility checks, PA requests, and agent runs

Access pattern:

- Python backend uses raw HTTP API through `server/services/convex_client.py`
- frontend can use Convex directly

Required env:

- `CONVEX_URL`
- `CONVEX_DEPLOY_KEY`

Fallback rule:

- if either is missing, operate in local file mode

### MiniMax

Purpose:

- structured extraction from uploaded intake PDFs

Required env:

- `MINIMAX_API_KEY`

Optional env:

- `MINIMAX_API_BASE_URL`
- `MINIMAX_MODEL`
- `MINIMAX_FILE_PURPOSE`
- `MINIMAX_GROUP_ID`

Current extraction pipeline:

1. parse text locally with `pypdf`
2. send raw text to MiniMax chat extraction
3. normalize JSON
4. backfill obvious labels with regex

### Agentmail

Purpose:

- send PA alerts
- receive inbound emails that trigger status checks

Required env:

- `AGENTMAIL_API_KEY`

Current behavior:

- console logging always occurs
- actual email sending is best-effort and non-blocking
- inbound webhook routing is based on inbox username `pa-<mrn>`

### Supermemory

Purpose:

- enrich justification generation with prior patterns
- store PA outcomes for reuse

Required env:

- `SUPERMEMORY_API_KEY`

Behavior:

- absence of API key cleanly disables memory features

### Laminar

Purpose:

- observability and tracing

Preferred env:

- `LMNR_PROJECT_API_KEY`

Optional env:

- `LMNR_BASE_URL`
- fallback `LAMINAR_API_KEY`

Behavior:

- tracing is initialized once per process
- agent and orchestrator spans are tagged with component metadata

### Flexpa

Purpose:

- optional FHIR enrichment for coverage and claims history

Required env:

- `FLEXPA_SECRET_KEY`

Current state:

- client exists, but it is not wired into the active orchestration path

## Environment Variables

Core runtime variables:

- `BACKEND_PORT`
- `FRONTEND_PORT`
- `FRONTEND_URL`
- `ENABLE_AGENT_EXECUTION`

Reimplementation should support:

- `.env`
- `.env.local` overrides for per-developer credentials

## Runtime Characteristics

### Process model

- one FastAPI process
- async jobs run in-process
- no separate queue or broker

### Persistence model

- hybrid local + Convex
- local files are not just fixtures; they are part of the active fallback design

### Scheduler

There is a scheduler implementation that:

- scans for `submitted` and `pending` PAs
- avoids dispatching duplicate concurrent status checks
- sleeps for `STATUS_CHECK_INTERVAL`

Current limitation:

- scheduler is not started automatically by the app

## Security And Compliance Considerations

These are not fully solved in the hackathon code, but a reimplementation should account for them:

- credentials are loaded from env and passed into browser tasks as secrets
- uploaded PDFs and extracted chart data may contain sensitive health information
- local artifact storage should be treated as sensitive
- webhook verification is not implemented in the current app
- there is no auth layer on the API

## Recommended Operational Alerts

At minimum, a reimplementation should surface:

- agent launch failure
- repeated retry exhaustion
- MiniMax extraction failure
- Convex unavailable while expected in live mode
- inbound webhook dispatch failure

## Known Gaps To Resolve During Rebuild

- unify Stedi auth configuration
- decide whether status updates deserve a first-class persisted table
- decide whether scheduler should run in API process or separate worker
- decide whether local artifact fallback remains a product feature or only a dev feature
