#!/usr/bin/env bash
# The chain gate must fail on a planted fault (docs/self-hosting.md §6.37).
#
# Each control copies `packages/tlschaindiff` and every package it reaches
# (scripts/lib/pkgcopy.sh), changes one thing in the copy, and runs
# scripts/tls_chain_diff.sh against it (`TLSCHAIN_SRC=`). The gate must fail,
# and for the reason the control names: the case that reaches the fault must
# be the one reported, because a gate failing for another reason has not
# shown that it sees this one.
#
#   the-hole        tlsverify builds the path by name again and checks no
#                   link: the code as it was from 25e3357c to this fix
#   links-unchecked certchain takes a failed link for a good one
#   pkcs1-passes    an RSA PKCS#1 v1.5 link always verifies
#   pss-passes      an RSA-PSS link always verifies
#   ecdsa-passes    an ECDSA link always verifies
#   ed25519-passes  an Ed25519 link always verifies
#   unsupported-ok  an algorithm with no verifier verifies
#   ca-unchecked    an issuer need not be a CA
#   certsign-unchecked  an issuer's key usage need not allow keyCertSign
#   pathlen-unchecked   pathLenConstraint is not read
#   critical-ignored    an unknown critical extension is let through
#   mismatch-ignored    the signed and unsigned algorithms may differ
#   root-by-name    the trust store is matched by subject, not by the bytes
#   purpose-ignored the extended key usage is not read
#   constraints-ignored  a CA's name constraints are not read
#   host-unheld     the host asked for is not held against them
#   case-dropped    the not-CA cases are taken out of expect.txt: the gate's
#                   own counts must notice that a refusal is no longer asked
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/pkgcopy.sh"
export GRASM
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
GATE=scripts/tls_chain_diff.sh

caught=0
missed=0
ran=0
declare -a MISSED=()

# The gate, unplanted, must pass: a control caught by a gate that fails
# anyway shows nothing.
if ! "$GATE" >"$WORK/baseline.out" 2>&1; then
    echo "the gate fails before anything is planted:"
    tail -5 "$WORK/baseline.out" | sed 's/^/  /'
    exit 1
fi
echo "baseline: $(tail -1 "$WORK/baseline.out" | cut -c1-110)"

# plant NAME FILE OLD NEW: a copy of the driver's packages with OLD replaced
# by NEW in FILE (a path from the checkout's root), exactly once.
plant() {
    local name=$1 file=$2
    rm -rf "${WORK:?}/$name.src"
    pkg_copy "$WORK/$name.src" packages/tlschaindiff || return 1
    python3 - "$WORK/$name.src/$file" "$3" "$4" >"$WORK/$name.log" 2>&1 <<'PY'
import sys
path, old, new = sys.argv[1:4]
text = open(path).read()
if text.count(old) != 1:
    print(f"the control's text occurs {text.count(old)} times in {path}: {old!r}")
    sys.exit(1)
open(path, "w").write(text.replace(old, new))
PY
}

# control NAME WHY FILE OLD NEW: the gate, run on the planted copy, fails
# with output matching WHY.
control() {
    local name=$1 why=$2
    shift 2
    ran=$((ran + 1))
    if ! plant "$name" "$@"; then
        missed=$((missed + 1))
        MISSED+=("$name: could not be planted: $(tail -2 "$WORK/$name.log" | tr '\n' ' ')")
        echo "MISSED: $name could not be planted"
        return
    fi
    judge "$name" "$why" env TLSCHAIN_SRC="$WORK/$name.src/packages/tlschaindiff/src/main.gr" "$GATE"
}

judge() {
    local name=$1 why=$2
    shift 2
    if "$@" >"$WORK/$name.out" 2>&1; then
        missed=$((missed + 1))
        MISSED+=("$name: the gate passed")
        echo "MISSED: $name (the gate passed)"
    elif grep -qE "$why" "$WORK/$name.out"; then
        caught=$((caught + 1))
        echo "caught: $name -- $(grep -hE "$why" "$WORK/$name.out" | head -1 | sed 's/^ *//' | cut -c1-120)"
    else
        missed=$((missed + 1))
        MISSED+=("$name: the gate failed, but not for its reason: $(tail -2 "$WORK/$name.out" | tr '\n' ' ' | cut -c1-200)")
        echo "MISSED: $name failed for another reason"
    fi
}

TV=packages/tlsverify/src/main.gr
CC=packages/certchain/src/main.gr

control the-hole '^  forged-rsa: wanted BadChainSignature' "$TV" \
    'let path = match certchain.verify_chain_checked(leaf, pool, root_facts,
        now_seconds, check_link) {' \
    'let path = match certchain.build_path(leaf, pool, root_facts) {'
control links-unchecked '^  forged-rsa: wanted BadChainSignature' "$CC" \
    '        if verdict != LINK_VALID {' \
    '        if false {'
control pkcs1-passes '^  forged-rsa: wanted BadChainSignature' "$TV" \
    'return verdict(rsa.verify_by_oid(k, algorithm, signed, signature))' \
    'return verdict(true)'
control pss-passes '^  forged-pss: wanted BadChainSignature' "$TV" \
    'return verdict(rsa.verify_pss(k, params.0, signed, signature, params.1))' \
    'return verdict(true)'
control ecdsa-passes '^  forged-p256: wanted BadChainSignature' "$TV" \
    'return verdict(ecdsa.verify(curve, key.2, digest, sig))' \
    'return verdict(true)'
control ed25519-passes '^  forged-ed25519: wanted BadChainSignature' "$TV" \
    'return verdict(ed25519.verify(key.2, signed, signature))' \
    'return verdict(true)'
control unsupported-ok '^  unsupported-sha1: wanted UnsupportedAlgorithm' "$TV" \
    '    return certchain.LINK_UNSUPPORTED
}' \
    '    return certchain.LINK_VALID
}'
control ca-unchecked '^  not-ca: wanted NotACa' "$CC" \
    '        if not issuer.is_ca {' \
    '        if false {'
control certsign-unchecked '^  no-cert-sign: wanted NoCertSign' "$CC" \
    '        if not has_usage(issuer, KEY_CERT_SIGN) {' \
    '        if false {'
control pathlen-unchecked '^  path-length: wanted PathTooLong' "$CC" \
    'if issuer.path_length >= 0 and i - 1 > issuer.path_length {' \
    'if false {'
control critical-ignored '^  unknown-critical: wanted UnknownCriticalExtension' "$CC" \
    '        if c.unknown_critical.len() > 0 {' \
    '        if false {'
control mismatch-ignored '^  algorithm-mismatch: wanted AlgorithmMismatch' "$CC" \
    '        if not c.algorithms_match {' \
    '        if false {'
control root-by-name '^  copied-root: wanted UntrustedChain' "$CC" \
    '        if same_bytes(r.der, last.der) {' \
    '        if r.subject == last.subject {'
control purpose-ignored '^  client-only: wanted WrongPurpose' "$TV" \
    'if not certchain.allows_purpose(path[j], certchain.SERVER_AUTH) {' \
    'if false {'
control constraints-ignored '^  permitted-beside: wanted NameNotAllowed' "$CC" \
    '    if value.len() == 0 {' \
    '    if true {'
control host-unheld '^  excluded-in-wildcard: wanted NameNotAllowed' "$TV" \
    'match certchain.check_host(path, host) {' \
    'match certchain.check_host([], host) {'

# The gate's own counts: with the two not-CA cases gone, every line left
# still passes, so only the derived checks can fail it.
ran=$((ran + 1))
mkdir -p "$WORK/fix"
cp scripts/fixtures/tlschain/*.der "$WORK/fix/"
grep -vE '^(not-ca|no-basic-constraints)\|' scripts/fixtures/tlschain/expect.txt >"$WORK/fix/expect.txt"
judge case-dropped '^  no chain was refused with NotACa' env TLSCHAIN_FIX="$WORK/fix" "$GATE"

echo "controls: $ran   caught: $caught   missed: $missed"
for m in "${MISSED[@]:-}"; do [ -n "$m" ] && echo "  $m"; done
[ "$ran" -eq 17 ] && [ "$caught" -eq "$ran" ] && [ "$missed" -eq 0 ]
