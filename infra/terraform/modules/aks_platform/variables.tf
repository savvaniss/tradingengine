variable "location" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "log_analytics_workspace_name" {
  type = string
}

variable "acr_name" {
  type = string
}

variable "aks_name" {
  type = string
}

variable "aks_dns_prefix" {
  type = string
}

variable "kubernetes_version" {
  type    = string
  default = null
}

variable "node_resource_group" {
  type    = string
  default = null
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
