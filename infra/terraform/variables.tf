variable "deployment_mode" {
  description = "Infrastructure target mode: local_k3s (0-cost WSL2/Multipass) or vps_firewall."
  type        = string
  default     = "local_k3s"

  validation {
    condition     = contains(["local_k3s", "vps_firewall"], var.deployment_mode)
    error_message = "deployment_mode must be either 'local_k3s' or 'vps_firewall'."
  }
}

variable "namespace" {
  description = "Kubernetes namespace for AI DocFlow SME workloads."
  type        = string
  default     = "docflow"
}

variable "kubeconfig_path" {
  description = "Path to kubeconfig for local k3s or remote VPS cluster."
  type        = string
  default     = "~/.kube/config"
}

variable "vps_admin_cidr" {
  description = "Trusted admin CIDR allowed for SSH (port 22) in VPS firewall hardening."
  type        = string
  default     = "203.0.113.10/32"
}

variable "worker_max_replicas" {
  description = "Maximum OCR/AI worker replicas for HorizontalPodAutoscaler."
  type        = number
  default     = 4
}

variable "domain_name" {
  description = "Ingress hostname for DocFlow SME web and API traffic."
  type        = string
  default     = "docflow.local"
}
