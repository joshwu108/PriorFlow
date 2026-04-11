# Convex Deployment

PriorFlow uses [Convex](https://convex.dev) as its real-time state bus. The Convex deployment hosts the database schema, TypeScript query/mutation functions, and WebSocket subscriptions that push live updates to the React dashboard and coordinate state between the three agents.

---

## Architecture overview

```
Python agents / FastAPI  ──HTTP mutations──▶  Convex cloud
                                              (schema.ts + *.ts functions)
React frontend  ◀──WebSocket subscriptions──  Convex cloud
```

The Python backend calls Convex via HTTP (`server/services/convex_client.py`). The frontend uses the official `convex` npm package (`frontend/src/lib/convex.ts`).

---

## Prerequisites

- Node.js ≥ 20 installed
- Convex CLI: `npm install -g convex`
- A free Convex account: <https://dashboard.convex.dev>

---

## First-time setup

### 1. Log in to Convex

```bash
npx convex login
```

Follow the browser OAuth prompt. Your credentials are stored locally by the CLI.

### 2. Create a project

If you don't have an existing deployment, initialise one from the repo root:

```bash
npx convex dev --once
```

The CLI will ask whether to create a new project or link to an existing one. Choose **Create a new project**, give it a name (e.g. `priorflow`), and select your team. After the prompt completes you will see output like:

```
✔  Convex functions ready! (https://hip-armadillo-151.convex.cloud)
```

Copy that URL — it is your `CONVEX_URL` and `VITE_CONVEX_URL`.

### 3. Retrieve the deploy key

1. Open the [Convex dashboard](https://dashboard.convex.dev).
2. Select your project → **Settings** → **Deploy keys**.
3. Click **Generate deploy key** for the `dev` environment.
4. Copy the key (format: `dev:<slug>|<token>`) into `CONVEX_DEPLOY_KEY` in your `.env`.

### 4. Set the URLs in `.env`

```dotenv
CONVEX_URL=https://<your-slug>.convex.cloud
CONVEX_DEPLOY_KEY=dev:<your-slug>|<token>
VITE_CONVEX_URL=https://<your-slug>.convex.cloud
```

> The frontend requires `VITE_CONVEX_URL` (note the `VITE_` prefix). The root `.env` currently has `VITED_CONVEX_URL` — rename it to `VITE_CONVEX_URL`.

---

## Development workflow

Start the Convex dev server alongside the app. It watches `convex/` for changes and hot-reloads functions:

```bash
# In a dedicated terminal
npx convex dev
```

Every time you edit a file in `convex/`, the CLI pushes the updated functions within seconds. Leave this running while you develop.

---

## Pushing functions without the watcher

For CI or one-shot deploys:

```bash
npx convex deploy
```

This pushes the current state of `convex/` to the linked deployment and exits.

---

## Database schema

The schema is defined in `convex/schema.ts` and mirrors `shared/models.py`. Tables:

| Table | Purpose |
|-------|---------|
| `patients` | Patient demographics and clinical data loaded from chart JSON |
| `eligibilityChecks` | Results from Agent 1 (Stedi) per patient |
| `paRequests` | PA workflow documents, status, and agent outputs |
| `agentRuns` | Individual agent execution records with timing and screenshots |
| `alerts` | Agentmail notification records |

Key indexes (defined in `schema.ts`):

- `eligibilityChecks` — by MRN, by status
- `paRequests` — by MRN, by status
- `agentRuns` — by run ID, by MRN
- `alerts` — by MRN

To inspect your live data, open the **Data** tab in the Convex dashboard.

---

## Seeding the database

After deploying, seed patient fixtures so the dashboard has data to display:

```bash
uv run python scripts/seed_data.py
```

This reads from `data/fixtures/` and calls Convex mutations via HTTP. Requires `CONVEX_URL` and `CONVEX_DEPLOY_KEY` in `.env`.

---

## Production deployment

For a production environment:

1. Create a **prod** environment in the Convex dashboard.
2. Generate a separate prod deploy key.
3. Set `CONVEX_URL`, `CONVEX_DEPLOY_KEY`, and `VITE_CONVEX_URL` to the prod values.
4. Deploy:

```bash
CONVEX_DEPLOY_KEY=prod:<slug>|<token> npx convex deploy
```

5. Build the frontend with the prod URL baked in:

```bash
cd frontend
VITE_CONVEX_URL=https://<your-prod-slug>.convex.cloud npm run build
```

The `dist/` folder can be served from any static host (Vercel, Netlify, S3 + CloudFront, etc.).

---

## Generated files

The Convex CLI writes auto-generated TypeScript types to `convex/_generated/`. These files are git-ignored and must be regenerated after every schema change by running `npx convex dev` or `npx convex deploy`. Do not edit them manually.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Frontend shows "Convex URL not configured" | Check that `VITE_CONVEX_URL` (not `VITED_CONVEX_URL`) is set and Vite was restarted after `.env` changes |
| Python backend returns 401/403 on mutations | Verify `CONVEX_DEPLOY_KEY` is correct and not expired |
| `convex/_generated/` is missing | Run `npx convex dev --once` to regenerate |
| Schema changes not reflected | Restart `npx convex dev` or run `npx convex deploy` |
| Seed script fails with `404 Not Found` | Ensure the Convex function names in `seed_data.py` match those in `convex/*.ts` |
