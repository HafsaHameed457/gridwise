# GridWise

[![CI](https://github.com/HafsaHameed457/gridwise/actions/workflows/ci.yml/badge.svg)](https://github.com/HafsaHameed457/gridwise/actions/workflows/ci.yml)

Energy and industrial sustainability intelligence platform: an API-first service for
exploring public energy data, estimating electricity-related emissions with documented
factors, searching industrial-efficiency guidance, and producing evidence-backed reports.
There is no web frontend; you use it through the REST API or the MCP server.

## Deployed links

| What | URL |
|---|---|
| Production (public) | https://gridwise-liard-zeta.vercel.app |
| Interactive API docs | https://gridwise-liard-zeta.vercel.app/docs |
| Health check | https://gridwise-liard-zeta.vercel.app/health |
| Production (needs a Vercel login) | https://gridwise-hafsahameed457.vercel.app |
| `main` branch alias (needs a Vercel login) | https://gridwise-git-main-hafsahameed457.vercel.app |
| Vercel dashboard (owner only) | https://vercel.com/hafsahameed457/gridwise |
| Repository | https://github.com/HafsaHameed457/gridwise |

> **Status on 2026-12-23:** the deployed build (commit `9c82d90`) answers `404` on every
> route, because a catch-all rewrite in `vercel.json` sent every request to the app as
> `/api/index`. The rewrite has been removed; the links will work once that change is
> pushed, redeployed and checked.

## Deployment details

| Item | Value |
|---|---|
| Vercel project | `gridwise` (FastAPI preset, Hobby plan, region `iad1`) |
| Deploys from | GitHub `main` |
| Database | Neon Postgres, migration `1c6f72f70fd6` (one behind `head`) |
| Data | 8,388 observations, 67 indicators, 65 geographies, 1 emission factor |
| Environment variables | `GRIDWISE_DATABASE_URL`, `GRIDWISE_EIA_API_KEY`, `GRIDWISE_GROQ_API_KEY`, `GRIDWISE_GROQ_MODEL` |

The MCP server and the scheduler are long-running processes and do not run on Vercel.

## API

All `/api/v1` routes and `/metrics` need `Authorization: Bearer <api key>`.

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /ready` | Liveness (neither checks the database) |
| `GET /api/v1/whoami` | Organization behind the key |
| `POST /api/v1/auth/api-keys`, `DELETE /api/v1/auth/api-keys/{id}` | Create or revoke keys (admin) |
| `GET /api/v1/organizations/{id}`, `.../audit-events` | Organization and audit log |
| `GET /api/v1/sources`, `/sources/{id}`, `/sources/{id}/releases` | Data sources |
| `GET /api/v1/indicators`, `/geographies`, `/series` | Energy data |
| `POST /api/v1/emissions/calculate`, `GET /api/v1/emissions/calculations/{id}` | Emissions |
| `POST /api/v1/knowledge/search` | Guidance search |
| `POST /api/v1/reports`, `GET /api/v1/reports/{id}` | Reports |

## Run locally (no Postgres needed)

Requires Python 3.12+. Commands are for PowerShell.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
$env:GRIDWISE_DATABASE_URL = "sqlite+pysqlite:///local.db"
alembic upgrade head
gridwise-demo      # prints your API key once
uvicorn gridwise.api.main:app --reload
```

Then open http://localhost:8000/docs and press **Authorize** with the key.

Set `GRIDWISE_DATABASE_URL` as above even if you have a `.env`, so local commands do not
write to the hosted database. See `.env.example` for settings.

With Docker instead:

```powershell
docker compose up --build
docker compose run --rm api alembic upgrade head
```

## Checks

```powershell
pytest
ruff check .
ruff format --check .
mypy
gridwise-evaluate
alembic check
```

## Commands

| Command | Does |
|---|---|
| `gridwise-demo` | Seeds the synthetic Acme Industries organization |
| `gridwise-pull-eia --start 2015-01 --end 2025-12` | Pulls EIA electricity generation |
| `gridwise-scheduler` | Repeats the EIA pull on an interval |
| `gridwise-mcp` | Runs the MCP server (needs `GRIDWISE_API_KEY`) |
| `gridwise-evaluate` | Runs the gold evaluation cases |

## Embeddings

The default `hash` provider is deterministic and not semantic. For local semantic
embeddings, `pip install -e ".[embeddings]"` and set
`GRIDWISE_EMBEDDING_PROVIDER=fastembed`. Retrieval ignores vectors made by a different
model, so the hosted app (using `hash`, with `fastembed` vectors stored) ranks by keywords only.

## Known limitations

- Reports do not check that the emission factor's geography and year match the observations.
- The guidance corpus is one short demo excerpt, and there is one demo emission factor.
- Not built from the original plan: ingestion, series-comparison, factor-listing and
  question-answering endpoints; PDF/HTML document ingestion; reranking; tracing.
- Backup restore has a [runbook](docs/runbooks/backup_restore.md) but no recorded drill.

## Layout

- `src/gridwise/` — application package
- `tests/` — unit, integration and contract tests
- `migrations/` — Alembic migrations
- `api/index.py` — app export for Vercel
