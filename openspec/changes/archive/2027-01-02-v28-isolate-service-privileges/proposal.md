# Proposal

## Why

The local demo shares one application database role across API, worker and projector; network and TLS assumptions do not justify public exposure. Distinct workload privileges and fail-closed deployment boundaries are needed before #48 can consider multi-user ingress.

## What Changes

- Restrict migration, API, search, projector and optional ML workload permissions and secret access to their owned resources.
- Require authenticated TLS at the edge and across deployment trust zones, private PG/Redis/model paths, credential rotation and redacted logs; retain the loopback demo.
- Define how #48 consumes the security gate without modifying its Azure issue or enabling a public endpoint.
- No cloud provisioning, credentials, secret-store purchase, Redis introduction, CI workflow edit, cleanup or unrelated upgrade.

## Capabilities

### New Capabilities

- `service-isolation`: workload authorization and private deployment boundary.

### Modified Capabilities

None.

## Impact

Future DB grants, runtime/deployment configuration and negative connectivity checks; depends on ownership and the service contract with #80/#81. `Analyze Code / integration`, `lint`, `build`, `docs` plus separate deployment evidence are needed later.
