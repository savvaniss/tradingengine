# Incident Severity and Escalation Matrix

## Severity Levels

## SEV-1

Criteria:
- Active uncontrolled risk exposure.
- Execution integrity compromised across production symbols.
- Control plane unavailable with no safe fallback.

Targets:
- Acknowledge in 5 minutes.
- Mitigation started in 10 minutes.
- Executive notification in 15 minutes.

Mandatory actions:
1. Trigger emergency stop.
2. Freeze affected strategies.
3. Assign incident commander and communications lead.
4. Start incident timeline and evidence capture.

## SEV-2

Criteria:
- High operational impact with controlled risk.
- Partial outage in exchange connectivity, recorder ingestion, or reconciliation.
- Backtest operations impaired for operators.

Targets:
- Acknowledge in 10 minutes.
- Mitigation started in 20 minutes.

Mandatory actions:
1. Pause affected strategy groups or symbol subsets.
2. Apply relevant runbook mitigation steps.
3. Escalate to platform owner if unresolved in 30 minutes.

## SEV-3

Criteria:
- Degraded service without immediate trading risk.
- Non-critical API or dashboard malfunction.

Targets:
- Acknowledge in 30 minutes.
- Mitigation started in 60 minutes.

Mandatory actions:
1. Log issue and assign owner.
2. Apply workaround and monitor for escalation.

## Escalation Roles

1. Incident Commander
- Owns decision flow and mitigation sequencing.
- Confirms rollback versus forward-fix decisions.

2. Trading Operations Lead
- Owns strategy pause/resume, emergency stop verification, and market exposure updates.

3. Platform Lead
- Owns control-plane, worker, and deployment remediation.

4. Security Lead
- Required for key compromise or suspicious access events.

## Escalation Flow

1. Detect and classify severity.
2. Open incident channel and assign incident commander.
3. Link primary runbook and start timeline.
4. Execute mitigation actions and confirm state transitions.
5. Communicate operator impact every 15 minutes for SEV-1/SEV-2.
6. Declare stabilized state and start post-incident review within 24 hours.

## Recovery Exit Criteria

1. Emergency controls are in intended state.
2. Telemetry freshness and health probes are green.
3. Reconciliation checks pass for affected symbols.
4. No unresolved critical alerts for a sustained observation window.
