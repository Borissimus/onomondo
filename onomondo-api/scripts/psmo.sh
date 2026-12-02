#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  psmo.sh list               --base-url <URL> --api-key-file <PATH> [--limit <VALUE>] [--next-page <CURSOR>]
  psmo.sh lookup             --base-url <URL> --api-key-file <PATH> --resource-id <UUID>
  psmo.sh delete-order       --base-url <URL> --api-key-file <PATH> --resource-id <UUID>

  psmo.sh list-profiles      --base-url <URL> --api-key-file <PATH> --eid <EID>
                              [--iccid <ICCID>] [--isdp-aid <AID>]
                              [--profile-class <0|1|2>] [--tag-list <HEX>]
  psmo.sh get-rat            --base-url <URL> --api-key-file <PATH> --eid <EID>

  psmo.sh enable             --base-url <URL> --api-key-file <PATH> --eid <EID> --iccid <ICCID> [--rollback <true|false>]
  psmo.sh disable            --base-url <URL> --api-key-file <PATH> --eid <EID> --iccid <ICCID>
  psmo.sh delete-profile     --base-url <URL> --api-key-file <PATH> --eid <EID> --iccid <ICCID>
  psmo.sh configure-auto-enable --base-url <URL> --api-key-file <PATH> --eid <EID> --auto-enable <true|false>
                              [--smdp-oid <OID>] [--smdp-address <FQDN>]
  psmo.sh set-fallback       --base-url <URL> --api-key-file <PATH> --eid <EID> --iccid <ICCID>
  psmo.sh unset-fallback     --base-url <URL> --api-key-file <PATH> --eid <EID>
  psmo.sh set-default-dp     --base-url <URL> --api-key-file <PATH> --eid <EID> --default-dp-address <FQDN>

  psmo.sh create-file        --base-url <URL> --api-key-file <PATH> --eid <EID> --psmo-file <JSON_ARRAY_PATH>

Safety:
  list, lookup, delete-order, list-profiles and get-rat do not change profiles.
  Every other action requires --confirm-profile-change. This flag only confirms
  intent; it does not make the operation safe or bypass profile policy rules.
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
ICCID=""
ISDP_AID=""
PROFILE_CLASS=""
TAG_LIST=""
ROLLBACK="false"
AUTO_ENABLE=""
SMDP_OID=""
SMDP_ADDRESS=""
DEFAULT_DP_ADDRESS=""
PSMO_FILE=""
CONFIRM_PROFILE_CHANGE=false

while (($#)); do
  case "$1" in
    --base-url) BASE_URL=${2:?"missing value for --base-url"}; shift 2 ;;
    --api-key-file) API_KEY_FILE=${2:?"missing value for --api-key-file"}; shift 2 ;;
    --limit) LIMIT=${2:?"missing value for --limit"}; shift 2 ;;
    --next-page) NEXT_PAGE=${2:?"missing value for --next-page"}; shift 2 ;;
    --resource-id) RESOURCE_ID=${2:?"missing value for --resource-id"}; shift 2 ;;
    --eid) EID=${2:?"missing value for --eid"}; shift 2 ;;
    --iccid) ICCID=${2:?"missing value for --iccid"}; shift 2 ;;
    --isdp-aid) ISDP_AID=${2:?"missing value for --isdp-aid"}; shift 2 ;;
    --profile-class) PROFILE_CLASS=${2:?"missing value for --profile-class"}; shift 2 ;;
    --tag-list) TAG_LIST=${2:?"missing value for --tag-list"}; shift 2 ;;
    --rollback) ROLLBACK=${2:?"missing value for --rollback"}; shift 2 ;;
    --auto-enable) AUTO_ENABLE=${2:?"missing value for --auto-enable"}; shift 2 ;;
    --smdp-oid) SMDP_OID=${2:?"missing value for --smdp-oid"}; shift 2 ;;
    --smdp-address) SMDP_ADDRESS=${2:?"missing value for --smdp-address"}; shift 2 ;;
    --default-dp-address) DEFAULT_DP_ADDRESS=${2:?"missing value for --default-dp-address"}; shift 2 ;;
    --psmo-file) PSMO_FILE=${2:?"missing value for --psmo-file"}; shift 2 ;;
    --confirm-profile-change) CONFIRM_PROFILE_CHANGE=true; shift ;;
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

require_iccid() {
  if [[ -z "$ICCID" ]]; then
    echo "$ACTION requires --iccid" >&2
    exit 2
  fi
}

require_change_confirmation() {
  if [[ "$CONFIRM_PROFILE_CHANGE" != true ]]; then
    echo "Refusing profile-changing PSMO without --confirm-profile-change" >&2
    exit 2
  fi
}

post_psmo() {
  local psmo=$1
  local body
  body=$(jq -cn --arg eid "$EID" --argjson psmo "$psmo" \
    '{eidValue:$eid,order:{psmo:$psmo}}')
  request \
    --request POST \
    --header "Content-Type: application/json" \
    --data "$body" \
    "${BASE_URL%/}/orders/psmo"
}

case "$ACTION" in
  list)
    QUERY=()
    [[ -n "$LIMIT" ]] && QUERY+=(--data-urlencode "limit=$LIMIT")
    [[ -n "$NEXT_PAGE" ]] && QUERY+=(--data-urlencode "next_page=$NEXT_PAGE")
    request --get "${QUERY[@]}" "${BASE_URL%/}/orders/psmo"
    ;;
  lookup)
    [[ -n "$RESOURCE_ID" ]] || { echo "lookup requires --resource-id" >&2; exit 2; }
    request "${BASE_URL%/}/orders/psmo/$RESOURCE_ID"
    ;;
  delete-order)
    [[ -n "$RESOURCE_ID" ]] || { echo "delete-order requires --resource-id" >&2; exit 2; }
    request --request DELETE "${BASE_URL%/}/orders/psmo/$RESOURCE_ID"
    ;;
  list-profiles)
    require_eid
    CRITERIA_COUNT=0
    [[ -n "$ICCID" ]] && ((CRITERIA_COUNT += 1))
    [[ -n "$ISDP_AID" ]] && ((CRITERIA_COUNT += 1))
    [[ -n "$PROFILE_CLASS" ]] && ((CRITERIA_COUNT += 1))
    (( CRITERIA_COUNT <= 1 )) || {
      echo "list-profiles accepts at most one of --iccid, --isdp-aid or --profile-class" >&2
      exit 2
    }
    if [[ -n "$ISDP_AID" && ! "$ISDP_AID" =~ ^[0-9A-F]+$ ]]; then
      echo "ISD-P AID must be non-empty uppercase hex" >&2
      exit 2
    fi
    if [[ -n "$PROFILE_CLASS" && ! "$PROFILE_CLASS" =~ ^[012]$ ]]; then
      echo "profile class must be 0, 1 or 2" >&2
      exit 2
    fi
    if [[ -n "$TAG_LIST" ]] && { [[ ! "$TAG_LIST" =~ ^[0-9A-F]+$ ]] || (( ${#TAG_LIST} % 2 != 0 )); }; then
      echo "tag list must be uppercase, even-length BER-TLV hex" >&2
      exit 2
    fi
    CONFIG=$(jq -cn \
      --arg iccid "$ICCID" \
      --arg isdpAid "$ISDP_AID" \
      --arg profileClass "$PROFILE_CLASS" \
      --arg tagList "$TAG_LIST" '
        {searchCriteria:
          ({} +
            (if $iccid != "" then {iccid:$iccid} else {} end) +
            (if $isdpAid != "" then {isdpAid:$isdpAid} else {} end) +
            (if $profileClass != "" then {profileClass:($profileClass|tonumber)} else {} end))} +
        (if $tagList != "" then {tagList:$tagList} else {} end) |
        if .searchCriteria == {} then del(.searchCriteria) else . end')
    PSMO=$(jq -cn --argjson config "$CONFIG" '[{listProfileInfo:$config}]')
    post_psmo "$PSMO"
    ;;
  get-rat)
    require_eid
    post_psmo '[{"getRAT":{}}]'
    ;;
  enable)
    require_eid; require_iccid; require_change_confirmation
    [[ "$ROLLBACK" == "true" || "$ROLLBACK" == "false" ]] || { echo "--rollback must be true or false" >&2; exit 2; }
    PSMO=$(jq -cn --arg iccid "$ICCID" --argjson rollback "$ROLLBACK" '[{enable:{iccid:$iccid,rollback:$rollback}}]')
    post_psmo "$PSMO"
    ;;
  disable)
    require_eid; require_iccid; require_change_confirmation
    PSMO=$(jq -cn --arg iccid "$ICCID" '[{disable:{iccid:$iccid}}]')
    post_psmo "$PSMO"
    ;;
  delete-profile)
    require_eid; require_iccid; require_change_confirmation
    PSMO=$(jq -cn --arg iccid "$ICCID" '[{delete:{iccid:$iccid}}]')
    post_psmo "$PSMO"
    ;;
  configure-auto-enable)
    require_eid; require_change_confirmation
    [[ "$AUTO_ENABLE" == "true" || "$AUTO_ENABLE" == "false" ]] || { echo "--auto-enable must be true or false" >&2; exit 2; }
    CONFIG=$(jq -cn \
      --argjson autoEnableFlag "$AUTO_ENABLE" \
      --arg smdpOid "$SMDP_OID" \
      --arg smdpAddress "$SMDP_ADDRESS" '
        {autoEnableFlag:$autoEnableFlag} +
        (if $smdpOid != "" then {smdpOid:$smdpOid} else {} end) +
        (if $smdpAddress != "" then {smdpAddress:$smdpAddress} else {} end)')
    PSMO=$(jq -cn --argjson config "$CONFIG" '[{configureAutoEnable:$config}]')
    post_psmo "$PSMO"
    ;;
  set-fallback)
    require_eid; require_iccid; require_change_confirmation
    PSMO=$(jq -cn --arg iccid "$ICCID" '[{setFallbackAttribute:{iccid:$iccid}}]')
    post_psmo "$PSMO"
    ;;
  unset-fallback)
    require_eid; require_change_confirmation
    post_psmo '[{"unsetFallbackAttribute":{}}]'
    ;;
  set-default-dp)
    require_eid; require_change_confirmation
    [[ -n "$DEFAULT_DP_ADDRESS" ]] || { echo "set-default-dp requires --default-dp-address" >&2; exit 2; }
    PSMO=$(jq -cn --arg address "$DEFAULT_DP_ADDRESS" '[{setDefaultDpAddress:{defaultDpAddress:$address}}]')
    post_psmo "$PSMO"
    ;;
  create-file)
    require_eid; require_change_confirmation
    [[ -r "$PSMO_FILE" ]] || { echo "create-file requires a readable --psmo-file" >&2; exit 2; }
    PSMO=$(jq -ce 'if type == "array" and length > 0 then . else error("PSMO file must contain a non-empty JSON array") end' "$PSMO_FILE")
    post_psmo "$PSMO"
    ;;
  *)
    echo "Unknown PSMO action: $ACTION" >&2
    usage
    exit 2
    ;;
esac
