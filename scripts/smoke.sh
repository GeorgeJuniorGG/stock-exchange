#!/usr/bin/env bash
# Manual end-to-end smoke test against the running container stack.
# Submits an ASK, then a crossing BID, and prints the resulting fill.
set -euo pipefail

BASE="${BASE_URL:-http://localhost:8000}"
FF=$(date -u -d '+1 year' +%Y-%m-%dT%H:%M:%SZ)

echo "health: $(curl -s "$BASE/health")"

ask=$(curl -s -X POST "$BASE/orders" -H 'content-type: application/json' \
  -d "{\"broker_id\":\"A\",\"owner_document\":\"doc-a\",\"side\":\"ASK\",\"symbol\":\"AAPL\",\"price\":\"10.00\",\"quantity\":1000,\"expires_at\":\"$FF\"}")
echo "ask:  $ask"

bid=$(curl -s -X POST "$BASE/orders" -H 'content-type: application/json' \
  -d "{\"broker_id\":\"B\",\"owner_document\":\"doc-b\",\"side\":\"BID\",\"symbol\":\"AAPL\",\"price\":\"20.00\",\"quantity\":1000,\"expires_at\":\"$FF\"}")
echo "bid:  $bid"

bid_id=$(echo "$bid" | python3 -c 'import sys,json;print(json.load(sys.stdin)["order_id"])')
echo "--- bid status ---"
curl -s "$BASE/orders/$bid_id"
echo
