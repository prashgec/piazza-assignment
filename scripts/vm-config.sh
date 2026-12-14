#!/usr/bin/env bash
# Shared non-secret defaults; override these variables before running a script.
PIAZZA_PROJECT=${PIAZZA_PROJECT:-cc-assignment-517313}
PIAZZA_ZONE=${PIAZZA_ZONE:-europe-west2-a}
PIAZZA_INSTANCE=${PIAZZA_INSTANCE:-piazza-vm}
PIAZZA_MACHINE=${PIAZZA_MACHINE:-e2-small}
PIAZZA_NETWORK=${PIAZZA_NETWORK:-default}
PIAZZA_TAG=${PIAZZA_TAG:-piazza-api}
PIAZZA_FIREWALL=${PIAZZA_FIREWALL:-piazza-api-8000}
PIAZZA_IMAGE=${PIAZZA_IMAGE:-piazza:1.0.0}
PIAZZA_REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PIAZZA_EVIDENCE_DIR=${PIAZZA_EVIDENCE_DIR:-"$PIAZZA_REPO_ROOT/evidence/vm-$(date -u +%F)"}

for value in "$PIAZZA_PROJECT" "$PIAZZA_ZONE" "$PIAZZA_INSTANCE" "$PIAZZA_MACHINE" "$PIAZZA_NETWORK" "$PIAZZA_TAG" "$PIAZZA_FIREWALL"; do
  if [[ ! "$value" =~ ^[a-z][a-z0-9-]*$ ]]; then
    echo 'Invalid GCP resource name in deployment configuration.' >&2
    exit 2
  fi
done
if [[ ! "$PIAZZA_IMAGE" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/@-]*$ ]]; then
  echo 'Invalid Docker image reference.' >&2
  exit 2
fi

piazza_print_command() {
  printf '%q ' "$@"
  printf '\n'
}
