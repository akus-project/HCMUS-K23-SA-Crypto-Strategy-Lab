# Tasks

## 1. Identity boundary

- [x] 1.1 Add failing issuer/audience/algorithm/expiry/JWKS rotation cases, implement access-token validation and stable issuer-subject principal resolution; verify no protected read or job on invalid credentials. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [x] 1.2 Add failing non-loopback/deployed trusted-demo cases, enforce local-only principal and startup guard; verify protected requests never fall back to demo mode. Required checks — `Analyze Code / unit`, `Analyze Code / integration`, `Analyze Code / build`.
- [x] 1.3 After the separately approved IdP policy and V2.8 Figma mockup, integrate browser PKCE/in-memory tokens and reauthentication; verify expiry, origin, storage and no-cookie fallback. Required checks — `Analyze Code / web`, `Analyze Code / integration`.

## 2. Closure

- [x] 2.1 Remove superseded anonymous research entry, dead code, temporary files and debug output; verify exact-head security contract and local setup evidence. Required checks — `Analyze Code / lint`, `Analyze Code / docs`, `Analyze Code / build`.
