#!/usr/bin/env bash
# B60's packages against the references they reproduce. See scripts/b60_diff.py for the
# families and the reference each is held to.
set -uo pipefail
cd "$(dirname "$0")/.."
[ -n "${GRASM_RECORD_ORACLES:-}" ] || for t in lua perl python3 sbcl; do
  command -v "$t" >/dev/null || { echo "$t is required"; exit 1; }
done
GRASM=${GRASM:-./target/release/grasm} exec python3 scripts/b60_diff.py
