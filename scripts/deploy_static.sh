#!/usr/bin/env bash
# Build and deploy the read-only online demo to Cloudflare.
# Needs the API running locally (./demo.sh or uvicorn) and `wrangler login`.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python -m scripts.export_static
npm --prefix web run build:static
cp -R site/. web/dist-static/
npx -y wrangler@latest deploy
