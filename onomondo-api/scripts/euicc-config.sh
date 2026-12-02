#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  euicc-config.sh list                 --base-url <URL> --api-key-file <PATH> [--limit <1-100>] [--next-page <UUID>]
  euicc-config.sh lookup               --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  euicc-config.sh delete-order         --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  euicc-config.sh set-counter          --base-url <URL> --api-key-file <PATH> --eid <EID> --value <INTEGER>
  euicc-config.sh set-consumer-euicc   --base-url <URL> --api-key-file <PATH> --eid <EID> --value <true|false>
  euicc-config.sh set-association-token --base-url <URL> --api-key-file <PATH> --eid <EID> --value <INTEGER>
  euicc-config.sh set-sign-algo        --base-url <URL> --api-key-file <PATH> --eid <EID> --value <prime256v1|brainpoolP256r1>
  euicc-config.sh set-sign-pub-key     --base-url <URL> --api-key-file <PATH> --eid <EID> --value <HEX>
  euicc-config.sh create-file          --base-url <URL> --api-key-file <PATH> --body-file <JSON>

Safety:
  list and lookup are read-only.
  delete-order deletes only the API order record, not an eSIM profile.
  Every set-* and create-file action changes eIM-local eUICC master data and
  requires --confirm-config-change. Wrong values can break later SGP.32 procedures.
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
RESOURCE_ID=""
EID=""
VALUE=""
BODY_FILE=""
CONFIRM_CONFIG_CHANGE=false

while (($#)); do
  case "$1" in
    --base-url) BASE_URL=${2:?"missing value for --base-url"}; shift 2 ;;
    --api-key-file) API_KEY_FILE=${2:?"missing value for --api-key-file"}; shift 2 ;;
    --limit) LIMIT=${2:?"missing value for --limit"}; shift 2 ;;
    --next-page) NEXT_PAGE=${2:?"missing value for --next-page"}; shift 2 ;;
    --resource-id) RESOURCE_ID=${2:?"missing value for --resource-id"}; shift 2 ;;
    --eid) EID=${2:?"missing value for --eid"}; shift 2 ;;
    --value) VALUE=${2:?"missing value for --value"}; shift 2 ;;
    --body-file) BODY_FILE=${2:?"missing value for --body-file"}; shift 2 ;;
    --confirm-config-change) CONFIRM_CONFIG_CHANGE=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$BASE_URL" || -z "$API_KEY_FILE" ]]; then usage; exit 2; fi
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

require_change_confirmation() {
  if [[ "$CONFIRM_CONFIG_CHANGE" != true ]]; then
    echo "Refusing eIM master-data change without --confirm-config-change" >&2
    exit 2
  fi
}

require_eid_and_value() {
  [[ -n "$EID" ]] || { echo "$ACTION requires --eid" >&2; exit 2; }
  [[ -n "$VALUE" ]] || { echo "$ACTION requires --value" >&2; exit 2; }
}

post_item() {
  local item=$1
  local body
  body=$(jq -cn --arg eid "$EID" --argjson item "$item" \
    '{eidValue:$eid,order:{euicc:[$item]}}')
  request \
    --request POST \
    --header "Content-Type: application/json" \
    --data "$body" \
    "${BASE_URL%/}/orders/euicc"
}

case "$ACTION" in
  list)
    QUERY=()
    [[ -n "$LIMIT" ]] && QUERY+=(--data-urlencode "limit=$LIMIT")
    [[ -n "$NEXT_PAGE" ]] && QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
    request --get "${QUERY[@]}" "${BASE_URL%/}/orders/euicc"
    ;;
  lookup)
    [[ -n "$RESOURCE_ID" ]] || { echo "lookup requires --resource-id" >&2; exit 2; }
    request "${BASE_URL%/}/orders/euicc/$RESOURCE_ID"
    ;;
  delete-order)
    [[ -n "$RESOURCE_ID" ]] || { echo "delete-order requires --resource-id" >&2; exit 2; }
    request --request DELETE "${BASE_URL%/}/orders/euicc/$RESOURCE_ID"
    ;;
  set-counter)
    require_eid_and_value; require_change_confirmation
    [[ "$VALUE" =~ ^[0-9]+$ ]] || { echo "counter value must be a non-negative integer" >&2; exit 2; }
    post_item "$(jq -cn --argjson value "$VALUE" '{counterValue:$value}')"
    ;;
  set-consumer-euicc)
    require_eid_and_value; require_change_confirmation
    [[ "$VALUE" == true || "$VALUE" == false ]] || { echo "value must be true or false" >&2; exit 2; }
    post_item "$(jq -cn --argjson value "$VALUE" '{consumerEuicc:$value}')"
    ;;
  set-association-token)
    require_eid_and_value; require_change_confirmation
    [[ "$VALUE" =~ ^[0-9]+$ ]] || { echo "association token must be a non-negative integer" >&2; exit 2; }
    post_item "$(jq -cn --argjson value "$VALUE" '{associationToken:$value}')"
    ;;
  set-sign-algo)
    require_eid_and_value; require_change_confirmation
    [[ "$VALUE" == prime256v1 || "$VALUE" == brainpoolP256r1 ]] || {
      echo "sign algorithm must be prime256v1 or brainpoolP256r1" >&2; exit 2;
    }
    post_item "$(jq -cn --arg value "$VALUE" '{signAlgo:$value}')"
    ;;
  set-sign-pub-key)
    require_eid_and_value; require_change_confirmation
    [[ "$VALUE" =~ ^([0-9A-Fa-f]{2})+$ ]] || { echo "sign public key must be non-empty, even-length hex" >&2; exit 2; }
    post_item "$(jq -cn --arg value "$VALUE" '{signPubKey:$value}')"
    ;;
  create-file)
    require_change_confirmation
    [[ -n "$BODY_FILE" && -r "$BODY_FILE" ]] || { echo "create-file requires readable --body-file" >&2; exit 2; }
    jq -e '.eidValue and (.order.euicc | type == "array" and length > 0)' "$BODY_FILE" >/dev/null || {
      echo "body file must contain eidValue and a non-empty order.euicc array" >&2; exit 2;
    }
    request \
      --request POST \
      --header "Content-Type: application/json" \
      --data-binary "@$BODY_FILE" \
      "${BASE_URL%/}/orders/euicc"
    ;;
  *)
    echo "Unknown eUICC config action: $ACTION" >&2
    usage
    exit 2
    ;;
esac
