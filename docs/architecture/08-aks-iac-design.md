# AKS IaC Design

## Standards

- Terraform as single source of infrastructure truth.
- AVM modules preferred for Azure resources.
- Wrapper modules provide stable internal interfaces.

## Environment Layers

- `infra/terraform/environments/dev`
- `infra/terraform/environments/stage`
- `infra/terraform/environments/prod`

## Bootstrap Responsibilities

The bootstrap script provisions or assists with:
- resource groups
- remote state storage and container
- managed identities
- variable group setup contract
- service connection setup contract
- initial pipeline wiring contract

## State Strategy

- Remote state in Azure Storage.
- Segregated state keys per environment and stack.
- Strict locking and least-privilege access.

## Quality Gates

- format/validate checks
- static analysis checks
- policy checks
- plan drift checks on schedule
