# Go-Live Readiness Checklist

## Objective

Validate operational readiness before enabling production trading.

## Pre-Launch Technical Gates

1. All mandatory CI gates are green.
2. Contract validation and replay determinism checks are green.
3. Control-plane health, telemetry, and backtest job APIs are verified.
4. Recorder ingestion health is green with acceptable staleness.
5. Retention and compaction policies are configured and tested.

## Operational Preparedness

1. On-call roster and backup coverage confirmed.
2. Incident severity matrix and escalation contacts are current.
3. Required runbooks are reviewed by operators.
4. Incident logging template is available.

## Safety Controls Validation

1. Strategy pause/resume tested in stage.
2. Emergency stop tested in stage and recovery path validated.
3. Reconciliation worker verified against staged mismatch scenario.
4. Stuck-order workflow dry run completed.

## Deployment and Rollback

1. Candidate release deployed to stage with no critical alerts.
2. Rollback to previous release tested in stage.
3. Data persistence paths validated across restart.
4. Observability dashboards and alert routing validated.

## Launch Decision

1. Incident commander for launch window assigned.
2. Trading operations lead approves exposure limits.
3. Platform lead signs off runtime and deployment health.
4. Security lead signs off key management and access posture.

## Post-Launch Verification

1. Monitor first hour for latency, errors, and queue depth.
2. Confirm no abnormal risk breach events.
3. Confirm telemetry and recorder freshness SLOs.
4. Record launch summary and any follow-up actions.
