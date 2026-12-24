# Proposal

## Why

The shipped web server returns 404 or 405 on research actions that work through the development proxy. A successful home-page request hides this failure.

## What Changes

- Forward the existing strategy catalog, definition, experiment and search lifecycle requests through the packaged origin.
- Keep unrelated routes and methods closed and test forwarding failures alongside existing live and trace traffic.
- Deliver the P0.1 packaged-route milestone from the project plan tracked in issue #64.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `realtime-dashboard` — Require packaged research actions to reach the same behavior as the existing application endpoints.

## Impact

Web proxy and its tests only. No new backend API, general proxy, UI redesign, deployment change or dependency. Verify with Analyze Code / web, build and integration plus a packaged browser run. Unrelated refactors, renames, cleanup and upgrades are excluded.
