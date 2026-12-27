#!/usr/bin/env bash
# One-time setup of the always-on backend server (Ubuntu 22.04/24.04, x86 or ARM).
# Run on the server:  bash deploy/server-setup.sh
# Installs Docker, opens port 8000, writes .env with a random DB password, starts
# db + redis + backend. Safe to re-run: an existing .env is kept.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Installing Docker"
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

echo "==> Opening port 8000 in the server firewall"
# Oracle Cloud Ubuntu images block everything except SSH with iptables.
if sudo iptables -L INPUT -n | grep -q "REJECT"; then
  sudo iptables -C INPUT -p tcp --dport 8000 -j ACCEPT 2>/dev/null ||
    sudo iptables -I INPUT 5 -p tcp -m state --state NEW --dport 8000 -j ACCEPT
  if command -v netfilter-persistent >/dev/null 2>&1; then sudo netfilter-persistent save; fi
fi
if command -v ufw >/dev/null 2>&1 && sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow 8000/tcp
fi

if [ ! -f .env ]; then
  echo "==> Writing .env (random database password)"
  pw="$(openssl rand -hex 24)"
  sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=${pw}/" \
      -e "s#^DATABASE_URL=.*#DATABASE_URL=postgresql+asyncpg://arb:${pw}@127.0.0.1:5432/arb#" \
      -e "s/^ENVIRONMENT=.*/ENVIRONMENT=production/" \
      .env.example > .env
  chmod 600 .env
fi

echo "==> Building and starting db, redis and backend"
sudo docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

echo "==> Waiting for the backend"
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/health/live >/dev/null 2>&1; then
    ip="$(curl -fsS https://api.ipify.org || echo '<server-ip>')"
    echo
    echo "Backend is up. In Netlify set:  BACKEND_ORIGIN=http://${ip}:8000"
    echo "Check from your laptop:        http://${ip}:8000/health/ready"
    exit 0
  fi
  sleep 5
done
echo "Backend did not become healthy; see: sudo docker compose logs backend" >&2
exit 1
