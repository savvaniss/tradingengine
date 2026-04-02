# Security Model

## Identity and Access

- Managed identity for workloads.
- Managed identity/service principal for CI pipelines.
- Role-based access for human operators.
- Principle of least privilege everywhere.

## Secret Management

- Secrets stored in Azure Key Vault.
- No plaintext secrets in repository.
- Short-lived credentials preferred for automation.

## Application Security Controls

- Input validation on all APIs.
- AuthN/AuthZ on privileged actions.
- Audit logs for all state-changing operations.
- Rate limiting and abuse controls.

## Supply Chain Security

- Immutable image tags by commit SHA.
- SBOM generation and storage.
- Dependency vulnerability scanning.
- Signed release artifacts.
