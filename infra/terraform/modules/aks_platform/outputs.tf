output "resource_group_name" {
  value = module.resource_group.name
}

output "aks_name" {
  value = module.aks.name
}

output "acr_id" {
  value = module.acr.resource_id
}
