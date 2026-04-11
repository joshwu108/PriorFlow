# PriorFlow Frontend

React SPA for the PriorFlow prior-authorization automation platform. Displays live agent runs, patient charts, eligibility results, and PA request status — all polled from the FastAPI backend.

## Tech Stack

| Layer | Library / Version |
|---|---|
| Framework | React 18 + React Router 7 |
| Build | Vite 6 |
| Language | TypeScript 5.7 |
| Styling | Tailwind CSS 4 (CSS-first, no config file) |
| UI primitives | shadcn-style Radix wrappers (`src/app/components/ui/`) |
| Forms | react-hook-form |
| Charts | Recharts |
| Animations | Motion (framer-motion successor) |
| Toasts | Sonner |
| Icons | Lucide React |
| Convex client | `convex` (optional; see below) |

## Running Locally

```bash
npm install
npm run dev       # starts Vite dev server on http://localhost:5173
npm run build     # production build → dist/
```

The dev server expects the FastAPI backend running on `http://localhost:8000`. Set `VITE_API_URL` to override (see [Environment Variables](#environment-variables)).

## Project Structure

```
frontend/
├── src/
│   ├── main.tsx                  # Entry point; mounts App (+ ConvexProvider if enabled)
│   ├── app/
│   │   ├── App.tsx               # RouterProvider root
│   │   ├── routes.ts             # createBrowserRouter route table
│   │   ├── pages/                # One file per route
│   │   │   ├── Home.tsx          # Dashboard (pipeline stages, metrics)
│   │   │   ├── Patients.tsx      # Patient list + chart upload
│   │   │   ├── Eligibility.tsx   # Eligibility check results
│   │   │   ├── PARequests.tsx    # PA request list filtered by status tabs
│   │   │   ├── AgentActivity.tsx # Live agent run log + GIF viewer
│   │   │   ├── MockPortal.tsx    # In-browser mock payer portal
│   │   │   ├── HumanReview.tsx    # HITL review queue with priority classification + confidence
│   │   │   ├── Settings.tsx      # Environment / integration settings
│   │   │   ├── SignIn.tsx        # Sign-in screen (client-side only, no auth server)
│   │   │   ├── Layout.tsx        # Shell: sidebar, nav, toast outlet; owns PADashboardContext
│   │   │   └── NotFound.tsx      # 404 fallback
│   │   └── components/
│   │       ├── AgentActivityFeed.tsx   # Streaming step log for a single agent run
│   │       ├── ChartUploader.tsx       # PDF drag-and-drop → POST /intake/pdf
│   │       ├── ConfidenceMeter.tsx     # Circular confidence gauge with OKLCH color-coded thresholds
│   │       ├── EligibilityResult.tsx   # Coverage badge + copay/deductible summary
│   │       ├── PARequestCard.tsx       # Single PA request status card
│   │       ├── PAStatusBadge.tsx       # Colored label for PAStatus values
│   │       ├── PatientCard.tsx         # Patient summary tile
│   │       ├── PatientList.tsx         # Filterable patient list
│   │       ├── StatusTimeline.tsx      # Visual pipeline stages for a PA request
│   │       ├── WorkflowBoard.tsx       # Pipeline stage visualization with flow connectors
│   │       ├── page-layout.tsx         # Reusable page header + content wrapper
│   │       └── ui/                     # shadcn-style Radix primitives (40+ components)
│   ├── lib/
│   │   ├── api.ts                # HTTP client — all REST calls to the backend
│   │   ├── hooks.ts              # usePADashboard hook + PADashboardContext
│   │   ├── convex.ts             # Optional ConvexReactClient setup
│   │   ├── types.ts              # Shared TypeScript domain types
│   │   ├── dashboard.ts          # Pure helpers: labels, initials, notifications
│   │   └── demoData.ts           # Static snapshot data (not currently used at runtime)
│   └── styles/
│       ├── index.css             # Entry stylesheet — chains fonts → tailwind → theme
│       ├── tailwind.css          # Tailwind v4 CSS-first import + tw-animate-css
│       ├── theme.css             # Design tokens: OKLCH color palette, dark mode, sidebar vars
│       └── fonts.css             # @font-face declarations
└── vite.config.ts                # Vite config: React plugin, Tailwind plugin, path aliases
```

## Routes

| Path | Page | Description |
|---|---|---|
| `/signin` | `SignIn` | Splash screen; health-checks the API then navigates to `/` |
| `/` | `Home` | Pipeline dashboard with per-stage counts and metrics |
| `/patients` | `Patients` | Patient chart list; PDF intake upload |
| `/eligibility` | `Eligibility` | Eligibility check results per patient |
| `/pa-requests` | `PARequests` | PA requests tabbed by status |
| `/human-review` | `HumanReview` | Human-in-the-loop review queue with priority classification and confidence scoring |
| `/agent-activity` | `AgentActivity` | Agent run history and GIF recordings |
| `/mock-portal` | `MockPortal` | Simulated payer portal (demo mode) |
| `/settings` | `Settings` | Backend / integration configuration |

All routes share the `Layout` shell (sidebar navigation + notification drawer).

## Data Fetching and State

There is no global state library. Data flows through a single hook:

**`usePADashboard()`** (`src/lib/hooks.ts`)  
Polls all four backend list endpoints every 5 seconds and exposes the result as a `PADashboardData` object with `patients`, `eligibilityResults`, `paRequests`, `agentRuns`, computed `metrics`, and `refreshData`.

**`PADashboardContext`**  
`Layout.tsx` runs `usePADashboard` once and provides the result through context. Child pages read it with `usePADashboardContext()` — no prop drilling and no duplicate network calls.

## API Integration (`src/lib/api.ts`)

All HTTP calls funnel through `fetchJSON(path, init?)`, which prepends `API_BASE`:

```
API_BASE = VITE_API_URL ?? 'http://localhost:8000/api'
```

Key call groups:

| Group | Functions |
|---|---|
| Patients | `getPatients()`, `getPatient(id)`, `uploadChart()`, `uploadPdfAndStartFlow(file)` |
| Eligibility | `getEligibilityResults()`, `checkEligibility(patientId)` (triggers agent + polls result) |
| PA requests | `getPARequests()`, `getPARequest(id)`, `createPARequest(mrn, portal)` |
| Agent runs | `getAgentRuns()`, `getAgentRun(id)` |
| Health | `getHealth()` |
| Dashboard | `getDashboardMetrics()` (aggregates the above) |

`checkEligibility` is the one stateful call: it `POST /eligibility/check`, then polls `GET /agents/runs/:runId` until the run settles, then fetches `GET /eligibility/:mrn` for the final result.

> **Known quirk — GIF URLs:** `AgentActivity.tsx` constructs GIF download links by prepending `VITE_API_URL || 'http://localhost:8000'` (origin, no `/api`) to the path `/api/agents/gif/<filename>`. This works correctly with the default URL. If you set `VITE_API_URL` to a value that already ends in `/api`, the GIF path will be double-prefixed. Keep `VITE_API_URL` as an origin-plus-base (`http://host/api`) and ensure `AgentActivity.tsx` strips the `/api` suffix when building GIF links, or align the two patterns.

## Convex Integration

Convex is **optional** in the frontend. `src/lib/convex.ts` creates a `ConvexReactClient` only if `VITE_CONVEX_URL` is defined. `main.tsx` wraps the app in `ConvexProvider` when the client is available, logging a warning otherwise. No `useQuery` / `useMutation` Convex hooks are used in the application yet — real-time data arrives via the polling REST layer instead.

## Styling

Tailwind 4 is configured through the `@tailwindcss/vite` plugin (no `tailwind.config.js`). Source scanning is declared in `tailwind.css`:

```css
@import 'tailwindcss' source(none);
@source '../**/*.{js,ts,jsx,tsx}';
```

Design tokens live in `theme.css` as CSS custom properties on `:root` / `.dark`, covering the full OKLCH color palette, semantic surface colors, and sidebar layout variables. The `ui/` components are shadcn-style wrappers around Radix primitives that consume these tokens via `cn()` (`clsx` + `tailwind-merge`).

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000/api` | Base URL for all backend REST calls |
| `VITE_CONVEX_URL` | _(unset)_ | Convex deployment URL; enables `ConvexProvider` when set |

Copy `../.env.example` to `../.env` and fill in values. See [`docs/environment-variables.md`](../docs/environment-variables.md) for full details.

## PA Status Values

The frontend keeps the persisted backend status contract separate from UI display status:

- `BackendPAStatus` models values written by Python and Convex.
- `PAStatus` models the UI-facing states rendered by React.

The adapter in `src/lib/api.ts` maps backend `submitted` to the UI display state `submitting`.

### BackendPAStatus

| Value | Source | Meaning |
|---|---|---|
| `pending` | Backend | Queued, not yet started |
| `submitted` | Backend | Successfully submitted by the backend workflow |
| `approved` | Backend | PA approved |
| `denied` | Backend | PA denied |
| `more_info_needed` | Backend | Payer requests additional documentation |
| `cancelled` | Backend | Request cancelled |

### PAStatus

| Value | Source | Meaning |
|---|---|---|
| `pending` | UI | Queued, not yet started |
| `checking_eligibility` | Frontend only | In-progress display state |
| `generating_request` | Frontend only | In-progress display state |
| `submitting` | Frontend only | In-progress display state |
| `approved` | UI | PA approved |
| `denied` | UI | PA denied |
| `more_info_needed` | UI | Payer requests additional documentation |

See [`specs/02-domain-and-persistence.md`](../specs/02-domain-and-persistence.md) for the full backend enum definition.
