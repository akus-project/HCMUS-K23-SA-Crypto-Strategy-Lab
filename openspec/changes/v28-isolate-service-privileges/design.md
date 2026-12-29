# Design

## Context and reuse inventory

`docker-compose.yml`, `docker/postgres/init/`, `backend/src/lab/config.py`, `backend/src/lab/worker.py`, `backend/src/lab/leaderboard/shadow_worker.py`, `backend/src/lab/observability.py` and `backend/tests/integration/test_database_foundation.py` define the local migrator/runtime grant split; API, worker and projector share `lab_app`. `docs/architecture/deployment-view.md` and `docs/architecture/security-v2-8.md` define the proposed public boundary. #48 owns Azure; #80 owns optional Redis and #81 owns model worker.

## Goals / Non-Goals

**Goals:** Separate data-plane principals and deny cross-service/network/secret leakage at a future multi-user release.

**Non-Goals:** Change #48 deployment resources, purchase secret store, create cloud identities, introduce Redis/model services.

## Decisions

- Keep one-shot migrator DDL authority separate from API/worker/projector/optional model grants; derive owner access at the application/query boundary and test service grants as defense in depth. Rejected: shared `lab_app` for all workloads, which permits lateral reads/writes.
- Edge TLS, approved origins and authenticated encrypted cross-zone service hops, private DB/broker/model endpoints, scoped credential rotation, redaction and deny-by-default deployment policy are release prerequisites. Rejected: trust cluster membership or TLS at edge only while crossing a second trust zone.
- Specify operations per role only after final #80/#81 resources are known; do not expand either teammate's issue checklist or select a cloud secret product here. Loopback demo uses local credentials, isolated from public workload identity.

## New surface, removal and evidence

Future role grants, migration/config/deployment changes and deny tests require separate approval; no new dependency, secret or live endpoint now. Replace shared runtime credentials only after migration/backup and role test; never remove migrator audit. `Analyze Code / integration`, `lint`, `build`, `docs` and #48's separately owned live security review.

## Risks / Trade-offs

Grant under-scope → fail workload readiness without elevating to admin. Secret leak → revoke/rotate, redact and verify no browser/log artifact. Redis absent → skip broker ACL until #80 adds it; security gate cannot claim it tested when not deployed.

## Migration Plan

Inventory SQL/resource access, create scoped roles in an approved change, test cross-role denials and restore, then move workload credentials one role at a time. On failure return to private read-only/loopback mode; no public default credentials.
