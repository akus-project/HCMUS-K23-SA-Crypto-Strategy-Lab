# Proposal

## Why

The trusted local demo accepts unauthenticated requests; it cannot identify a researcher before private research access is introduced. Establish a verifiable identity boundary without building an identity provider or exposing the demo.

## What Changes

- Validate externally issued access tokens for protected REST requests and resolve a stable principal from issuer and subject; deny invalid and expired credentials.
- Preserve a distinct loopback-only trusted-demo principal; specify PKCE browser reauthentication and the gate for any new authentication UI.
- Record the current endpoint/data inventory and issuer policy needed for the later ownership change; inventory is planning evidence, not a standalone implementation task.
- No account creation, IdP vendor choice, credential setup, production exposure, generic login service, unrelated refactor or dependency upgrade.

## Capabilities

### New Capabilities

- `research-identity`: authenticated researcher principal and isolated trusted-demo mode.

### Modified Capabilities

None.

## Impact

Future API authentication boundary, browser session integration after mockup approval and startup configuration; no runtime changes in this PR. `Analyze Code / unit`, `integration`, `web`, `lint` and `docs` provide implementation evidence only on a future exact head. IdP/tenant/client registration, redirect origins and cost require separate approval before implementation.
