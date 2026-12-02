#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  operations.sh rest --base-url <URL> --api-key-file <PATH> [--limit <1-100>] [--next-page <UUID>]
  operations.sh work --base-url <URL> --api-key-file <PATH> [--limit <1-100>] [--next-page <UUID>]

Both operations are read-only. /rest lists stored orders across all facilities;
/work lists orders currently bound to an active device exchange.
EOF
}

if (($# == 0)); then usage; exit 2; fi
ACTION=$1
shift

if [[ "$ACTION" == "-h" || "$ACTION" == "--help" ]]; then usage; exit 0; fi

BASE_URL=""
API_KEY_FILE=""
LIMIT=""
NEXT_PAGE=""

while (($#)); do
  case "$1" in
    --base-url) BASE_URL=${2:?"missing value for --base-url"}; shift 2 ;;
    --api-key-file) API_KEY_FILE=${2:?"missing value for --api-key-file"}; shift 2 ;;
    --limit) LIMIT=${2:?"missing value for --limit"}; shift 2 ;;
    --next-page) NEXT_PAGE=${2:?"missing value for --next-page"}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BASE_URL" || -z "$API_KEY_FILE" ]]; then usage; exit 2; fi
if [[ ! -r "$API_KEY_FILE" ]]; then
  echo "API key file is not readable: $API_KEY_FILE" >&2
  exit 1
fi
if [[ -n "$LIMIT" ]] && { [[ ! "$LIMIT" =~ ^[0-9]+$ ]] || (( LIMIT < 1 || LIMIT > 100 )); }; then
  echo "limit must be an integer between 1 and 100" >&2
  exit 2
fi

API_KEY=$(tr -d '\r\n' < "$API_KEY_FILE")
if [[ -z "$API_KEY" ]]; then
  echo "API key file is empty: $API_KEY_FILE" >&2
  exit 1
fi

case "$ACTION" in
  rest|work) ;;
  *) echo "Unknown Operations action: $ACTION" >&2; usage; exit 2 ;;
esac

QUERY=()
[[ -n "$LIMIT" ]] && QUERY+=(--data-urlencode "limit=$LIMIT")
[[ -n "$NEXT_PAGE" ]] && QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")

curl \
  --silent \
  --show-error \
  --fail-with-body \
  --get \
  --header "Authorization: Bearer $API_KEY" \
  --header "Accept: application/json" \
  "${QUERY[@]}" \
  "${BASE_URL%/}/$ACTION" |
  jq
