# AKS IaC and Bootstrap Contract

## Principles

- Terraform-only infrastructure definitions
- Azure Verified Modules (AVM) as the default module source
- Idempotent bootstrap for prerequisites
- Environment parity (`dev`, `stage`, `prod`)
- Quality gates before apply

## Bootstrap Scope

The bootstrap script in `scripts/bootstrap/bootstrap.sh` provisions:
- Platform resource group
- Terraform remote state storage account + container
- Terraform state folder placeholders for `dev`, `stage`, and `prod`
- Managed identities for platform and CI/CD

If Azure DevOps inputs are provided (`--azdo-org-url`, `--azdo-project`), it also automates:
- Variable group creation for `dev`, `stage`, and `prod`
- Pipeline scaffold creation for Terraform validation

It generates a service connection manifest artifact to finalize workload identity federation and standardizes the remaining integration steps:
- Service connection finalization
- Environment approvals
- Role assignments

## Script Usage

```bash
./scripts/bootstrap/bootstrap.sh \
	--subscription-id <subscription-id> \
	--azdo-org-url https://dev.azure.com/<org> \
	--azdo-project <project> \
	--variable-group-prefix trading \
	--location westeurope
```

## Quality Gates

Required in CI before plan/apply:
- `terraform fmt -check -recursive`
- `terraform validate`
- `tflint`
- `tfsec` or `checkov`
- drift detection in scheduled pipeline

## Provider Baseline

- Environments are pinned to `hashicorp/azurerm ~> 4.46` for AVM compatibility.
- Run `terraform init -backend=false` after upgrading module versions to refresh constraints.

## AKS Baseline Controls

Environment stacks expose and wire the following AKS controls through `infra/terraform/modules/aks_platform`:
- `kubernetes_version`
- `node_resource_group`
- `private_cluster_enabled`
- `api_server_authorized_ip_ranges`
- `enable_azure_policy`
- `enable_oms_agent`
- `auto_upgrade_channel`
- `node_os_upgrade_channel`

Recommended baseline:
- `prod`: private cluster enabled
- `dev`/`stage`: public API with optional authorized IP ranges during migration

## Module Strategy

Environment stacks under `infra/terraform/environments/*` call local wrapper modules.
Wrapper modules compose AVM modules and expose a stable interface to the application platform.
