# Domain And Persistence

## Enums

### `Portal`

- `stedi`
- `claimmd`
- `covermymeds`
- `flexpa`
- `mock`

### `AgentType`

- `eligibility`
- `pa_form_filler`
- `status_monitor`

### `PAStatusEnum`

Values defined in `shared/models.py` and used by the Python backend:

- `pending`
- `submitted`
- `approved`
- `denied`
- `more_info_needed`
- `cancelled`

The frontend TypeScript `PAStatus` type (`frontend/src/lib/types.ts`) also includes
the UI-only in-progress states `checking_eligibility`, `generating_request`, and
`submitting`.  These are **not** in the Python enum and are never written by the
backend or orchestrator — they exist solely for frontend display purposes. The
frontend adapter maps backend `submitted` into the UI display state `submitting`.

## Core Entities

### `PatientChart`

Represents the canonical patient record used by all agents.

Required sections:

- `patient`
- `insurance`
- `diagnosis`
- `provider`

Optional sections:

- `medication`
- `procedure`

Supporting evidence:

- `prior_therapies: list[str]`
- `labs: dict[str, str]`
- `imaging: dict[str, str]`

### `EligibilityResult`

Represents the output of Agent 1.

Key fields:

- identity: `mrn`, `portal`, `payer`
- coverage: `coverage_active`, `copay`, `deductible`, `out_of_pocket_max`
- PA signal: `pa_required`, `pa_required_reason`
- provenance: `raw_response`, `checked_at`

Storage rule:

- upsert by `(mrn, portal)`

### `PARequest`

Represents the main PA lifecycle record displayed by the system.

Key fields:

- identity: `mrn`, `portal`
- requested therapy: `medication_or_procedure`
- lifecycle: `status`
- execution notes: `fields_filled`, `gaps_detected`
- output detail: `justification_summary`, `submission_id`, `gif_path`
- timestamps: `created_at`, `updated_at`

Storage rule:

- upsert by `(mrn, portal)`
- only one active PA request per MRN and portal in the current design

### `PAStatusUpdate`

Represents a status observation from Agent 3.

Key fields:

- `request_id`
- `mrn`
- `portal`
- `status`
- `determination_date`
- `denial_reason`
- `notes`
- `checked_at`

Current persistence behavior:

- saved to local file `output/status_<MRN>.json`
- also used to advance the `PARequest.status`
- not stored in a dedicated Convex table today

### `AgentRun`

Represents a single async agent execution.

Key fields:

- `id` / external `run_id`
- `agent_type`
- `mrn`
- `portal`
- `started_at`
- `completed_at`
- `steps_taken`
- `max_steps`
- `success`
- `error_message`
- `gif_path`

Runtime-only fields in memory:

- `status` (`started`, `retrying`, `completed`, `failed`)
- `execution_mode` (`live` or `fixture`)
- `logs: list[str]`

### `AlertPayload`

Represents a notification event.

Allowed `event_type` values:

- `approved`
- `denied`
- `delayed`
- `error`
- `submitted`

## Storage Layers

### Local files

Used for fixtures, demo mode, and fallback persistence.

Canonical directories:

- `data/charts/`
  - canonical patient charts
- `data/fixtures/`
  - sample agent outputs
- `data/uploads/`
  - uploaded intake PDFs
- `output/`
  - live run artifacts
- `output/minimax/`
  - structured PDF extraction payloads

Canonical artifact names:

- `output/eligibility_<MRN>.json`
- `output/pa_submission_<MRN>.json`
- `output/status_<MRN>.json`
- `output/minimax/<MRN>_extraction.json`
- `data/uploads/<MRN>/latest.pdf`

### Convex tables

Defined in `convex/schema.ts`.

- `patients`
- `eligibilityChecks`
- `paRequests`
- `agentRuns`
- `alerts`

## Field Mapping Rules

Python models use snake_case. Convex uses camelCase in many fields.

Important mappings:

- `coverage_active` -> `coverageActive`
- `out_of_pocket_max` -> `outOfPocketMax`
- `pa_required` -> `paRequired`
- `pa_required_reason` -> `paRequiredReason`
- `raw_response` -> `rawResponse`
- `medication_or_procedure` -> `medicationOrProcedure`
- `fields_filled` -> `fieldsFilled`
- `gaps_detected` -> `gapsDetected`
- `justification_summary` -> `justificationSummary`
- `submission_id` -> `submissionId`
- `gif_path` -> `gifPath`
- `created_at` -> `createdAt`
- `updated_at` -> `updatedAt`

Reimplementation guidance:

- keep one canonical internal model shape
- make persistence adapters responsible for case conversion

## Status Progression Rules

The current `db_client` prevents PA status regression.

Observed rank order (Python backend `PAStatusEnum` values only):

1. `pending`
2. `submitted`
3. terminal or higher-priority states:
   - `more_info_needed`
   - `approved`
   - `denied`
   - `cancelled`

Rule:

- an incoming status must not replace a higher-ranked existing status

## Chart Merge Rules For PDF Intake

When a PDF intake payload is matched to an existing MRN:

- only non-empty extracted fields overwrite existing values
- `patient.name` is recomputed from first/last name
- if `medication` is missing in existing chart, it is created
- `prior_therapies`, `labs`, and `imaging` are replaced only when the extracted payload contains non-empty values
- the merged chart must still validate against `PatientChart`

MRN matching logic:

1. exact insurance `member_id` match
2. fallback match on `first_name + last_name + dob`
3. otherwise create a new MRN in format `MRN-AUTO-YYYYMMDDHHMMSS`
