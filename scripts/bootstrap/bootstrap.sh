#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=false
SUBSCRIPTION_ID=""
LOCATION="westeurope"
PLATFORM_RG="rg-trading-platform"
STATE_STORAGE_ACCOUNT="sttradingtf001"
STATE_CONTAINER="tfstate"
AZDO_ORG_URL=""
AZDO_PROJECT=""
VARIABLE_GROUP_PREFIX="trading"
BOOTSTRAP_OUTPUT_DIR="scripts/bootstrap/out"

usage() {
  cat <<EOF
Usage: $0 [options]

Options:
  --dry-run                       Print actions without executing
  --subscription-id <id>          Azure subscription id (required)
  --location <region>             Azure region (default: westeurope)
  --platform-rg <name>            Platform resource group (default: rg-trading-platform)
  --state-storage-account <name>  Terraform state storage account name
  --state-container <name>        Terraform state container (default: tfstate)
  --azdo-org-url <url>            Azure DevOps organization URL
  --azdo-project <name>           Azure DevOps project name
  --variable-group-prefix <name>  Variable group prefix (default: trading)
  --bootstrap-output-dir <dir>    Output directory for generated artifacts
EOF
}

run_cmd() {
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "[dry-run] $*"
  else
    eval "$*"
  fi
}

require_tool() {
  local tool_name="$1"
  if ! command -v "$tool_name" >/dev/null 2>&1; then
    echo "Required tool not found: $tool_name"
    exit 1
  fi
}

run_azdo_cmd() {
  if [[ -z "$AZDO_ORG_URL" || -z "$AZDO_PROJECT" ]]; then
    return 0
  fi

  run_cmd "az devops configure --defaults organization=$AZDO_ORG_URL project=$AZDO_PROJECT"
  run_cmd "$*"
}

create_variable_group_if_missing() {
  local group_name="$1"
  local existing

  if [[ "$DRY_RUN" == "true" ]]; then
    echo "[dry-run] check/create variable group $group_name"
    return 0
  fi

  existing=$(az pipelines variable-group list --query "[?name=='$group_name'].id | [0]" -o tsv 2>/dev/null || true)
  if [[ -z "$existing" ]]; then
    az pipelines variable-group create --name "$group_name" --variables ENV="$group_name" >/dev/null
    echo "Created variable group: $group_name"
  else
    echo "Variable group already exists: $group_name"
  fi
}

render_service_connection_manifest() {
  local identity_client_id="$1"
  local output_file="$BOOTSTRAP_OUTPUT_DIR/service-connection-azurerm.json"

  mkdir -p "$BOOTSTRAP_OUTPUT_DIR"
  cat > "$output_file" <<EOF
{
  "name": "sc-${VARIABLE_GROUP_PREFIX}-azurerm",
  "type": "azurerm",
  "authorization": {
    "parameters": {
      "tenantid": "<TENANT_ID>",
      "serviceprincipalid": "$identity_client_id"
    },
    "scheme": "WorkloadIdentityFederation"
  },
  "data": {
    "subscriptionId": "$SUBSCRIPTION_ID",
    "subscriptionName": "<SUBSCRIPTION_NAME>",
    "environment": "AzureCloud",
    "scopeLevel": "Subscription"
  }
}
EOF
  echo "Generated service connection manifest: $output_file"
}

create_state_key_placeholders() {
  local account_key
  if [[ "$DRY_RUN" == "true" ]]; then
    echo "[dry-run] create tfstate placeholders for dev/stage/prod"
    return 0
  fi

  account_key=$(az storage account keys list --resource-group "$PLATFORM_RG" --account-name "$STATE_STORAGE_ACCOUNT" --query "[0].value" -o tsv)
  for env in dev stage prod; do
    az storage blob upload \
      --account-name "$STATE_STORAGE_ACCOUNT" \
      --account-key "$account_key" \
      --container-name "$STATE_CONTAINER" \
      --name "tradingengine/$env/.keep" \
      --type block \
      --overwrite \
      --file /dev/null >/dev/null
  done
  echo "Terraform state placeholders created"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    --subscription-id)
      SUBSCRIPTION_ID="$2"
      shift 2
      ;;
    --location)
      LOCATION="$2"
      shift 2
      ;;
    --platform-rg)
      PLATFORM_RG="$2"
      shift 2
      ;;
    --state-storage-account)
      STATE_STORAGE_ACCOUNT="$2"
      shift 2
      ;;
    --state-container)
      STATE_CONTAINER="$2"
      shift 2
      ;;
    --azdo-org-url)
      AZDO_ORG_URL="$2"
      shift 2
      ;;
    --azdo-project)
      AZDO_PROJECT="$2"
      shift 2
      ;;
    --variable-group-prefix)
      VARIABLE_GROUP_PREFIX="$2"
      shift 2
      ;;
    --bootstrap-output-dir)
      BOOTSTRAP_OUTPUT_DIR="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1"
      usage
      exit 1
      ;;
  esac
done

if [[ -z "$SUBSCRIPTION_ID" ]]; then
  echo "--subscription-id is required"
  exit 1
fi

require_tool az

echo "Bootstrap starting (dry-run=$DRY_RUN)"
run_cmd "az account set --subscription $SUBSCRIPTION_ID"
run_cmd "az group create --name $PLATFORM_RG --location $LOCATION"

run_cmd "az storage account create --name $STATE_STORAGE_ACCOUNT --resource-group $PLATFORM_RG --location $LOCATION --sku Standard_LRS --kind StorageV2"
run_cmd "az storage container create --name $STATE_CONTAINER --account-name $STATE_STORAGE_ACCOUNT"
create_state_key_placeholders

# Managed identity placeholders for workload and CI/CD identity.
run_cmd "az identity create --resource-group $PLATFORM_RG --name mi-trading-platform"
run_cmd "az identity create --resource-group $PLATFORM_RG --name mi-trading-cicd"

if [[ "$DRY_RUN" == "true" ]]; then
  MI_CICD_CLIENT_ID="00000000-0000-0000-0000-000000000000"
else
  MI_CICD_CLIENT_ID=$(az identity show --resource-group "$PLATFORM_RG" --name "mi-trading-cicd" --query clientId -o tsv)
fi

if [[ -n "$AZDO_ORG_URL" || -n "$AZDO_PROJECT" ]]; then
  if [[ -z "$AZDO_ORG_URL" || -z "$AZDO_PROJECT" ]]; then
    echo "Both --azdo-org-url and --azdo-project are required to enable Azure DevOps automation"
    exit 1
  fi
  run_azdo_cmd "az extension add --name azure-devops --only-show-errors || true"
  create_variable_group_if_missing "${VARIABLE_GROUP_PREFIX}-dev"
  create_variable_group_if_missing "${VARIABLE_GROUP_PREFIX}-stage"
  create_variable_group_if_missing "${VARIABLE_GROUP_PREFIX}-prod"
  run_azdo_cmd "az pipelines create --name ${VARIABLE_GROUP_PREFIX}-terraform --repository . --branch develop --yml-path .azuredevops/pipelines/terraform.yml --skip-first-run true || true"
fi

render_service_connection_manifest "$MI_CICD_CLIENT_ID"

cat <<EOF

Bootstrap completed.

If Azure DevOps inputs were provided, variable groups and pipeline scaffolding were processed.
Next required action:
1. Use generated service connection manifest under $BOOTSTRAP_OUTPUT_DIR and finalize workload identity federation.
2. Grant role assignments for Terraform state and target subscriptions.
3. Configure environment approvals in Azure DevOps.
4. Review and update environment tfvars under infra/terraform/environments/*/*.auto.tfvars.
5. Replace production placeholder API CIDRs before running terraform plan/apply.

The script is idempotent and safe to rerun.
EOF
