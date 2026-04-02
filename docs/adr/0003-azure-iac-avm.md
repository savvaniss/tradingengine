# ADR 0003: Azure IaC with AVM

## Status
Accepted

## Context
Infrastructure must be codified, consistent, and AKS-ready.

## Decision
Use Terraform with Azure Verified Modules (AVM) and wrapper modules per platform domain.

## Consequences
- Faster standardization and security alignment.
- Module interface changes must be tracked and validated.
