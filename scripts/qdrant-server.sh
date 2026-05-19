#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${QDRANT_ENV_FILE:-$ROOT_DIR/.local/qdrant.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  echo "Copy .local.example/qdrant.env to .local/qdrant.env or create the private .local symlink." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

mkdir -p "${QDRANT_STORAGE_DIR:-/opt/qdrant-server/storage}"
mkdir -p "${QDRANT_SNAPSHOTS_DIR:-/opt/qdrant-server/snapshots}"

cd "$ROOT_DIR"
exec docker compose --env-file "$ENV_FILE" -f docker-compose.yml "$@"
