# Agent Reference

PriorFlow orchestrates three browser-use agents that together execute the full prior authorization workflow. Each agent reads its predecessor's output from a shared Convex document, processes its step, writes results back, and advances the `status` field — triggering live dashboard updates and waking the next agent.

---

## Inter-agent state flow

```
Convex: paRequests document
┌────────────────────────────────────────────────────────────┐
│  status: "eligibility_check"                               │
│    → Agent 1 runs, writes eligibility_result               │
│  status: "form_fill"                                       │
│    → Agent 2 runs, writes form_fill_result                 │
│  status: "monitoring"                                      │
│    → Agent 3 runs, writes monitor_result + sends alerts    │
│  status: "completed" | "failed"                            │
└────────────────────────────────────────────────────────────┘
```

The FastAPI orchestrator in `server/services/` manages the handoffs. When `ENABLE_AGENT_EXECUTION=true` in `.env`, the backend can also trigger runs from API calls or webhook events.

---

## Shared utilities (`agents/base.py`)

All agents import from `agents/base.py`, which provides:

| Function | Description |
|----------|-------------|
| `load_chart(mrn)` | Loads patient chart JSON from `data/charts/<mrn>.json` |
| `save_output(filename, data)` | Writes agent output JSON to `output/` directory |
| `get_browser_config()` | Returns `{"headless": bool}` from `BROWSER_HEADLESS` env var |
| `get_sensitive_data()` | Returns portal credentials dict (CMM + Stedi) for Browser Use masked injection |

**Key paths:**

- Patient charts: `data/charts/<MRN>.json`
- Agent output: `output/` (created automatically, git-ignored)
- Project root: resolved relative to the `agents/` directory

**Env vars read by base:**

- `BROWSER_HEADLESS` — `"true"` for headless, `"false"` (default) for visible browser
- `CMM_USERNAME`, `CMM_PASSWORD`, `STEDI_EMAIL`, `STEDI_PASSWORD` — injected as sensitive data so they never appear in screenshots or logs
- `PRESCRIBER_EMAIL` — used by Agent 2 when the CoverMyMeds demo flow sends the request to a prescriber email

---

## Agent 1 — Eligibility Checker

**File:** `agents/eligibility_checker.py`  
**Owner:** Dev 2  
**Portal:** [Stedi](https://stedi.com) (EDI clearinghouse, test mode)

### What it does

1. Loads the patient chart for the given MRN.
2. Uses Browser Use Cloud to navigate the Stedi web portal.
3. Submits a real-time eligibility inquiry (270/271 EDI transaction).
4. Parses the response to determine:
   - Whether the patient has active coverage.
   - Which payer is responsible.
   - Whether prior authorization is required for the prescribed procedure.
   - What supporting documents the payer requires.
5. Writes results to Convex (`eligibilityChecks` table) and advances the PA workflow status to `"form_fill"`.

### Run

```bash
# Via CLI script
uv run python scripts/run_eligibility.py MRN-00421

# Via API
curl -X POST http://localhost:8000/api/eligibility \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421"}'
```

### Output

A JSON object written to `output/<mrn>_eligibility.json`:

```json
{
  "mrn": "MRN-00421",
  "payer_name": "UnitedHealthcare",
  "plan_type": "PPO",
  "coverage_active": true,
  "pa_required": true,
  "required_documents": ["clinical_notes", "lab_results"],
  "policy_rules_ref": "<supermemory-cache-key>"
}
```

### Required env vars

`BROWSER_USE_API_KEY`, `STEDI_API_KEY`, `STEDI_EMAIL`, `STEDI_PASSWORD`, `CONVEX_URL`, `CONVEX_DEPLOY_KEY`

---

## Agent 2 — PA Form Filler

**File:** `agents/pa_form_filler.py`  
**Owner:** Dev 3  
**Portal:** [CoverMyMeds](https://covermymeds.com) (test portal)

> This is the core demo agent — the "money" feature.

### What it does

1. Reads eligibility results from Convex (output of Agent 1).
2. Loads the patient chart to extract demographics, diagnosis codes (ICD-10), procedure codes (CPT), and clinical notes.
3. Uses Browser Use Cloud (`browser-use-2.0` stealth mode) to:
   - Log in to the CoverMyMeds test portal.
   - Start a new PA request.
   - Navigate multi-page form sections.
   - Fill each field using a two-phase **visual DOM scan + semantic matching** strategy:
     - Claude multimodal captures a screenshot of each form section.
     - LLM matches field labels to the EMR JSON using semantic similarity, cross-referencing payer policy rules cached in Supermemory.
   - Synthesize a clinical justification narrative from diagnosis codes, lab values, and clinical notes — surfacing it for HITL review if confidence < 0.8.
   - Attach supporting documents if required.
   - Submit the completed form.
4. Captures a confirmation screenshot (base64-encoded).
5. Writes `form_fill_result` to the Convex PA workflow document and advances status to `"monitoring"`.

### Run

```bash
# Via CLI script
uv run python scripts/run_pa.py MRN-00421

# Demo mode (fixed MRNs, records a GIF)
uv run python scripts/run_pa_demo.py

# Via API
curl -X POST http://localhost:8000/api/pa \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421"}'
```

### Output

A JSON object written to `output/<mrn>_pa_result.json`:

```json
{
  "mrn": "MRN-00421",
  "submission_id": "CMM-XXXX",
  "confirmation_screenshot": "<base64>",
  "fields_filled": [
    {"field_name": "Patient DOB", "value": "1970-03-15", "confidence": 0.98},
    {"field_name": "Clinical Rationale", "value": "...", "confidence": 0.85}
  ],
  "clinical_justification": "Patient presents with PD-L1 positive NSCLC...",
  "hitl_approved": true
}
```

### Confidence scoring

Each filled field receives a composite confidence score (0–1). Fields with score < 0.8 are flagged for human-in-the-loop (HITL) review before submission. The threshold is configurable in `shared/constants.py`.

### Required env vars

`BROWSER_USE_API_KEY`, `CMM_USERNAME`, `CMM_PASSWORD`, `PRESCRIBER_EMAIL`, `CONVEX_URL`, `CONVEX_DEPLOY_KEY`, `SUPERMEMORY_API_KEY` (optional but recommended), `LMNR_PROJECT_API_KEY` (optional tracing)

---

## Agent 3 — Status Monitor

**File:** `agents/status_monitor.py`  
**Owner:** Dev 2  
**Portal:** CoverMyMeds + [Agentmail](https://agentmail.to)

### What it does

1. Reads the `submission_id` from the PA workflow document in Convex (output of Agent 2).
2. Polls the CoverMyMeds portal on a configurable interval to check the current PA status.
3. Detects status transitions:
   - `pending` → `approved`
   - `pending` → `denied`
   - `pending` → `info_requested`
4. On each status change:
   - Writes `monitor_result` to Convex.
   - Sends an alert email via Agentmail (`tools/alert_sender.py`) using pre-built templates:
     - `build_approval_alert` — PA approved notification
     - `build_denial_alert` — denial with reason category
     - `build_delay_alert` — payer requesting additional info
5. Marks the workflow `"completed"` or `"failed"` as appropriate.

### Run

```bash
# Via CLI (requires a submission_id from Agent 2)
uv run python scripts/run_full_flow.py MRN-00421
# (Status monitor runs automatically as step 3 of the full flow)

# Via API — manually trigger a status check for a patient
curl -X POST http://localhost:8000/api/pa/status/check \
  -H "Content-Type: application/json" \
  -d '{"mrn": "MRN-00421", "portal": "covermymeds"}'

# Poll the resulting run
curl http://localhost:8000/api/agents/runs/<run_id>
```

### Output

A JSON object written to the Convex `paRequests` document:

```json
{
  "current_status": "approved",
  "last_checked": "2026-04-11T14:32:00Z",
  "denial_reason": null,
  "denial_category": null
}
```

### Alert emails

Agentmail sends HTML email alerts to the provider contact on status transitions. Alert templates are in `tools/alert_sender.py`. The `AGENTMAIL_API_KEY` env var must be set.

### Required env vars

`BROWSER_USE_API_KEY`, `CMM_USERNAME`, `CMM_PASSWORD`, `AGENTMAIL_API_KEY`, `CONVEX_URL`, `CONVEX_DEPLOY_KEY`

---

## End-to-end pipeline

Run all three agents in sequence for a single patient:

```bash
uv run python scripts/run_full_flow.py MRN-00421
```

The script:
1. Calls `check_eligibility_stedi(mrn)` → Agent 1
2. If `pa_required`, calls `fill_covermymeds_pa(mrn, eligibility_result)` → Agent 2
3. Calls `monitor_covermymeds(mrn, submission_id, patient_name)` → Agent 3

Progress is streamed to stdout with step banners and also persisted to Convex in real time.

---

## Browser Use profile setup

To avoid portal re-authentication on every run, create a persistent Browser Use profile with saved session cookies:

```bash
uv run python scripts/manual_login.py
```

This opens a visible browser window. Log in to CoverMyMeds and Stedi manually. The CLI saves the session to a Browser Use Cloud profile and prints the `BROWSER_USE_PROFILE_ID` UUID. Add that UUID to your `.env`.

---

## Observability

All agents initialize Laminar tracing via `server/observability.py`:

```python
from server.observability import initialize_laminar, shutdown_laminar

initialize_laminar()   # call before agent execution
# ... agent runs ...
shutdown_laminar()     # flush traces on exit
```

Set `LMNR_PROJECT_API_KEY` to enable distributed traces in the [Laminar](https://lmnr.ai) dashboard. Without the key, agents run normally but without trace export.

Laminar records only app-level outer spans plus PHI-redacted `input_preview` / `output_preview` attributes. Browser Use, browser session, and Playwright auto-instrumentation are disabled to avoid exporting raw portal activity or prompts.

---

## Adding a new agent

1. Create `agents/<your_agent>.py` with a module docstring, ownership attribution, and an `async def run_<your_agent>(mrn: str, ...) -> dict` entry point.
2. Import shared utilities from `agents/base.py`.
3. Add a CLI script in `scripts/run_<your_agent>.py`.
4. Register a new API route in `server/routes/`.
5. Add any new Convex tables/indexes to `convex/schema.ts` and create corresponding query/mutation files.
6. Update `shared/models.py` to mirror the new Convex schema.
