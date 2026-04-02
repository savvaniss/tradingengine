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

CI plan artifact behavior:
- GitHub Actions and Azure DevOps run plan jobs for `dev`, `stage`, and `prod`.
- If ARM credentials are missing, plan steps are skipped and a skip marker artifact is published.
- With credentials configured, environment `tfplan` artifacts are published for review.

CI security gates:
- GitHub Actions runs `tflint` and `tfsec` for `dev`, `stage`, and `prod`.
- Azure DevOps runs a dedicated `Security` stage with `tflint` and `tfsec` for all environments.

Scheduled drift detection:
- GitHub Actions runs a nightly drift job for `dev`, `stage`, and `prod` (`03:17 UTC`) and publishes drift artifacts.
- Azure DevOps runs a nightly drift stage for `dev`, `stage`, and `prod` (`03:17 UTC`) and publishes drift artifacts.
- Drift is evaluated via `terraform plan -refresh-only -detailed-exitcode`.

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

## Environment tfvars Baseline

Each environment now defines an `*.auto.tfvars` baseline:
- `infra/terraform/environments/dev/dev.auto.tfvars`
- `infra/terraform/environments/stage/stage.auto.tfvars`
- `infra/terraform/environments/prod/prod.auto.tfvars`

Version pinning strategy:
1. Keep `kubernetes_version = null` by default for passive baseline initialization.
2. Pin version in `stage` first (for example `1.30.5`) and validate plan/apply.
3. Promote the same pin to `prod` during approved windows.

Production API hardening:
- Replace placeholder `api_server_authorized_ip_ranges` entries with real trusted CIDRs.
- Keep `private_cluster_enabled = true` in production unless emergency access policy requires temporary override.

Local plan command:
- `make terraform-plan`

Local security commands:
- `make terraform-lint`
- `make terraform-security`

Local drift command:
- `make terraform-drift`

## Module Strategy

Environment stacks under `infra/terraform/environments/*` call local wrapper modules.
Wrapper modules compose AVM modules and expose a stable interface to the application platform.
