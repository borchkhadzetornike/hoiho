# Runbook: rotating `HOIHO_DB_ENCRYPTION_KEY`

## TL;DR — rotation is not implemented in v1

There is no `/admin/rotate-key` endpoint, no scheduled job, no CLI command. If you change `HOIHO_DB_ENCRYPTION_KEY` and restart the backend, every existing encrypted credential becomes undecryptable and the cluster CRUD layer starts erroring with `CRYPTO_ERROR` on read. **Don't do that.**

This is deliberate. v1 is "the smallest thing that's secure enough to ship to a small internal team running ClickHouse". Routine key rotation belongs to v2 alongside actual operational concerns like multi-tenant isolation and SSO. See `CLAUDE.md` § "Non-goals (v1)" and ADR-0001 (which justifies storing all operational state — including these credentials — in Postgres) for the rationale.

## If you must rotate today (incident path)

You'd reach for this if a Fernet key leaked or you discovered an old one was committed somewhere it shouldn't have been. Pseudocode for a one-off offline rotation:

```python
# Run with both keys exported in the environment.
from cryptography.fernet import Fernet
from sqlalchemy import select

old = Fernet(os.environ["HOIHO_DB_ENCRYPTION_KEY"].encode())
new = Fernet(os.environ["HOIHO_DB_ENCRYPTION_KEY_NEW"].encode())

async with AsyncSessionLocal() as s:
    rows = (await s.execute(select(Cluster))).scalars().all()
    for c in rows:
        plaintext = old.decrypt(c.ro_password_ct)
        c.ro_password_ct = new.encrypt(plaintext)
    await s.commit()
```

Then swap `HOIHO_DB_ENCRYPTION_KEY` → the new value in `.env` (or your secret manager) and restart the backend. The old key can be destroyed.

Three things to do in addition, none of which the script above handles:

1. **Stop the backend before running the script** — otherwise concurrent updates against rows you haven't re-encrypted yet will land on the new-key Fernet and fail to round-trip. Take a maintenance window.
2. **Snapshot the database first** — Postgres point-in-time recovery is your friend, but the script touches every cluster row in one transaction and a bad re-encryption is silent until somebody opens the cluster page.
3. **Audit the result** — for each cluster, run the connection probe (`POST /clusters/{id}/test-connection`) afterwards. Check #2 (auth) decrypts the credential and connects. Three pass, you're done; one fails, restore the snapshot and figure out why.

## Why no built-in rotation

The `clusters.ro_password_ct` column is the only thing encrypted at rest with this key. There's exactly one consumer (the cluster CRUD path), one writer, one reader — the surface area is small enough that a one-off rotation script is not worse than a generic rotation framework, and a generic framework would imply a key-versioning column and a key store (Vault, KMS) we don't have. Until we add a second use of the key — or until the cluster table has enough rows that a stop-the-world rotation is unacceptable — the offline approach above is the supported path.

If you've gotten to the point where rotation is painful, that's the cue to write an ADR superseding this runbook.
