## Purpose

Provide backend and web runtime images from verified source revisions for downstream deployment.

## ADDED Requirements

### Requirement: Publish verified main revisions

CI SHALL publish backend and web runtime images to GHCR only for pushes to main after all seven existing checks succeed. Pull requests and failed or canceled checks SHALL NOT publish images.

#### Scenario: Successful main push

- **GIVEN** a push to main whose seven existing CI checks succeed
- **WHEN** publication runs
- **THEN** GHCR receives both runtime images tagged `sha-<full-commit>` and `latest`

#### Scenario: Publication is ineligible

- **GIVEN** a pull request, or a main push with a failed or canceled prerequisite check
- **WHEN** CI evaluates publication
- **THEN** no image is published

### Requirement: Bounded publication and failure reporting

Each image publication SHALL have a 30-minute limit and report build, authentication, or push failures as failures. Publication SHALL stop for the affected image at the failing operation; already published tags are not rolled back. Only the publishing jobs SHALL receive package write access.

#### Scenario: Build or authentication fails

- **GIVEN** an eligible revision whose image build or registry authentication fails
- **WHEN** publication runs
- **THEN** that image job fails without pushing its tags

#### Scenario: Revision push fails

- **GIVEN** an eligible revision whose commit tag push fails
- **WHEN** publication runs
- **THEN** that image job fails without pushing its latest tag
