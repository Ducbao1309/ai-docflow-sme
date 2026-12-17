locals {
  public_ports           = [22, 80, 443]
  blocked_internal_ports = [5432, 5435, 6379, 9000, 9001]
}

# Method B: Zero-cost Kubernetes namespace, resource quota, and internal DB isolation on local k3s.
resource "kubernetes_namespace_v1" "docflow" {
  count = var.deployment_mode == "local_k3s" ? 1 : 0

  metadata {
    name = var.namespace
    labels = {
      "app.kubernetes.io/part-of" = "ai-docflow-sme"
      "managed-by"                = "terraform"
    }
  }
}

resource "kubernetes_resource_quota_v1" "docflow_quota" {
  count = var.deployment_mode == "local_k3s" ? 1 : 0

  metadata {
    name      = "docflow-compute-quota"
    namespace = kubernetes_namespace_v1.docflow[0].metadata[0].name
  }

  spec {
    hard = {
      "requests.cpu"    = "2"
      "requests.memory" = "3Gi"
      "limits.cpu"      = "6"
      "limits.memory"   = "6Gi"
      "pods"            = "16"
    }
  }
}

resource "kubernetes_network_policy_v1" "isolate_stateful_ports" {
  count = var.deployment_mode == "local_k3s" ? 1 : 0

  metadata {
    name      = "isolate-postgres-redis-minio"
    namespace = kubernetes_namespace_v1.docflow[0].metadata[0].name
  }

  spec {
    pod_selector {
      match_expressions {
        key      = "tier"
        operator = "In"
        values   = ["database", "cache", "storage"]
      }
    }

    policy_types = ["Ingress"]

    ingress {
      from {
        pod_selector {
          match_expressions {
            key      = "tier"
            operator = "In"
            values   = ["backend", "worker"]
          }
        }
      }

      ports {
        protocol = "TCP"
        port     = 5432
      }
      ports {
        protocol = "TCP"
        port     = 6379
      }
      ports {
        protocol = "TCP"
        port     = 9000
      }
    }
  }
}

# Method A/B: Render hardened UFW + k3s bootstrap script locking DB/Redis/MinIO internal ports.
resource "local_file" "vps_hardening_plan" {
  filename = "${path.module}/.generated-firewall-policy.json"
  content = jsonencode({
    deployment_mode        = var.deployment_mode
    domain_name            = var.domain_name
    ssh_allowed_cidr       = var.vps_admin_cidr
    public_allowed_ports   = local.public_ports
    blocked_internal_ports = local.blocked_internal_ports
    worker_max_replicas    = var.worker_max_replicas
  })
}
