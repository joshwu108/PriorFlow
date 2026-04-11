# Orchestration And Agents

## Orchestrator Responsibilities

The orchestrator is the control plane for all long-running work.

Responsibilities:

- generate external run IDs
- create and persist `AgentRun` metadata
- launch async tasks with `asyncio.create_task`
- maintain in-memory run state for polling
- retry failed executions
- enforce timeouts
- persist agent output artifacts into the system of record

## Run ID Formats

- eligibility: `elig-<MRN>-<unix_ts>`
- PA submission: `pa-<MRN>-<unix_ts>`
- status check: `status-<MRN>-<unix_ts>`

## Run Lifecycle

### Start

When a run is dispatched:

1. create an `AgentRun`
2. persist it to Convex when enabled
3. add an in-memory state entry with:
   - `status: started`
   - `execution_mode: live|fixture`
   - timestamps
   - empty log list
4. spawn the async task

### Retry model

- max retries: `MAX_AGENT_RETRIES`
- timeout per attempt: `AGENT_RUN_TIMEOUT`
- backoff: `RETRY_BACKOFF_BASE * attempt`
- failing attempts set run state to `retrying`
- final failure sets run state to `failed`

### Completion

On success:

- mark run `completed`
- set `success=true`
- optionally persist `gif_path`

On failure:

- mark run `failed`
- set `success=false`
- record `error_message`

### Timeout recovery

If the task callback times out but a fresh output artifact exists, the orchestrator currently treats the run as successful.

This is an important compatibility behavior and should be preserved unless the agent runtime model is redesigned.

## Full-Flow Semantics

Current implementation:

1. dispatch eligibility
2. dispatch PA submission immediately in parallel
3. wait for both
4. if eligibility succeeded and the output artifact says `pa_required=true`, dispatch status monitor

Observed quirk:

- the returned payload currently hardcodes `"pa_required": true`

Recommended canonical behavior for reimplementation:

- return the actual evaluated boolean, not the hardcoded value

## Execution Modes

### Eligibility

- always live in the current code path
- requires Browser Use credentials and Stedi login credentials

### PA submission

- live only when `ENABLE_AGENT_EXECUTION=true`
- otherwise copies a fixture output into `output/`

### Status monitor

- live only when `ENABLE_AGENT_EXECUTION=true`
- otherwise copies a fixture output into `output/`

## Agent 1: Eligibility Checker

### Goal

Use the Stedi portal to determine:

- whether coverage is active
- payer benefit summary
- whether prior auth is required

### Inputs

- MRN
- patient chart from `data/charts/<MRN>.json`
- Stedi credentials from env

### Runtime behavior

1. open a Browser Use cloud session against Stedi
2. reuse profile session if possible
3. log in only when needed
4. switch Stedi into test mode
5. create a new eligibility check
6. select payer from chart
7. use Stedi sample/test values for other subscriber/provider fields when required
8. submit and wait for a plain-text summary
9. parse summary into `EligibilityResult`
10. persist result

### Output contract

- writes `EligibilityResult`
- persists via `save_eligibility_result`
- expected artifact: `output/eligibility_<MRN>.json` in current orchestrator success checks

### Failure conditions

- missing Browser Use API key
- missing Stedi credentials
- task finishes without output
- output contains portal-failure markers such as:
  - `unable to complete`
  - `navigation failed`
  - `invalid url`
  - `security checkpoint`

## Agent 2: PA Form Filler

### Goal

Use CoverMyMeds to create a PA request and persist a `PARequest`.

### Inputs

- MRN
- patient chart
- optional MiniMax extraction payload at `output/minimax/<MRN>_extraction.json`
- CoverMyMeds credentials

### Runtime behavior

1. load chart and optional extracted values
2. create Browser Use session against CoverMyMeds
3. log in or reuse profile
4. handle email-based 2FA if prompted
5. start a new request
6. fill medication, diagnosis, patient, insurance, and provider sections
7. use placeholders for known missing address fields
8. generate a clinical justification narrative after browser completion
9. persist a `PARequest`
10. store outcome in Supermemory
11. send submission alert

### Important current-system behavior

- The prompt currently instructs the agent to click `Send To Prescriber` and email a prescriber address, not `Send To Plan`.
- The stored backend outcome is still treated as `submitted`.

Reimplementation decision:

- either preserve this exact demo flow for compatibility
- or explicitly switch to payer submission and update both docs and tests

### Output contract

- `PARequest.status = submitted`
- `fields_filled` is a descriptive list
- `gaps_detected` records placeholder-driven gaps
- persisted to `output/pa_submission_<MRN>.json` or Convex

## Agent 3: Status Monitor

### Goal

Read an existing CoverMyMeds case and translate the current state into a structured PA status.

### Inputs

- MRN
- patient name
- CoverMyMeds credentials

### Runtime behavior

1. open CoverMyMeds dashboard
2. locate the case for patient name and MRN
3. read a plain-text summary of:
   - status
   - date information
   - payer notes or denial reason
4. map summary text to `PAStatusEnum`
5. persist a `PAStatusUpdate`
6. emit alerts for approval, denial, or multi-day delay

### Status extraction rules

- if summary contains `approved` -> `approved`
- if summary contains `denied` -> `denied`
- if summary contains `more info needed` or `additional info` -> `more_info_needed`
- if summary contains `submitted` -> `submitted`
- otherwise -> `pending`

Delay detection:

- if summary contains `N day` and `N > 3`, emit a delayed alert

## Persistence Side Effects

### Eligibility run

- save structured eligibility result

### PA submission run

- ensure a PA request entry exists with status `pending`
- then overwrite or upsert the final `submitted` request
- frontend-only in-progress states such as `generating_request` remain adapter/UI concerns
- cache the raw output in orchestrator memory for immediate API visibility

### Status run

- save local `status_<MRN>.json`
- update the underlying PA request status through `ensure_pa_request_entry`

## Run Polling Semantics

- `/api/agents/runs` shows the union of in-memory and Convex state
- `/api/agents/runs/{run_id}` prefers in-memory state
- if an in-memory task is done and state is still `started` or `retrying`, the polling API upgrades the visible status to `completed` or `failed`
