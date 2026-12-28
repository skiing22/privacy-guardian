#!/usr/bin/env bash
# First deploy on a new Ubuntu 24.04 VM (docs/runbooks/deploy.md, sections 1 to 3).
# Run from the repo folder:  sudo bash scripts/server-setup.sh
# Asks for the settings, makes the four keys here on the server, builds and starts the app.
# Safe to run again: it never replaces an existing .env, because new keys would make the
# stored files unreadable.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
DC=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

say() { printf '\n== %s\n' "$*"; }
die() { printf 'Stopped: %s\n' "$*" >&2; exit 1; }
ask() { # name, question, pattern, default
  local v
  while true; do
    read -rp "$2${4:+ [$4]}: " v
    v=${v:-${4:-}}
    [[ $v =~ $3 ]] && break
    echo "  That does not look right. Try again."
  done
  printf -v "$1" '%s' "$v"
}
ask_hidden() { # name, question, pattern, hint
  local v
  while true; do
    read -rsp "$2 (typing stays hidden): " v; echo
    [[ $v =~ $3 ]] && break
    echo "  $4"
  done
  printf -v "$1" '%s' "$v"
}

[ "$(id -u)" = 0 ] || die "run it with sudo"
[ -f docker-compose.prod.yml ] || die "run it from the privacy-guardian folder"

say "Installing Docker (skipped if it is already here)"
if ! docker compose version >/dev/null 2>&1; then
  apt-get update -q
  apt-get install -yq docker.io docker-compose-v2 docker-buildx
fi

# The build needs more memory than the running app; swap stops a small VM from failing.
if [ "$(awk '/MemTotal/{print $2}' /proc/meminfo)" -lt 3700000 ] && [ -z "$(swapon --noheadings)" ]; then
  say "Adding 2 GB of swap"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

mkdir -p backups .secrets
chown 10001:10001 backups

if [ -f .env ]; then
  say "Keeping the existing .env"
else
  say "Settings"
  ask DOMAIN "Web address, without https://" '^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
  ask ADMIN_EMAIL "Your admin email" '^[^[:space:]@\047]+@[^[:space:]@\047]+\.[^[:space:]@\047]+$'
  ask_hidden ADMIN_PASSWORD "Admin password" "^[^']{12,128}\$" "Use 12 to 128 characters, without a single quote."
  ask MODEL_REPO "Hugging Face model repo" '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$' "bohr2222/privacy-guardian-ner"
  ask MODEL_REVISION "Model commit (40 characters)" '^[0-9a-f]{40}$'
  ask MODEL_SHA256 "Model SHA256 (64 characters)" '^[0-9a-f]{64}$'
  ask DEMO "Let visitors try the demo without an account? yes or no" '^(yes|no)$' "yes"
  ask_hidden HF_TOKEN "Hugging Face read token" '^hf_[A-Za-z0-9]+$' "It starts with hf_."
  printf '%s' "$HF_TOKEN" > .secrets/hf_token
  key() { python3 -c 'import secrets; print(secrets.token_hex(32))'; }
  {
    echo "DOMAIN=$DOMAIN"
    echo "DEMO_ENABLED=$([ "$DEMO" = yes ] && echo true || echo false)"
    for k in TOKEN AUDIT VAULT STORAGE; do echo "PG_${k}_KEY=$(key)"; done
    echo "MODEL_SOURCE=hf"
    echo "MODEL_REPO=$MODEL_REPO"
    echo "MODEL_REVISION=$MODEL_REVISION"
    echo "MODEL_SHA256=$MODEL_SHA256"
    echo "ADMIN_EMAIL='$ADMIN_EMAIL'"
    echo "ADMIN_PASSWORD='$ADMIN_PASSWORD'"
  } > .env
fi

say "Building the app (10 to 20 minutes the first time)"
"${DC[@]}" build
say "Starting it and waiting for the model"
"${DC[@]}" up -d --wait --wait-timeout 300

if grep -q '^ADMIN_' .env; then
  say "Admin account made. Removing the password from .env"
  sed -i '/^ADMIN_/d' .env
  "${DC[@]}" up -d --wait --wait-timeout 300
fi

DOMAIN=$(sed -n 's/^DOMAIN=//p' .env)
say "Done: https://$DOMAIN"
echo "The first visit can take a minute while the HTTPS certificate is made."
echo "Now save the four PG_ keys in a password manager. To see them:  sudo cat .env"
echo "Do not paste them into a chat. Without them, backups cannot be read."
