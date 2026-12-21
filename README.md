# GridWise

[![CI](https://github.com/HafsaHameed457/gridwise/actions/workflows/ci.yml/badge.svg)](https://github.com/HafsaHameed457/gridwise/actions/workflows/ci.yml)

Energy & industrial sustainability intelligence platform.

API-first service for exploring public energy data, estimating electricity-related
emissions with documented factors, retrieving industrial-efficiency guidance, and
producing evidence-backed reports.

## Status

Early development. The project blueprint lives in `plan.md` (kept local, not tracked).

## Layout

- `src/gridwise/` — application package
- `tests/` — unit, integration, contract, security, evaluation and end-to-end tests

## Development

Requires Python 3.12+.

```bash
python -m venv .venv
.venv/Scripts/activate   # Windows
pip install -e ".[dev]"
pytest
ruff check .
```

## Database migrations

Alembic reads `GRIDWISE_DATABASE_URL` (from the environment or `.env`).

```bash
alembic upgrade head                          # apply migrations
alembic revision --autogenerate -m "change"    # create a migration from model changes
alembic check                                 # verify models and schema agree
```

## Embeddings

Free local embeddings run on CPU via `fastembed` (no API key):

```bash
pip install "gridwise[embeddings]"
export GRIDWISE_EMBEDDING_PROVIDER=fastembed
```

The default `hash` provider is deterministic and only meant for tests. Chunks
record which model embedded them, and retrieval ignores vectors from a
different model.

## Running with Docker

```bash
docker compose up --build       # API on http://localhost:8000, Postgres on 5432
docker compose run --rm api alembic upgrade head   # apply migrations
```

The API image can also be deployed alone:

```bash
docker build -t gridwise-api .
docker run -p 8000:8000 -e GRIDWISE_DATABASE_URL="postgresql+psycopg://..." gridwise-api
```

At deploy time set `GRIDWISE_DATABASE_URL` (for example the Neon connection
string) and, for the MCP server, `GRIDWISE_API_KEY`.

## Deploying to Vercel

`vercel.json`, `api/index.py`, and `requirements.txt` at the repository root
deploy the API as a Python serverless function. Add the environment variables
(NEON `GRIDWISE_DATABASE_URL`, optionally `GRIDWISE_EIA_API_KEY` and
`GRIDWISE_EMBEDDING_PROVIDER`) in the Vercel project settings. Note that the
MCP server and scheduled ingestion are long-running processes and do not run on
Vercel.
