# Reimplementation Guide

## Recommended Build Order

### Phase 1: Contracts And Persistence

Build first:

- shared domain models
- storage adapters
- patient CRUD
- PA request upsert logic
- agent run tracking

Acceptance criteria:

- all chart fixtures validate
- snake_case to camelCase mapping is covered by tests
- local mode works without Convex
- Convex mode works without changing route contracts

### Phase 2: Intake Pipeline

Build:

- PDF upload endpoint
- MiniMax extraction client
- extraction normalization and regex backfill
- chart merge logic

Acceptance criteria:

- PDF creates or updates a patient
- extraction payload is persisted
- full-flow dispatch can be triggered from intake

### Phase 3: Orchestrator

Build:

- run creation
- async task launch
- retry and timeout handling
- polling endpoints

Acceptance criteria:

- run IDs are stable and pollable
- timeouts with fresh artifacts are treated as successful
- failed tasks expose useful error messages

### Phase 4: Eligibility Agent

Build:

- Stedi browser flow
- plain-text summary parsing
- eligibility persistence

Acceptance criteria:

- structured output matches `EligibilityResult`
- `GET /api/eligibility/{mrn}` reflects live or fixture state

### Phase 5: PA Submission Agent

Build:

- CoverMyMeds session management
- new request flow
- justification generator
- PA request persistence
- alert emission

Acceptance criteria:

- `POST /api/pa/submit` returns a `run_id`
- `GET /api/pa` shows the request immediately
- justification includes diagnosis, prior therapies, labs, imaging, and provider details

### Phase 6: Status Monitor

Build:

- status scraping
- status mapping
- PA status advancement
- delayed/approval/denial alerts

Acceptance criteria:

- `save_status_update` advances the existing PA request
- approved and denied summaries trigger alerts

## Test Suite To Preserve

At minimum, port these behaviors from the current repository tests:

- all patient chart fixtures validate against the shared schema
- optional Convex fields are omitted from payloads when empty
- PA status cannot regress
- intake can create a patient and start the flow
- eligibility accepts `finished` task status if output exists
- portal-failure summaries raise explicit errors
- status monitor maps summaries to `PAStatusEnum`
- API routes honor Convex-first or local-fallback behavior

## Decisions To Make Explicit Before Rebuild

### 1. Sequential vs parallel full flow

Current code:

- eligibility and PA run in parallel

Original product story:

- eligibility first, then PA

Recommendation:

- choose one canonical behavior and encode it in tests

### 2. True payer submission vs prescriber handoff

Current PA prompt:

- `Send To Prescriber`

Original product story:

- submit electronically to payer

Recommendation:

- make submission target configurable per environment

### 3. Status persistence model

Current code:

- local status artifact plus PA-request status update

Recommendation:

- either keep this intentionally simple
- or add a dedicated status history table

### 4. Scheduler activation

Current code:

- scheduler exists but is dormant

Recommendation:

- decide whether background polling belongs in the API process, a worker, or an external scheduler

### 5. Local fallback policy

Current code:

- local files are core to the current developer/demo experience

Recommendation:

- preserve local fallback for reproducibility even if production uses Convex only

## Suggested Deliverables For A Clean Rebuild

- backend service with the same route contract
- shared model library
- persistence adapters for local and Convex backends
- deterministic agent wrappers with explicit output contracts
- test suite covering fallback behavior and async orchestration
- environment template that matches the actual auth model

## Frontend Dependency Surface

Even with frontend details omitted, the rebuilt backend must support:

- patient list and detail retrieval
- intake upload
- eligibility, PA, and status triggers
- PA list/status polling
- agent run polling
- memory insight lookup
- GIF download for demo playback

That is the minimum backend surface needed for the existing dashboard concept.
