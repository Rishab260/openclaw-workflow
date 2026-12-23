#!/usr/bin/env bash
# Launch loopback-only SearXNG container for OpenClaw web_search grounding.
set -euo pipefail

CFG_DIR="${HOME}/.openclaw/services/searxng"
mkdir -p "$CFG_DIR"
if [[ ! -f "$CFG_DIR/settings.yml" ]]; then
  SECRET_KEY="$(openssl rand -hex 32)"
  cat > "$CFG_DIR/settings.yml" <<EOF
use_default_settings: true
server:
  secret_key: "${SECRET_KEY}"
  limiter: false
  image_proxy: false
search:
  safe_search: 1
  formats:
    - html
    - json
EOF
  chmod 600 "$CFG_DIR/settings.yml"
fi

docker rm -f openclaw-searxng >/dev/null 2>&1 || true
docker run -d \
  --name openclaw-searxng \
  --restart unless-stopped \
  -p 127.0.0.1:8888:8080 \
  -v "$CFG_DIR/settings.yml:/etc/searxng/settings.yml:ro" \
  -e SEARXNG_BASE_URL="http://127.0.0.1:8888/" \
  searxng/searxng:latest
