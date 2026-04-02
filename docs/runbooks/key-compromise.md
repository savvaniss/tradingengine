# Runbook: Credential or Key Compromise

## Trigger

- Suspected secret leakage or unauthorized action.

## Actions

1. Trigger emergency stop globally.
2. Revoke/rotate compromised credentials immediately.
3. Disable affected service connections.
4. Reissue managed identity role assignments if needed.
5. Export audit scope for incident response.

## Post-Incident

- Force secrets rotation for adjacent systems.
- Run blast radius assessment.
- Create remediation tickets and policy updates.
