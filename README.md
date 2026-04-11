# PriorFlow

> AI-powered prior authorization agent that submits PA requests end-to-end — from EMR intake to payer portal confirmation — in under 2 minutes.

## Overview

PriorFlow orchestrates three browser-use agents across a FastAPI backend and a real-time Convex state bus, with a Vite/React dashboard that updates live as agents progress through each PA workflow step.

```
Patient Chart (JSON)
       │
       ▼
┌─────────────────────┐    ┌──────────────────┐    ┌─────────────────────┐
│  Agent 1            │───▶│  Agent 2          │───▶│  Agent 3            │
│  Eligibility Check  │    │  PA Form Filler   │    │  Status Monitor     │
│  (Stedi)            │    │  (CoverMyMeds)    │    │  (CoverMyMeds +     │
└─────────────────────┘    └──────────────────┘    │   Agentmail alerts) │
                                                    └─────────────────────┘
                     ▲              │
                     └──── Convex ──┘  ◀── React Dashboard (real-time)
```

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | ≥ 3.11 | Managed via `uv` |
| [uv](https://docs.astral.sh/uv/) | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Node.js | ≥ 20 | For the frontend |
| npm | ≥ 10 | Bundled with Node |
| [Convex CLI](https://docs.convex.dev/cli) | latest | `npm install -g convex` |

## Quick Start

### 1. Clone and install dependencies

```bash
git clone <repo-url>
cd yconichackathon

# Python dependencies
uv sync

# Frontend dependencies
cd frontend && npm install && cd ..
```

### 2. Configure environment variables

```bash
cp .env.example .env   # create your local env file
```

Open `.env` and fill in every value. See [docs/environment-variables.md](docs/environment-variables.md) for a full description of each variable, where to obtain the credentials, and which are optional.

**Minimum required variables to run the demo:**

```
CONVEX_URL=
CONVEX_DEPLOY_KEY=
BROWSER_USE_API_KEY=
CMM_USERNAME=
CMM_PASSWORD=
PRESCRIBER_EMAIL=
STEDI_API_KEY=
STEDI_EMAIL=
STEDI_PASSWORD=
MINIMAX_API_KEY=
MINIMAX_GROUP_ID=
```

### 3. Deploy the Convex backend

```bash
npx convex dev
```

This starts the Convex development server, pushes the schema and all functions from `convex/`, and prints your deployment URL. Copy the URL into `CONVEX_URL` and `VITE_CONVEX_URL` in your `.env`.

For a one-shot push without the watcher:

```bash
npx convex deploy --cmd "echo done"
```

Full deployment instructions are in [docs/convex-deployment.md](docs/convex-deployment.md).

### 4. Seed the database

```bash
uv run python scripts/seed_data.py
```

This loads patient fixtures from `data/fixtures/` into Convex. Requires `CONVEX_URL` and `CONVEX_DEPLOY_KEY` to be set.

### 5. Start the development servers

```bash
./scripts/dev_start.sh
```

This launches:

| Service | URL |
|---------|-----|
| FastAPI backend | <http://localhost:8000> |
| API docs (Swagger) | <http://localhost:8000/docs> |
| React frontend | <http://localhost:5173> |

Or start each service manually:

```bash
# Backend
uv run uvicorn server.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend && npm run dev
```

Or run the Dockerized local stack:

```bash
docker compose up --build
```

This starts the backend and frontend with environment variables loaded from the root `.env`. To also run the Convex watcher in Docker, enable the optional profile:

```bash
docker compose --profile convex up --build
```

## Running the Agents

Each agent can be invoked individually via the CLI scripts or triggered through the API. See [docs/agents.md](docs/agents.md) for detailed usage, flags, and expected output.

### End-to-end flow (all three agents in sequence)

```bash
uv run python scripts/run_full_flow.py MRN-00421
```

### Individual agents

```bash
# Agent 1 — Eligibility check
uv run python scripts/run_eligibility.py MRN-00421

# Agent 2 — PA form fill on CoverMyMeds
uv run python scripts/run_pa.py MRN-00421

# Demo runner (fixed MRNs, records a GIF)
uv run python scripts/run_pa_demo.py
```

### Via the API

```bash
# Trigger an eligibility check
curl -X POST http://localhost:8000/api/eligibility/check \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421", "portal": "stedi"}'

# Trigger a PA submission
curl -X POST http://localhost:8000/api/pa/submit \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421", "portal": "covermymeds"}'

# Trigger a status check (Agent 3)
curl -X POST http://localhost:8000/api/pa/status/check \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421", "portal": "covermymeds"}'

# Poll all agent runs (or filter by MRN / type)
curl http://localhost:8000/api/agents/runs
curl "http://localhost:8000/api/agents/runs?mrn=MRN-00421&type=pa_form_filler"

# Poll a specific run by ID
curl http://localhost:8000/api/agents/runs/<run_id>
```

## Project Structure

```
yconichackathon/
├── agents/               # Browser-use agent implementations
│   ├── base.py           # Shared utilities (config, logging, helpers)
│   ├── eligibility_checker.py  # Agent 1: Stedi eligibility
│   ├── pa_form_filler.py       # Agent 2: CoverMyMeds PA submission
│   └── status_monitor.py       # Agent 3: Status polling + Agentmail alerts
├── convex/               # Convex schema and API functions (TypeScript)
│   ├── schema.ts         # Database schema (mirrors shared/models.py)
│   ├── patients.ts
│   ├── paRequests.ts
│   ├── eligibilityChecks.ts
│   ├── agentRuns.ts
│   └── alerts.ts
├── data/
│   ├── charts/           # Per-patient EMR JSON (keyed by MRN)
│   └── fixtures/         # Seed data for local development
├── docs/                 # Project documentation
│   ├── masterplan.md     # Full product & technical masterplan
│   ├── agents.md         # Agent reference and run instructions
│   ├── convex-deployment.md    # Convex setup guide
│   └── environment-variables.md  # All env vars explained
├── frontend/             # Vite + React dashboard (priorflow-frontend)
│   └── src/
│       ├── app/          # Pages and components
│       └── lib/          # API client, Convex hooks, types
├── scripts/              # CLI entry points
│   ├── dev_start.sh      # Start backend + frontend together
│   ├── run_full_flow.py  # End-to-end agent pipeline
│   ├── run_eligibility.py
│   ├── run_pa.py
│   ├── run_pa_demo.py    # Demo runner with GIF recording
│   ├── seed_data.py      # Seed Convex from fixtures
│   └── manual_login.py   # Browser Use profile / 2FA helper
├── server/               # FastAPI application
│   ├── main.py           # App entry point, route registration
│   ├── config.py         # Settings loaded from environment
│   ├── routes/           # API route handlers
│   ├── services/         # Convex HTTP client, orchestrator
│   └── observability.py  # Laminar tracing setup
├── shared/               # Python models and constants shared across layers
│   ├── models.py
│   └── constants.py
├── tests/                # Pytest test suite
└── tools/                # Integration helpers
    ├── db_client.py      # Convex read/write wrappers
    ├── eligibility_parser.py
    ├── alert_sender.py   # Agentmail notification builder
    └── ...
```

## Tests

```bash
uv run pytest tests/
npm test
```

## Architecture

See [docs/masterplan.md](docs/masterplan.md) for the full product vision, inter-agent communication protocol, confidence calibration, HPSE policy graph, and audit log design.

## Environment Variable Reference

→ [docs/environment-variables.md](docs/environment-variables.md)

## Convex Deployment

→ [docs/convex-deployment.md](docs/convex-deployment.md)

## Agent Reference

→ [docs/agents.md](docs/agents.md)
