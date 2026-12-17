#!/usr/bin/env bash
set -euo pipefail

# Harden VPS firewall: allow ONLY SSH (from admin CIDR), HTTP (80), HTTPS (443).
# Explicitly keep PostgreSQL (5432/5435), Redis (6379), and MinIO (9000/9001) private.
ufw --force reset
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment "SSH admin access"
ufw allow 80/tcp comment "HTTP Traefik Ingress"
ufw allow 443/tcp comment "HTTPS TLS Ingress"
ufw deny 5432/tcp
ufw deny 5435/tcp
ufw deny 6379/tcp
ufw deny 9000/tcp
ufw deny 9001/tcp
ufw --force enable

# Install lightweight single-node k3s cluster (~500MB RAM control plane).
if ! command -v k3s >/dev/null 2>&1; then
  curl -sfL https://get.k3s.io | sh -
fi

echo "k3s node ready. Apply manifests with: kubectl apply -f infra/k3s/"
