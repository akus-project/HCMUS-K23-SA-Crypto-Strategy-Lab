# React implementation guidance

Applies to implementation and review under `web/`. Read the [root agent contract](../AGENTS.md)
and verify the [UI approval record](../docs/design/approvals.md) before implementing UI. Use the
client-side React, TypeScript, and Vite patterns supported by [this package](package.json).

## State and rendering

- Keep state at the nearest owner that needs it. Derive display values from props and state
  during render. Handle user-triggered work in the corresponding event handler.
- Preserve independent chart state. Use the stable chart ID for the React key and scope market
  data by symbol and timeframe. Follow [the chart context model](src/market/chartContext.ts) and
  the functional updates in [App.tsx](src/App.tsx).
- Prefer direct imports. Start independent requests together. Use Vite dynamic imports with
  `React.lazy` and a fallback when deferring a heavy, optional view measurably improves startup.
  Use React profiling or a production build comparison to justify memoization or chunk changes.

## Requests, subscriptions, and charts

- Use effects to synchronize with external systems, such as a chart instance, a socket, or a
  request tied to the active context. Declare reactive dependencies and pair setup with cleanup.
  Verify cleanup and remounting under the app's existing `StrictMode`.
- Cancel obsolete requests when possible and guard against late responses. Unsubscribe listeners
  when the context changes or the component unmounts. Reject updates from a previous context
  before they reach the active chart.
- Keep imperative Lightweight Charts handles in refs. Create and remove the chart with its
  owning component. Use `setData` to load or replace a history snapshot and `update` for an
  in-order live bar. Keep tick-by-tick chart updates local to the chart.

## Verification

- Use Vitest and Testing Library to test what users can observe through accessible names and roles.
  Follow [App.test.tsx](src/App.test.tsx) for chart isolation. For request lifecycle changes, cover
  context switches, late responses, and teardown when relevant to the approved behavior.
- Run `make lint` and `make typecheck` from the repository root. The [web build](Dockerfile) runs
  ESLint, Prettier, TypeScript, Vitest, and Vite. Run `make web` for serving or startup changes.
  Record the commands and the Actions checks named by the task.

References

- [React guidance on derived state and events](https://react.dev/learn/you-might-not-need-an-effect)
- [React guidance on synchronizing with external systems](https://react.dev/learn/synchronizing-with-effects)
- [Vercel React best practices](https://vercel.com/blog/introducing-react-best-practices)
- [Lightweight Charts series API](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/ISeriesApi)
