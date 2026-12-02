#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo "Usage: $0 --base-url <URL> --api-key-file <PATH>" >&2
}

BASE_URL=""
API_KEY_FILE=""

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

curl \
  --silent \
  --show-error \
  --fail-with-body \
  --header "Authorization: Bearer $API_KEY" \
  --header "Accept: application/json" \
  "${BASE_URL%/}/eim" |
  jq
