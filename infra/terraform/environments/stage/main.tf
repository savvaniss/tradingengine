module "aks_platform" {
  source = "../../modules/aks_platform"

  location                        = var.location
  resource_group_name             = var.resource_group_name
  log_analytics_workspace_name    = var.log_analytics_workspace_name
  acr_name                        = var.acr_name
  aks_name                        = var.aks_name
  aks_dns_prefix                  = var.aks_dns_prefix
  kubernetes_version              = var.kubernetes_version
  node_resource_group             = var.node_resource_group
  private_cluster_enabled         = var.private_cluster_enabled
  api_server_authorized_ip_ranges = var.api_server_authorized_ip_ranges
  enable_azure_policy             = var.enable_azure_policy
  enable_oms_agent                = var.enable_oms_agent
  auto_upgrade_channel            = var.auto_upgrade_channel
  node_os_upgrade_channel         = var.node_os_upgrade_channel
}
