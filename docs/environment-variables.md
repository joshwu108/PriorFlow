# Environment Variables

All variables are loaded from the root `.env` file (and optionally `.env.local` for per-developer overrides, which takes precedence). Copy `.env.example` to `.env` and fill in the values before starting any service.

```bash
cp .env.example .env
```

The frontend reads Vite-prefixed variables from the same root `.env` via the `envDir` setting in `vite.config.ts`.

---

## Convex

| Variable | Required | Description |
|----------|----------|-------------|
| `CONVEX_URL` | **Yes** | HTTPS URL of your Convex deployment. Printed by `npx convex dev` (e.g. `https://<slug>.convex.cloud`). Used by the FastAPI backend's HTTP client. |
| `CONVEX_DEPLOY_KEY` | **Yes** | Deploy key for server-side mutations. Found in the Convex dashboard under **Settings → Deploy keys**. Format: `dev:<slug>\|<token>`. |
| `VITE_CONVEX_URL` | **Yes** | Same URL as `CONVEX_URL`. Must use the `VITE_` prefix so Vite exposes it to the browser bundle (`import.meta.env.VITE_CONVEX_URL`). |

> **Note:** The `.env` file currently contains `VITED_CONVEX_URL` (a typo). Rename it to `VITE_CONVEX_URL` for the frontend Convex client to connect correctly.

---

## Browser Use (Agent Automation)

| Variable | Required | Description |
|----------|----------|-------------|
| `BROWSER_USE_API_KEY` | **Yes** | API key for the [Browser Use Cloud SDK](https://browseruse.com). Obtain from your Browser Use dashboard. Format: `bu_…`. |
| `BROWSER_USE_PROFILE_ID` | No | UUID of a persisted Browser Use browser profile. Enables session/cookie reuse across agent runs so agents skip re-authentication. Create one via `uv run python scripts/manual_login.py`. |
| `BROWSER_HEADLESS` | No | Set to `true` to run the browser in headless mode (default: `false`). Headless is recommended for CI/production; visible mode is useful for debugging. |

---

## Portal Credentials

### CoverMyMeds

| Variable | Required | Description |
|----------|----------|-------------|
| `CMM_USERNAME` | **Yes** | Username for the [CoverMyMeds](https://covermymeds.com) test portal. Used by Agent 2 (PA Form Filler) and Agent 3 (Status Monitor). |
| `CMM_PASSWORD` | **Yes** | Password for the CoverMyMeds test portal. Never logged or written to output files. |
| `PRESCRIBER_EMAIL` | **Yes** for PA submission flows | Email address used for the demo's `Send To Prescriber` handoff in CoverMyMeds. Must be configured locally; no default is committed in source. |

### Stedi

| Variable | Required | Description |
|----------|----------|-------------|
| `STEDI_API_KEY` | **Yes** | API key for [Stedi](https://stedi.com) EDI/eligibility. Test keys are prefixed `test_`. Obtain from the Stedi dashboard. |
| `STEDI_EMAIL` | **Yes** | Email for the Stedi web portal (used by Agent 1 for browser-based eligibility flows). |
| `STEDI_PASSWORD` | **Yes** | Password for the Stedi web portal. |

### Flexpa (optional)

| Variable | Required | Description |
|----------|----------|-------------|
| `FLEXPA_SECRET_KEY` | No | Secret key for [Flexpa](https://flexpa.com) FHIR data access. Supplementary patient data source; leave blank to skip. |

---

## MiniMax (Chart Ingestion LLM)

Used by the `/api/intake` endpoint to parse uploaded patient chart documents.

| Variable | Required | Description |
|----------|----------|-------------|
| `MINIMAX_API_KEY` | **Yes** | API key for [MiniMax](https://www.minimax.io). Format: `sk-api-…`. |
| `MINIMAX_GROUP_ID` | **Yes** | Numeric group/org ID from the MiniMax dashboard. |
| `MINIMAX_API_BASE_URL` | No | Base URL for the MiniMax API. Default: `https://api.minimax.io`. |
| `MINIMAX_MODEL` | No | Model identifier. Default: `MiniMax-M2`. |
| `MINIMAX_FILE_PURPOSE` | No | File upload purpose tag. Default: `pa_chart_ingestion`. |

---

## Notifications (Agentmail)

| Variable | Required | Description |
|----------|----------|-------------|
| `AGENTMAIL_API_KEY` | **Yes** | API key for [Agentmail](https://agentmail.to). Agent 3 uses this to send approval/denial/delay alert emails. Format: `am_us_…`. |

---

## Memory (Supermemory)

| Variable | Required | Description |
|----------|----------|-------------|
| `SUPERMEMORY_API_KEY` | No | API key for [Supermemory](https://supermemory.ai). Caches extracted payer policy rules so the form filler can look up coverage criteria without re-scraping. |

---

## Observability (Laminar)

| Variable | Required | Description |
|----------|----------|-------------|
| `LMNR_PROJECT_API_KEY` | No | Project API key for [Laminar](https://lmnr.ai) tracing. Enables outer-span traces with PHI-redacted `input_preview` / `output_preview` fields only. |
| `LMNR_BASE_URL` | No | Override for the Laminar ingestion endpoint (leave blank to use the default). |
| `LAMINAR_API_KEY` | No | Backward-compatible alias for `LMNR_PROJECT_API_KEY`. Either variable is accepted. |

Browser Use / Playwright auto-instrumentation is intentionally disabled. Laminar receives only app-level spans plus PHI-redacted preview attributes.

---

## LLM (Anthropic)

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | No | API key for Anthropic Claude. Used by Browser Use for multimodal form reasoning. Browser Use Cloud typically handles model auth internally; set this if running agents with a self-hosted Browser Use setup. |

---

## Server

| Variable | Required | Description |
|----------|----------|-------------|
| `BACKEND_PORT` | No | Port for the FastAPI server. Default: `8000`. |
| `FRONTEND_PORT` | No | Port for the Vite dev server. Default: `5173`. |
| `FRONTEND_URL` | No | Full origin of the frontend (e.g. `http://localhost:5173`). Used to configure CORS in non-development environments. |
| `PRIORFLOW_API_KEY` | No | Shared API key for FastAPI routes. When set, all non-health API routes require an `X-API-Key` header with the same value. Leave blank for local development. |
| `ENABLE_AGENT_EXECUTION` | No | Set to `true` to allow the API to trigger live agent runs. Set to `false` (or omit) to keep the backend in read-only/demo mode. Default: `false`. |

---

## Example `.env`

```dotenv
# Convex
CONVEX_URL=https://<your-slug>.convex.cloud
CONVEX_DEPLOY_KEY=dev:<your-slug>|<token>
VITE_CONVEX_URL=https://<your-slug>.convex.cloud

# Browser Use
BROWSER_USE_API_KEY=bu_...
BROWSER_USE_PROFILE_ID=        # optional – UUID from manual_login.py
BROWSER_HEADLESS=false

# CoverMyMeds (test portal)
CMM_USERNAME=your_cmm_username
CMM_PASSWORD=your_cmm_password
PRESCRIBER_EMAIL=prior-auth-demo@example.com

# Stedi
STEDI_API_KEY=test_...
STEDI_EMAIL=you@example.com
STEDI_PASSWORD=your_stedi_password

# MiniMax
MINIMAX_API_KEY=sk-api-...
MINIMAX_GROUP_ID=
MINIMAX_API_BASE_URL=https://api.minimax.io
MINIMAX_MODEL=MiniMax-M2
MINIMAX_FILE_PURPOSE=pa_chart_ingestion

# Notifications
AGENTMAIL_API_KEY=am_us_...

# Memory
SUPERMEMORY_API_KEY=

# LLM (optional if using Browser Use Cloud)
ANTHROPIC_API_KEY=

# Observability (optional)
LMNR_PROJECT_API_KEY=
LMNR_BASE_URL=
LAMINAR_API_KEY=

# Flexpa (optional)
FLEXPA_SECRET_KEY=

# Server
BACKEND_PORT=8000
FRONTEND_PORT=5173
FRONTEND_URL=http://localhost:5173
PRIORFLOW_API_KEY=
ENABLE_AGENT_EXECUTION=true
```
