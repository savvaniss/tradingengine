variable "location" {
  type    = string
  default = "westeurope"
}

variable "resource_group_name" {
  type    = string
  default = "rg-trading-stage"
}

variable "log_analytics_workspace_name" {
  type    = string
  default = "log-trading-stage"
}

variable "acr_name" {
  type    = string
  default = "acrtradingstage001"
}

variable "aks_name" {
  type    = string
  default = "aks-trading-stage"
}

variable "aks_dns_prefix" {
  type    = string
  default = "aks-trading-stage"
}

variable "kubernetes_version" {
  type    = string
  default = null
}

variable "node_resource_group" {
  type    = string
  default = "rg-trading-stage-nodes"
}

variable "private_cluster_enabled" {
  type    = bool
  default = false
}

variable "api_server_authorized_ip_ranges" {
  type    = list(string)
  default = []
}

variable "enable_azure_policy" {
  type    = bool
  default = true
}

variable "enable_oms_agent" {
  type    = bool
  default = true
}

variable "auto_upgrade_channel" {
  type    = string
  default = "none"
}

variable "node_os_upgrade_channel" {
  type    = string
  default = "NodeImage"
}
