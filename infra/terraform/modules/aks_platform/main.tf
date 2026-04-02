module "resource_group" {
  source  = "Azure/avm-res-resources-resourcegroup/azurerm"
  version = "~> 0.2"

  name     = var.resource_group_name
  location = var.location
}

module "log_analytics" {
  source  = "Azure/avm-res-operationalinsights-workspace/azurerm"
  version = "~> 0.2"

  name                = var.log_analytics_workspace_name
  location            = var.location
  resource_group_name = module.resource_group.name
}

module "acr" {
  source  = "Azure/avm-res-containerregistry-registry/azurerm"
  version = "~> 0.2"

  name                = var.acr_name
  location            = var.location
  resource_group_name = module.resource_group.name
  sku                 = "Premium"
  admin_enabled       = false
}

module "aks" {
  source  = "Azure/avm-res-containerservice-managedcluster/azurerm"
  version = "~> 0.2"

  name               = var.aks_name
  location           = var.location
  parent_id          = module.resource_group.resource_id
  dns_prefix         = var.aks_dns_prefix
  kubernetes_version = var.kubernetes_version
  node_resource_group = var.node_resource_group

  api_server_access_profile = var.private_cluster_enabled || length(var.api_server_authorized_ip_ranges) > 0 ? {
    enable_private_cluster = var.private_cluster_enabled
    authorized_ip_ranges   = length(var.api_server_authorized_ip_ranges) > 0 ? var.api_server_authorized_ip_ranges : null
  } : null

  addon_profile_azure_policy = {
    enabled = var.enable_azure_policy
  }

  addon_profile_oms_agent = {
    enabled = var.enable_oms_agent
    config = var.enable_oms_agent ? {
      log_analytics_workspace_resource_id = module.log_analytics.resource_id
    } : null
  }

  auto_upgrade_profile = {
    upgrade_channel         = var.auto_upgrade_channel
    node_os_upgrade_channel = var.node_os_upgrade_channel
  }

  depends_on = [module.log_analytics]
}
