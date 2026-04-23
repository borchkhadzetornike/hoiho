# Runbook: dev environment reset

Three things you'll do all the time. Knowing the difference matters — picking the wrong one is how you end up debugging a real problem against stale state, or vice versa.

## Clean slate (volume nuke)

Wipes Postgres and ClickHouse data. Use before any E2E verification, before reproducing a "fresh-install" bug, and any time you're about to claim something works "from scratch".

```bash
docker compose down -v
docker compose up -d --wait
```

The `-v` flag is the load-bearing part — without it, `down` keeps the named volumes (`hoiho_postgres_data`, ClickHouse storage) and the next `up` reuses whatever was in them. After volume-nuke + `up`, the backend lifespan re-seeds the initial superuser from `HOIHO_INITIAL_SUPERUSER_*` env vars and `must_change_password=true` is the only state that exists.

## Restart backend only (keep data)

For "I changed Python code, want it picked up, but my registered clusters and history are still useful":

```bash
docker compose build backend
docker compose up -d --wait backend
```

This rebuilds the backend image and recreates *only* the backend container. Postgres + ClickHouse keep running with their volumes intact. Frontend stays on its current image too.

## Verify a slice E2E ran against clean state

The rule, established 2026-04-23 after the slice-3 E2E lesson: **every slice E2E starts with a volume nuke.** Not "I'll just SQL-fix the surprise data" — by the time you're noticing surprise data, you've already lost the property you wanted to verify (that the slice works from a documented starting point).

Before you start an E2E for slice N:

```bash
docker compose down -v
docker compose up -d --wait
docker compose ps                    # all four containers Healthy
docker compose exec -T postgres psql -U hoiho -d hoiho \
  -c "SELECT email, must_change_password FROM users;" \
  -c "SELECT count(*) FROM clusters;" \
  -c "SELECT count(*) FROM audit_log;"
```

Expected: one user (`admin@example.com / must_change_password=t`), zero clusters, zero audit rows. Anything else means the volume didn't actually nuke — investigate before continuing.

Then log in through the UI at <http://localhost:3000/login> using the seed password from `.env` (`HOIHO_INITIAL_SUPERUSER_PASSWORD`). The forced-change flow gives you a real admin password set by hand, never via shell. Don't paste a password into `psql` to "fix" surprise state — if you find yourself writing `UPDATE users SET password_hash=...` in a dev terminal, stop and `down -v` first.
