#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  edr.sh list          --base-url <URL> --api-key-file <PATH> [--limit <1-100>] [--next-page <UUID>]
  edr.sh lookup        --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  edr.sh create        --base-url <URL> --api-key-file <PATH> --eid <EID> --tag-list <BER_TLV_HEX>
  edr.sh delete-order  --base-url <URL> --api-key-file <PATH> --resource-id <UUID>

EDR is read-only for the eUICC. Its response may contain sensitive identifiers,
certificates and device information; protect generated logs accordingly.
EOF
}

if (($# == 0)); then
  usage
  exit 2
fi

ACTION=$1
shift

if [[ "$ACTION" == "-h" || "$ACTION" == "--help" ]]; then
  usage
  exit 0
fi

BASE_URL=""
API_KEY_FILE=""
LIMIT=""
NEXT_PAGE=""
RESOURCE_ID=""
EID=""
TAG_LIST=""

while (($#)); do
  case "$1" in
    --base-url) BASE_URL=${2:?"missing value for --base-url"}; shift 2 ;;
    --api-key-file) API_KEY_FILE=${2:?"missing value for --api-key-file"}; shift 2 ;;
    --limit) LIMIT=${2:?"missing value for --limit"}; shift 2 ;;
    --next-page) NEXT_PAGE=${2:?"missing value for --next-page"}; shift 2 ;;
    --resource-id) RESOURCE_ID=${2:?"missing value for --resource-id"}; shift 2 ;;
    --eid) EID=${2:?"missing value for --eid"}; shift 2 ;;
    --tag-list) TAG_LIST=${2:?"missing value for --tag-list"}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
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

request() {
  curl \
    --silent \
    --show-error \
    --fail-with-body \
    --header "Authorization: Bearer $API_KEY" \
    --header "Accept: application/json" \
    "$@" |
    jq
}

case "$ACTION" in
  list)
    QUERY=()
    [[ -n "$LIMIT" ]] && QUERY+=(--data-urlencode "limit=$LIMIT")
    [[ -n "$NEXT_PAGE" ]] && QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
    request --get "${QUERY[@]}" "${BASE_URL%/}/orders/edr"
    ;;
  lookup)
    [[ -n "$RESOURCE_ID" ]] || { echo "lookup requires --resource-id" >&2; exit 2; }
    request "${BASE_URL%/}/orders/edr/$RESOURCE_ID"
    ;;
  create)
    [[ -n "$EID" ]] || { echo "create requires --eid" >&2; exit 2; }
    [[ -n "$TAG_LIST" ]] || { echo "create requires --tag-list" >&2; exit 2; }
    if [[ ! "$TAG_LIST" =~ ^[0-9A-F]+$ ]] || (( ${#TAG_LIST} % 2 != 0 )); then
      echo "tag list must be non-empty, uppercase, even-length BER-TLV hex" >&2
      exit 2
    fi
    BODY=$(jq -cn \
      --arg eid "$EID" \
      --arg tagList "$TAG_LIST" \
      '{eidValue:$eid,order:{edr:{tagList:$tagList}}}')
    request \
      --request POST \
      --header "Content-Type: application/json" \
      --data "$BODY" \
      "${BASE_URL%/}/orders/edr"
    ;;
  delete-order)
    [[ -n "$RESOURCE_ID" ]] || { echo "delete-order requires --resource-id" >&2; exit 2; }
    request --request DELETE "${BASE_URL%/}/orders/edr/$RESOURCE_ID"
    ;;
  *)
    echo "Unknown EDR action: $ACTION" >&2
    usage
    exit 2
    ;;
esac
