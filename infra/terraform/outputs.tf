output "deployment_mode" {
  description = "Active Terraform provisioning mode (local_k3s or vps_firewall)."
  value       = var.deployment_mode
}

output "kubernetes_namespace" {
  description = "Target Kubernetes namespace."
  value       = var.namespace
}

output "public_allowed_ports" {
  description = "Only ports exposed publicly via VPS firewall / Ingress."
  value       = local.public_ports
}

output "blocked_internal_ports" {
  description = "Stateful service ports strictly blocked from public access."
  value       = local.blocked_internal_ports
}

output "next_steps" {
  description = "Follow-up kubectl apply command after Terraform creates namespace & policies."
  value       = "kubectl apply -f ../k3s/"
}
