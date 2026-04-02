location                     = "westeurope"
resource_group_name          = "rg-trading-stage"
log_analytics_workspace_name = "log-trading-stage"
acr_name                     = "acrtradingstage001"
aks_name                     = "aks-trading-stage"
aks_dns_prefix               = "aks-trading-stage"

# Pin here first during upgrade rehearsals, then promote to prod.
kubernetes_version              = null
node_resource_group             = "rg-trading-stage-nodes"
private_cluster_enabled         = false
api_server_authorized_ip_ranges = []
enable_azure_policy             = true
enable_oms_agent                = true
auto_upgrade_channel            = "none"
node_os_upgrade_channel         = "NodeImage"