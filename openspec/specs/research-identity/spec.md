# research-identity Specification

## Purpose

Establishes a researcher identity for private research requests while retaining a separately isolated trusted local demonstration.

## Requirements

### Requirement: Validated researcher identity

Protected research REST requests SHALL require a valid externally issued access token with an accepted issuer, audience, asymmetric signature, permitted lifetime and required scope. An accepted identity SHALL be stable for the issuer and subject, independent of email or display name. No client-supplied owner value SHALL establish identity.

#### Scenario: Valid token
- **GIVEN** a token with the required claims and valid signature
- **WHEN** a researcher requests a protected research resource
- **THEN** the request is evaluated under the identity associated with that issuer and subject

#### Scenario: Invalid or unavailable verification
- **GIVEN** a missing, expired, wrong-audience, wrong-issuer, unsigned or unverified-key token
- **WHEN** a protected request is made
- **THEN** the request is denied before any private data is returned or work is accepted, including while key verification is unavailable

#### Scenario: Email change
- **GIVEN** a subject whose email has changed without changing issuer and subject
- **WHEN** the subject returns with a valid token
- **THEN** their identity remains the same and no other identity is rebound

### Requirement: Isolated browser and local sessions

Browser researcher sign-in SHALL use authorization code with PKCE and SHALL NOT persist access tokens in browser local storage, URLs or logs. The trusted-demo principal SHALL be available only on a loopback-bound local deployment; a public/deployed listener SHALL NOT accept it.

#### Scenario: Browser reauthentication
- **GIVEN** a browser session whose access token has expired
- **WHEN** the browser next requests protected research
- **THEN** it reauthenticates or the request is denied rather than falling back to anonymous access

#### Scenario: Public listener
- **GIVEN** trusted-demo mode is configured on a non-loopback or deployed listener
- **WHEN** the service starts or receives a research request
- **THEN** it does not serve requests as the trusted-demo principal
