#!/usr/bin/env bash
set -euo pipefail

: "${KOBA_STAGING_BASE_URL:?Set KOBA_STAGING_BASE_URL to the staging service origin}"

base="${KOBA_STAGING_BASE_URL%/}"
auth=()
if [[ -n "${KOBA_STAGING_TOKEN:-}" ]]; then
  auth=(-H "Authorization: Bearer ${KOBA_STAGING_TOKEN}")
fi

curl -fsS "${auth[@]}" "${base}/health" | python3 -c 'import json,sys; data=json.load(sys.stdin); assert data.get("ok") is True, data; print("health ok", data.get("tick"))'
curl -fsS "${base}/panel" | grep -q "GENESIS" || { echo "panel did not render" >&2; exit 1; }

if [[ -n "${KOBA_STAGING_TOKEN:-}" ]]; then
  curl -fsS "${auth[@]}" "${base}/v1/actions" | python3 -c 'import json,sys; data=json.load(sys.stdin); assert "actions" in data, data; print("action ledger reachable")'
fi

echo "staging service smoke passed"
