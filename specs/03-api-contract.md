# API Contract

## Conventions

- Base path: `/api`
- Some endpoints return raw JSON arrays or objects.
- Trigger and helper endpoints usually return `APIResponse`:
  - `success: bool`
  - `message: str`
  - `data: dict | null`
- This API is intentionally simple and polling-friendly.

## Health And Webhooks

### `GET /api/health`

Returns process health plus integration flags.

Example response:

```json
{
  "status": "ok",
  "service": "priorflow",
  "convexEnabled": false,
  "convexUrlConfigured": false,
  "convexDeployKeyConfigured": false
}
```

### `POST /api/webhooks/agentmail`

Purpose:

- receives inbound Agentmail events
- if inbox username matches `pa-<mrn>`, triggers a status check

Body:

- arbitrary webhook payload from Agentmail

Response:

- `{ "status": "ok" }`

## Patients

### `GET /api/patients`

Returns:

- `list[PatientChart]` when in local mode
- `list[Convex patient docs]` when Convex is enabled

Fallback behavior:

- if Convex is enabled and query fails, return `[]`
- if Convex is disabled, read `data/charts/MRN-*.json`

### `GET /api/patients/{mrn}`

Returns:

- a single patient chart

Errors:

- `404` if patient not found
- `502` if Convex lookup fails while Convex is enabled

### `POST /api/patients`

Body:

- `PatientChart`

Behavior:

- always writes `data/charts/<MRN>.json`
- if Convex is enabled, tries `patients:upsertByMrn`, then `patients:create`

Response:

```json
{
  "success": true,
  "message": "Patient MRN-00421 saved",
  "data": { "mrn": "MRN-00421" }
}
```

## PDF Intake

### `POST /api/intake/pdf`

Content type:

- multipart form-data with `file`

Requirements:

- `file.content_type` must be `application/pdf`

Behavior:

1. save upload to temporary file
2. extract structured fields
3. match or create MRN
4. build or merge patient chart
5. persist chart locally and optionally to Convex
6. move PDF to `data/uploads/<MRN>/latest.pdf`
7. save extraction payload
8. background-dispatch full flow

Response:

- `APIResponse`
- `data` includes:
  - `mrn`
  - `patient_created`
  - `patient_updated`
  - `chart_pdf_path`
  - `extraction_path`
  - `extracted_fields`
  - `missing_fields`
  - `flow_started`

Errors:

- `400` for non-PDF uploads
- `422` for parse failures
- `502` for MiniMax failures

## Eligibility

### `GET /api/eligibility`

Returns:

- `list[EligibilityResult-like dict]`

Behavior:

- Convex-first via `eligibilityChecks:list`
- local fallback from `output/eligibility_*.json`
- if none exist in local mode, may fall back to `data/fixtures/eligibility_sample.json`

### `POST /api/eligibility/check`

Body:

```json
{
  "mrn": "MRN-00421",
  "portal": "stedi"
}
```

Behavior:

- validates that live eligibility env vars exist
- dispatches orchestrator task
- returns `run_id`

Current env gate:

- `BROWSER_USE_API_KEY`
- `STEDI_EMAIL`
- `STEDI_PASSWORD`

Response:

- `APIResponse`

Errors:

- `400` if required env vars are missing

### `GET /api/eligibility/{mrn}`

Behavior:

- Convex-first via `eligibilityChecks:getByMrn`
- local fallback from `output/eligibility_<MRN>.json`
- local fixture fallback only when Convex is disabled

Returns:

- list of one or more eligibility records

## PA Requests

### `POST /api/pa/submit`

Body:

```json
{
  "mrn": "MRN-00421",
  "portal": "covermymeds"
}
```

Behavior:

- dispatches the PA agent
- returns `run_id`

### `GET /api/pa`

Query params:

- optional `mrn`
- optional `status`

Behavior:

- Convex-first via `paRequests:list`
- overlays in-memory orchestrator results not yet visible in Convex
- local fallback from in-memory results plus `output/pa_submission_*.json`
- in local mode, falls back to `data/fixtures/pa_submission_sample.json` if needed

### `GET /api/pa/{request_id}`

Behavior:

- scans Convex `paRequests:list` for matching `_id` or `id`
- local mode only: checks fixture sample

Errors:

- `404` when not found

### `POST /api/pa/status/check`

Body:

```json
{
  "mrn": "MRN-00421",
  "portal": "covermymeds"
}
```

Behavior:

- dispatches status-monitor agent
- returns `run_id`

### `GET /api/pa/emails/{mrn}`

Behavior:

- returns Agentmail thread history if available

Response:

- `APIResponse` with `emails` and `count`

## Agent Runs

### `GET /api/agents/runs`

Query params:

- optional `mrn`
- optional `type`

Behavior:

- returns in-memory orchestrator runs
- merges Convex run history when available
- local fixture fallback when no run data exists

### `GET /api/agents/runs/{run_id}`

Behavior:

- checks in-memory run state first
- falls back to Convex `agentRuns:getByRunId`

Errors:

- `404` when not found

### `GET /api/agents/gif/{filename}`

Behavior:

- serves `.gif` files from `output/`
- blocks path traversal by basename normalization

Errors:

- `400` for non-GIF filenames
- `404` if missing

## Memory

### `GET /api/memory/insights/{mrn}`

Query params:

- optional `payer`
- optional `medication`
- optional `diagnosis`

Response:

- `APIResponse` with:
  - `payer_insights`
  - `patient_history`
  - `successful_patterns`
  - `memory_enabled`

## Response Compatibility Notes

- Reimplementation should preserve current route paths and basic response shapes.
- If the API is cleaned up later, introduce versioning rather than silently changing these contracts.
