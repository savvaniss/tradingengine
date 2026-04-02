# Quality Gates

## Purpose

This document defines merge and release gates for runtime safety, backtest determinism, and operational correctness.

## Merge Gates (Required)

1. Python test suites
- Unit, integration, and replay suites must pass.
- No test collection/import errors.

2. Contract validation
- Event schema validation must pass.
- OpenAPI contract must remain compatible with implemented endpoints.

3. Static quality checks
- Lint and formatting checks must pass where configured.
- Security checks must not introduce high-confidence secret leaks.

4. Terraform quality checks
- `fmt`, `validate`, linter, and security checks pass for changed IaC paths.

## Release Gates (Required)

1. Merge gates already green at release commit.
2. Replay determinism checks pass on representative historical datasets.
3. Async backtest operations verified:
- submit/list/status/cancel/export/metrics/cancel-all.
4. Recorder health and retention behavior validated.
5. Rollback plan validated in stage.

## Blocking Severity Policy

1. Block merge for any critical/high issue in execution, risk, control-plane, or contract paths.
2. Block release for medium issues in observability or operational controls if they affect incident response.
3. Low severity items may ship with explicit tracking issue and owner.

## Ownership

1. Runtime gates: platform/backend owners.
2. Contract gates: architecture/API owners.
3. IaC gates: platform/infra owners.
4. Security gates: security owner and code owner approval.

## Evidence Requirements

Every release candidate must provide:
1. CI links for required suites.
2. Contract diff summary.
3. Replay determinism result summary.
4. Rollback verification note.
