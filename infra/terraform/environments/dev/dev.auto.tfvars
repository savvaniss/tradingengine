location                     = "westeurope"
resource_group_name          = "rg-trading-dev"
log_analytics_workspace_name = "log-trading-dev"
acr_name                     = "acrtradingdev001"
aks_name                     = "aks-trading-dev"
aks_dns_prefix               = "aks-trading-dev"

# Set to a concrete AKS version during controlled upgrades, e.g. "1.30.5".
kubernetes_version              = null
node_resource_group             = "rg-trading-dev-nodes"
private_cluster_enabled         = false
api_server_authorized_ip_ranges = []
enable_azure_policy             = true
enable_oms_agent                = true
auto_upgrade_channel            = "none"
node_os_upgrade_channel         = "NodeImage"