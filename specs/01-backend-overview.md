# Backend Overview

## Purpose

PriorFlow automates prior authorization work for a clinic using browser-driving AI agents. The backend owns:

- ingesting patient/chart data
- storing canonical patient and PA state
- dispatching long-running agent jobs
- persisting outputs from those jobs
- surfacing status to a dashboard/API client
- triggering alerts and follow-up checks

## Core Business Flows

### 1. Direct MRN-driven flow

1. A patient chart exists under `data/charts/<MRN>.json` or in Convex.
2. The caller triggers eligibility, PA submission, or status check by MRN.
3. The FastAPI server creates an `AgentRun`, launches an async task, and immediately returns a `run_id`.
4. The agent writes an output artifact or persists directly through helper tools.
5. The backend updates stored state and the UI polls for results.

### 2. PDF intake flow

1. A clinic uploads a PDF intake document.
2. The backend extracts structured fields from the PDF via MiniMax plus local PDF text extraction.
3. The backend either creates a new patient chart or merges into an existing chart.
4. The backend stores the original PDF, the extracted JSON, and the normalized patient chart.
5. The backend launches the full downstream automation flow in the background.

### 3. Monitoring flow

1. A PA request is already in `submitted` or `pending`.
2. A status-monitor agent is triggered manually, by scheduler, or by Agentmail webhook.
3. The agent reads the payer portal and returns a plain-text status summary.
4. The backend converts that into a structured status update, advances the PA status, and optionally sends alerts.

## System Boundary

### In scope

- FastAPI API server
- async in-process job orchestration
- local file persistence for demo/dev mode
- Convex persistence for shared/live mode
- browser-based portal automation
- PDF extraction and chart normalization
- alerting, lightweight memory enrichment, and observability hooks

### Out of scope

- a production-grade job queue or worker fleet
- advanced auth and tenancy
- a full frontend spec
- guaranteed exactly-once processing
- database migrations beyond the append-only hackathon model

## Architecture

```text
Client / Dashboard
  -> FastAPI API
     -> Orchestrator
        -> Browser agents
        -> Persistence helpers
        -> Notification / memory / observability integrations

Persistence is hybrid:
  - Convex when configured
  - Local files when Convex is unavailable or intentionally disabled
```

## Major Components

### FastAPI server

- Entry point: `server/main.py`
- Route groups:
  - `patients`
  - `intake`
  - `eligibility`
  - `pa`
  - `agents`
  - `memory`
- Also exposes:
  - `/api/health`
  - `/api/webhooks/agentmail`

### Orchestrator

- Entry point: `server/services/orchestrator.py`
- Creates `AgentRun` records
- Launches `asyncio.create_task(...)` jobs
- Tracks in-memory state for polling
- Retries failed runs with backoff
- Persists outputs into Convex or local artifacts

### Agents

- `agents/eligibility_checker.py`
- `agents/pa_form_filler.py`
- `agents/status_monitor.py`

### Helper tools

- chart loading and validation
- DB persistence wrappers
- eligibility parsing
- justification generation
- PDF extraction
- notifications
- memory lookup/storage

## Operating Modes

### Live mode

Used when external credentials exist and real portals should be touched.

- eligibility is always treated as live
- PA submission and status monitoring are live only when `ENABLE_AGENT_EXECUTION=true`
- Convex is live when both `CONVEX_URL` and `CONVEX_DEPLOY_KEY` are set

### Fixture / local mode

Used for demo stability and tests.

- patient charts come from `data/charts`
- agent outputs can be copied from `data/fixtures`
- routes fall back to local JSON artifacts under `output/`

## Important Current-System Realities

- The repo describes a sequential three-agent pipeline, but the current `dispatch_full_flow` launches eligibility and PA submission in parallel, then optionally launches status monitoring.
- There is a dedicated Convex `alerts` table in schema, but the current Python alert path does not persist into it.
- There is no dedicated status-update persistence layer in Convex; status updates currently advance the PA request and write a local `output/status_<MRN>.json`.
- A scheduler exists in `server/scheduler.py`, but it is not wired into FastAPI startup in the current code.
