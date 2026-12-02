#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage:
  onomondo-api/run.sh eim --base-url <URL> --api-key-file <PATH>
  onomondo-api/run.sh euiccs --base-url <URL> --api-key-file <PATH> [--limit <VALUE>] [--next-page <CURSOR>]
  onomondo-api/run.sh download <list|lookup|create|delete> [arguments]
  onomondo-api/run.sh psmo <action> [arguments]
  onomondo-api/run.sh eco <action> [arguments]
  onomondo-api/run.sh edr <list|lookup|create|delete-order> [arguments]
  onomondo-api/run.sh euicc-config <action> [arguments]
  onomondo-api/run.sh operations <rest|work> [arguments]
EOF
}

if (($# == 0)); then
  usage
  exit 2
fi

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
COMMAND=$1
shift

case "$COMMAND" in
  eim)
    exec "$SCRIPT_DIR/scripts/eim.sh" "$@"
    ;;
  euiccs)
    exec "$SCRIPT_DIR/scripts/euiccs.sh" "$@"
    ;;
  download)
    exec "$SCRIPT_DIR/scripts/download.sh" "$@"
    ;;
  psmo)
    exec "$SCRIPT_DIR/scripts/psmo.sh" "$@"
    ;;
  eco)
    exec "$SCRIPT_DIR/scripts/eco.sh" "$@"
    ;;
  edr)
    exec "$SCRIPT_DIR/scripts/edr.sh" "$@"
    ;;
  euicc-config)
    exec "$SCRIPT_DIR/scripts/euicc-config.sh" "$@"
    ;;
  operations)
    exec "$SCRIPT_DIR/scripts/operations.sh" "$@"
    ;;
  -h|--help)
    usage
    exit 0
    ;;
  *)
    echo "Unknown command: $COMMAND" >&2
    usage
    exit 2
    ;;
esac
