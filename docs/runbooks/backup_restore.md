# Runbook: Backup and restore

Scope: the PostgreSQL database (Neon project `gridwise`) and the report
artifacts stored in it.

## Objectives

| Measure | Target | How |
|---|---|---|
| RPO (max data loss) | 6 hours | Neon point-in-time restore window (`history_retention_seconds = 21600`) |
| RTO (time to recover) | 1 hour | Branch restore from the Neon console, then redeploy |

Set the targets to real numbers once the product has production users. Do not
claim they are met until a restore drill has passed.

## What exists

- **Neon branches / PITR**: the primary recovery mechanism. The console
  (console.neon.tech → project → Branches) can restore a branch to a timestamp
  or create a branch from a point in time. Restores never touch the existing
  branch until you switch the connection string.
- **Logical dumps**: for portability and drills.

## Logical backup

```bash
pg_dump "$GRIDWISE_DATABASE_URL" -Fc -f gridwise_$(date +%F).dump
```

`GRIDWISE_DATABASE_URL` must be the direct Postgres URL (the same value used by
the app, minus the SQLAlchemy `+psycopg` driver suffix if your pg_dump needs it).

## Restore

Restore into a scratch database or a new Neon branch, never over the live one:

```bash
# 1. create a scratch branch/database in Neon
# 2. restore
pg_restore --clean --if-exists -d "$SCRATCH_DATABASE_URL" gridwise_YYYY-MM-DD.dump
# 3. point a test deployment at the scratch URL and verify
```

## Verification after restore

1. `alembic current` prints the expected revision (should match `head`).
2. Row counts look right:
   ```sql
   select 'observations', count(*) from observations
   union all select 'documents', count(*) from documents
   union all select 'reports', count(*) from reports;
   ```
3. Report manifests still reference existing factors:
   `select count(*) from reports where reproducibility_manifest->>'factor_id' is not null;`
4. Application checks: `pytest` and `gridwise-evaluate` pass locally.
5. A smoke request against the API (`/health`, `/api/v1/sources`) succeeds.

## Drill checklist

- [ ] Restore to a scratch branch completes within the RTO
- [ ] `alembic current` equals `head`
- [ ] Row counts match the source snapshot
- [ ] API smoke test passes against the restored branch
- [ ] Date, operator, and measured RTO/RPO recorded here

## Drill history

| Date | Operator | Result | Notes |
|---|---|---|---|
| _none yet_ | | | |
