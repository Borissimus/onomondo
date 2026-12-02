#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  download.sh list   --base-url <URL> --api-key-file <PATH> [--limit <VALUE>] [--next-page <CURSOR>]
  download.sh lookup --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  download.sh create --base-url <URL> --api-key-file <PATH> --eid <EID> (--activation-code <CODE> | --activation-code-file <PATH>)
  download.sh delete --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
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
ACTIVATION_CODE=""
ACTIVATION_CODE_FILE=""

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
    --resource-id)
      RESOURCE_ID=${2:?"missing value for --resource-id"}
      shift 2
      ;;
    --eid)
      EID=${2:?"missing value for --eid"}
      shift 2
      ;;
    --activation-code)
      ACTIVATION_CODE=${2:?"missing value for --activation-code"}
      shift 2
      ;;
    --activation-code-file)
      ACTIVATION_CODE_FILE=${2:?"missing value for --activation-code-file"}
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
    if [[ -n "$LIMIT" ]]; then
      QUERY+=(--data-urlencode "limit=$LIMIT")
    fi
    if [[ -n "$NEXT_PAGE" ]]; then
      QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
    fi
    request \
      --get \
      "${QUERY[@]}" \
      "${BASE_URL%/}/orders/download"
    ;;
  lookup)
    if [[ -z "$RESOURCE_ID" ]]; then
      echo "lookup requires --resource-id" >&2
      exit 2
    fi
    request "${BASE_URL%/}/orders/download/$RESOURCE_ID"
    ;;
  create)
    if [[ -z "$EID" ]]; then
      echo "create requires --eid" >&2
      exit 2
    fi
    if [[ -n "$ACTIVATION_CODE" && -n "$ACTIVATION_CODE_FILE" ]]; then
      echo "use only one of --activation-code or --activation-code-file" >&2
      exit 2
    fi
    if [[ -n "$ACTIVATION_CODE_FILE" ]]; then
      if [[ ! -r "$ACTIVATION_CODE_FILE" ]]; then
        echo "Activation-code file is not readable: $ACTIVATION_CODE_FILE" >&2
        exit 1
      fi
      ACTIVATION_CODE=$(tr -d '\r\n' < "$ACTIVATION_CODE_FILE")
    fi
    if [[ -z "$ACTIVATION_CODE" ]]; then
      echo "create requires --activation-code or --activation-code-file" >&2
      exit 2
    fi
    BODY=$(jq -cn \
      --arg eid "$EID" \
      --arg activationCode "$ACTIVATION_CODE" \
      '{eidValue:$eid,order:{download:{activationCode:$activationCode}}}')
    request \
      --request POST \
      --header "Content-Type: application/json" \
      --data "$BODY" \
      "${BASE_URL%/}/orders/download"
    ;;
  delete)
    if [[ -z "$RESOURCE_ID" ]]; then
      echo "delete requires --resource-id" >&2
      exit 2
    fi
    request \
      --request DELETE \
      "${BASE_URL%/}/orders/download/$RESOURCE_ID"
    ;;
  *)
    echo "Unknown download action: $ACTION" >&2
    usage
    exit 2
    ;;
esac
