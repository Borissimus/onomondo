#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  euiccs.sh --base-url <URL> --api-key-file <PATH> [--limit <VALUE>] [--next-page <CURSOR>]
EOF
}

BASE_URL=""
API_KEY_FILE=""
LIMIT=""
NEXT_PAGE=""

while (($#)); do
  case "$1" in
    --base-url)
      BASE_URL=${2:?"missing value for --base-url"}
      shift 2
      ;;
    --api-key-file)
      API_KEY_FILE=${2:?"missing value for --api-key-file"}
      shift 2
      ;;
    --limit)
      LIMIT=${2:?"missing value for --limit"}
      shift 2
      ;;
    --next-page)
      NEXT_PAGE=${2:?"missing value for --next-page"}
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 2
      ;;
  esac
done

if [[ -z "$BASE_URL" || -z "$API_KEY_FILE" ]]; then
  usage
  exit 2
fi

if [[ ! -r "$API_KEY_FILE" ]]; then
  echo "API key file is not readable: $API_KEY_FILE" >&2
  exit 1
fi

API_KEY=$(tr -d '\r\n' < "$API_KEY_FILE")
if [[ -z "$API_KEY" ]]; then
  echo "API key file is empty: $API_KEY_FILE" >&2
  exit 1
fi

QUERY=()
if [[ -n "$LIMIT" ]]; then
  QUERY+=(--data-urlencode "limit=$LIMIT")
fi
if [[ -n "$NEXT_PAGE" ]]; then
  QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
fi

curl \
  --silent \
  --show-error \
  --fail-with-body \
  --get \
  --header "Authorization: Bearer $API_KEY" \
  --header "Accept: application/json" \
  "${QUERY[@]}" \
  "${BASE_URL%/}/euicc" |
  jq
