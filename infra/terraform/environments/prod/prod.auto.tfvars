location                     = "westeurope"
resource_group_name          = "rg-trading-prod"
log_analytics_workspace_name = "log-trading-prod"
acr_name                     = "acrtradingprod001"
aks_name                     = "aks-trading-prod"
aks_dns_prefix               = "aks-trading-prod"

# Pin to an approved AKS minor/patch for production change windows.
kubernetes_version      = null
node_resource_group     = "rg-trading-prod-nodes"
private_cluster_enabled = true

# Replace placeholders with trusted office/NAT CIDRs before apply.
api_server_authorized_ip_ranges = [
  "203.0.113.10/32",
  "198.51.100.20/32"
]

enable_azure_policy     = true
enable_oms_agent        = true
auto_upgrade_channel    = "none"
node_os_upgrade_channel = "NodeImage"