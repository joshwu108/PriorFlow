# PriorFlow Backend Specs

These specs were derived from the repository docs plus the actual backend implementation under `server/`, `agents/`, `tools/`, `shared/`, `convex/`, and `tests/`.

The goal is to provide a backend-focused, reimplementation-ready specification set. Frontend behavior is intentionally de-emphasized except where the backend must support dashboard polling or real-time state.

## Files

- `01-backend-overview.md`
  Defines product scope, system boundaries, core flows, and operating modes.
- `02-domain-and-persistence.md`
  Defines enums, entities, storage rules, file artifacts, and state transitions.
- `03-api-contract.md`
  Defines the HTTP API surface, response shapes, fallback behavior, and errors.
- `04-orchestration-and-agents.md`
  Defines the orchestrator, agent lifecycle, retry model, and per-agent behavior.
- `05-integrations-and-ops.md`
  Defines external services, environment variables, runtime expectations, and ops concerns.
- `06-reimplementation-guide.md`
  Defines build order, acceptance criteria, and implementation decisions to resolve up front.

## Canonical Reading Order

1. `01-backend-overview.md`
2. `02-domain-and-persistence.md`
3. `03-api-contract.md`
4. `04-orchestration-and-agents.md`
5. `05-integrations-and-ops.md`
6. `06-reimplementation-guide.md`

## Scope Notes

- Backend-first: patient intake, orchestration, persistence, agent execution, notifications, and monitoring.
- Current-system semantics matter more than early hackathon plans when the two disagree.
- Where the repo contains obvious inconsistencies, those are called out explicitly so a reimplementation can choose the right canonical behavior instead of copying accidents.
