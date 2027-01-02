#!/usr/bin/env bash
# Damaged files against every package that reads bytes: none may end the
# program, hang it, or take all the memory (scripts/damaged.py).
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm} exec python3 scripts/damaged.py
