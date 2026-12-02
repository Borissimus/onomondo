#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  eco.sh list          --base-url <URL> --api-key-file <PATH> [--limit <1-100>] [--next-page <UUID>]
  eco.sh lookup        --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  eco.sh delete-order  --base-url <URL> --api-key-file <PATH> --resource-id <UUID>

  eco.sh list-eim      --base-url <URL> --api-key-file <PATH> --eid <EID>
  eco.sh add-eim       --base-url <URL> --api-key-file <PATH> --eid <EID>
                        (--eim-configuration-data <ASN1_HEX> | --eim-configuration-file <PATH>)
  eco.sh update-eim    --base-url <URL> --api-key-file <PATH> --eid <EID>
                        (--eim-configuration-data <ASN1_HEX> | --eim-configuration-file <PATH>)
  eco.sh delete-eim    --base-url <URL> --api-key-file <PATH> --eid <EID> --eim-id <EIM_ID>

  eco.sh create-file   --base-url <URL> --api-key-file <PATH> --eid <EID> --eco-file <JSON_ARRAY_PATH>

Safety:
  list, lookup, delete-order and list-eim do not change eUICC configuration.
  add-eim, update-eim, delete-eim and create-file can change the eUICC trust configuration.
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
EIM_ID=""
EIM_CONFIGURATION_DATA=""
EIM_CONFIGURATION_FILE=""
ECO_FILE=""

while (($#)); do
  case "$1" in
    --base-url) BASE_URL=${2:?"missing value for --base-url"}; shift 2 ;;
    --api-key-file) API_KEY_FILE=${2:?"missing value for --api-key-file"}; shift 2 ;;
    --limit) LIMIT=${2:?"missing value for --limit"}; shift 2 ;;
    --next-page) NEXT_PAGE=${2:?"missing value for --next-page"}; shift 2 ;;
    --resource-id) RESOURCE_ID=${2:?"missing value for --resource-id"}; shift 2 ;;
    --eid) EID=${2:?"missing value for --eid"}; shift 2 ;;
    --eim-id) EIM_ID=${2:?"missing value for --eim-id"}; shift 2 ;;
    --eim-configuration-data) EIM_CONFIGURATION_DATA=${2:?"missing value for --eim-configuration-data"}; shift 2 ;;
    --eim-configuration-file) EIM_CONFIGURATION_FILE=${2:?"missing value for --eim-configuration-file"}; shift 2 ;;
    --eco-file) ECO_FILE=${2:?"missing value for --eco-file"}; shift 2 ;;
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

require_eid() {
  if [[ -z "$EID" ]]; then
    echo "$ACTION requires --eid" >&2
    exit 2
  fi
}

load_eim_configuration_data() {
  if [[ -n "$EIM_CONFIGURATION_DATA" && -n "$EIM_CONFIGURATION_FILE" ]]; then
    echo "use only one of --eim-configuration-data or --eim-configuration-file" >&2
    exit 2
  fi
  if [[ -n "$EIM_CONFIGURATION_FILE" ]]; then
    if [[ ! -r "$EIM_CONFIGURATION_FILE" ]]; then
      echo "eIM configuration file is not readable: $EIM_CONFIGURATION_FILE" >&2
      exit 1
    fi
    EIM_CONFIGURATION_DATA=$(tr -d '[:space:]' < "$EIM_CONFIGURATION_FILE")
  fi
  if [[ -z "$EIM_CONFIGURATION_DATA" ]]; then
    echo "$ACTION requires --eim-configuration-data or --eim-configuration-file" >&2
    exit 2
  fi
  if [[ ! "$EIM_CONFIGURATION_DATA" =~ ^[0-9A-F]+$ ]] || (( ${#EIM_CONFIGURATION_DATA} % 2 != 0 )); then
    echo "eIM configuration data must be non-empty, uppercase, even-length ASN.1 hex" >&2
    exit 2
  fi
}

post_eco() {
  local eco=$1
  local body
  body=$(jq -cn --arg eid "$EID" --argjson eco "$eco" \
    '{eidValue:$eid,order:{eco:$eco}}')
  request \
    --request POST \
    --header "Content-Type: application/json" \
    --data "$body" \
    "${BASE_URL%/}/orders/eco"
}

case "$ACTION" in
  list)
    QUERY=()
    [[ -n "$LIMIT" ]] && QUERY+=(--data-urlencode "limit=$LIMIT")
    [[ -n "$NEXT_PAGE" ]] && QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
    request --get "${QUERY[@]}" "${BASE_URL%/}/orders/eco"
    ;;
  lookup)
    [[ -n "$RESOURCE_ID" ]] || { echo "lookup requires --resource-id" >&2; exit 2; }
    request "${BASE_URL%/}/orders/eco/$RESOURCE_ID"
    ;;
  delete-order)
    [[ -n "$RESOURCE_ID" ]] || { echo "delete-order requires --resource-id" >&2; exit 2; }
    request --request DELETE "${BASE_URL%/}/orders/eco/$RESOURCE_ID"
    ;;
  list-eim)
    require_eid
    post_eco '[{"listEim":{}}]'
    ;;
  add-eim)
    require_eid
    load_eim_configuration_data
    ECO=$(jq -cn --arg data "$EIM_CONFIGURATION_DATA" '[{addEim:{eimConfigurationData:$data}}]')
    post_eco "$ECO"
    ;;
  update-eim)
    require_eid
    load_eim_configuration_data
    ECO=$(jq -cn --arg data "$EIM_CONFIGURATION_DATA" '[{updateEim:{eimConfigurationData:$data}}]')
    post_eco "$ECO"
    ;;
  delete-eim)
    require_eid
    [[ -n "$EIM_ID" ]] || { echo "delete-eim requires --eim-id" >&2; exit 2; }
    ECO=$(jq -cn --arg eimId "$EIM_ID" '[{deleteEim:{eimId:$eimId}}]')
    post_eco "$ECO"
    ;;
  create-file)
    require_eid
    [[ -r "$ECO_FILE" ]] || { echo "create-file requires a readable --eco-file" >&2; exit 2; }
    ECO=$(jq -ce '
      if type == "array" and length > 0 then .
      else error("eCO file must contain a non-empty JSON array")
      end
    ' "$ECO_FILE")
    post_eco "$ECO"
    ;;
  *)
    echo "Unknown eCO action: $ACTION" >&2
    usage
    exit 2
    ;;
esac
