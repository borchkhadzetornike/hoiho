# Threat model (v1)

One-pager. Meant to be skimmed, not exhaustively formal.

## Assets

| Asset                               | Sensitivity | Where it lives                 |
| ----------------------------------- | ----------- | ------------------------------ |
| ClickHouse cluster data             | High        | The clusters themselves        |
| ClickHouse cluster credentials (RO) | High        | hoiho's SQLite, encrypted      |
| hoiho session cookies               | Medium      | User's browser                 |
| hoiho audit log                     | Medium      | hoiho's SQLite                 |
| OIDC tokens (short-lived)           | Medium      | Server memory + cookie         |
| Source code                         | Low (open)  | git repo                       |

## Actors

| Actor                     | Trust | Motivation (benign / malicious)             |
| ------------------------- | ----- | ------------------------------------------- |
| Internal engineer/analyst | High  | Run queries, learn schemas                  |
| Internal user (curious)   | Med   | Poke around beyond their role               |
| Compromised user account  | Low   | Exfiltrate data, pivot to cluster write     |
| External attacker         | None  | Same, but without a valid session           |
| Operator (infra team)     | High  | Deploy, rotate keys, register clusters      |

## Trust boundaries

1. **Browser ↔ hoiho backend.** HTTPS, OIDC cookie, CSRF protection on state-changing routes (none in v1, but still).
2. **hoiho backend ↔ ClickHouse cluster.** Network may be VPN-only; still treat credentials as secrets. TLS where the cluster supports it.
3. **hoiho backend ↔ SQLite.** Local filesystem. Protect key material via env / KMS, not the DB file alone.
4. **Operator ↔ hoiho.** Operators provision the read-only ClickHouse user. Trusted to do so correctly; documented in the deploy runbook.

## Top risks (v1)

1. **A code path bypasses the parser.** Mitigation: every client construction funnels through one factory that applies `readonly=2`; every query call funnels through one helper that calls `validate_select(...)` first. Unit-tested. Reviewed whenever the query path changes.
2. **Read-only user is misconfigured to have writes.** Mitigation: deploy docs specify the exact `GRANT` statement. Startup check: hoiho issues a write and expects it to be rejected; if it isn't, it refuses to start.
3. **Cluster credentials leaked in logs or error responses.** Mitigation: a single redaction helper used for all cluster-config logging. API error responses never include cluster-config fields.
4. **Session hijacking.** Mitigation: `HttpOnly`, `Secure`, `SameSite`; short session lifetime; rotate session ID on login.
5. **Compromised operator laptop uploads new cluster config with a write-capable user.** Mitigation: startup write-probe above + audit log of cluster registrations (who, when, from where).
6. **Supply chain.** Mitigation: minimal deps; pinned; reviewed on addition.

## Out of scope (v1)

- Nation-state attackers.
- Insider with operator-level access (they can already do anything).
- DoS attacks against hoiho itself beyond per-user rate limiting.
- Data exfiltration via slow-drip querying by a legitimate user (the whole product is about running queries — we audit, we don't prevent).

## What would make us re-threat-model

- Adding write capability of any kind (likely a different product).
- Exposing hoiho to the public internet (currently assumed internal/VPN).
- Supporting a second database type.
- Storing query results beyond the request/response cycle.
