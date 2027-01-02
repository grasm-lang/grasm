#!/usr/bin/env bash
# Certificate chains, put to the TLS client's verifier.
#
# `tls_diff.sh` proves a handshake with a self-signed server certificate;
# this proves the chain checks behind it, which no handshake gate reached
# until 2026-12-17 -- and which were missing: tlsverify built a path by
# name and never checked a link's signature, an issuer's CA flag, its key
# usage or its path length (docs/self-hosting.md section 6.37). So anyone
# could write a leaf for any host naming a trusted root as its issuer, and
# `tlsclient.connect` took it.
#
# `scripts/fixtures/tlschain/` holds the chains as DER, written by `make.py`
# there and checked against `openssl verify` when they were made, so this
# gate reads no OpenSSL. `expect.txt` gives each chain's host, trust store
# and the line `packages/tlschaindiff` must print for it: `ok` and the
# path's length, or the error it is refused with and what that names. The
# refusals are the point -- a verifier that answered `ok` to everything
# would pass every valid chain here -- so the gate also requires that every
# kind of refusal below was asked for at least once, that every fixture was
# used, and that the count of cases run is the count the file lists.
#
#   TLSCHAIN_SRC=   the driver to build (default packages/tlschaindiff);
#                   scripts/tlscontrols.sh points it at a planted copy.
#   TLSCHAIN_FIX=   the fixture directory (default scripts/fixtures/tlschain);
#                   the controls point it at one with a case taken out.
set -uo pipefail
cd "$(dirname "$0")/.."

GRASM=${GRASM:-./target/release/grasm}
SRC=${TLSCHAIN_SRC:-packages/tlschaindiff/src/main.gr}
FIX=${TLSCHAIN_FIX:-scripts/fixtures/tlschain}
NOW=1780000000
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

"$GRASM" build "$SRC" --native -o "$WORK/tlschaindiff" >"$WORK/build.log" 2>&1 || {
    echo "the driver would not build:"
    sed 's/^/  /' "$WORK/build.log" | head -20
    exit 1
}

# Every refusal the verifier must be shown to make, each by its own error.
REQUIRED="BadChainSignature NotACa PathTooLong NoCertSign UnsupportedAlgorithm
UnknownCriticalExtension AlgorithmMismatch UntrustedChain WrongPurpose WrongHost
NameNotAllowed"

listed=0
accepted=0
valid=0
refused=0
negative=0
wrong=0
: >"$WORK/kinds"
: >"$WORK/used"
while IFS='|' read -r name host chain roots _openssl want; do
    case "$name" in ''|\#*) continue ;; esac
    listed=$((listed + 1))
    paths() {
        local out="" f
        for f in $(echo "$1" | tr ',' ' '); do
            [ -f "$FIX/$f" ] || { echo "missing:$f"; return; }
            echo "$f" >>"$WORK/used"
            out="$out${out:+,}$FIX/$f"
        done
        echo "$out"
    }
    chain_paths=$(paths "$chain")
    root_paths=$(paths "$roots")
    case "$chain_paths$root_paths" in
        *missing:*) echo "  $name: a fixture is missing; run $FIX/make.py"; wrong=$((wrong + 1)); continue ;;
    esac
    got=$("$WORK/tlschaindiff" "$host" "$NOW" "$chain_paths" "$root_paths" 2>&1)
    if [ "${want%%|*}" = "ok" ]; then
        valid=$((valid + 1))
        if [ "$got" = "$want" ]; then
            accepted=$((accepted + 1))
        else
            wrong=$((wrong + 1))
            echo "  $name: wanted $want, got $got"
        fi
    else
        negative=$((negative + 1))
        if [ "$got" = "$want" ]; then
            refused=$((refused + 1))
            echo "${want%%|*}" >>"$WORK/kinds"
        else
            wrong=$((wrong + 1))
            echo "  $name: wanted $want, got $got"
        fi
    fi
done <"$FIX/expect.txt"

# Derived, not assumed: a case list that shrank to nothing, a refusal kind
# no case asks for any more, or a fixture no case reads would each let this
# pass while checking less than it says.
problems=0
if [ "$listed" -eq 0 ] || [ "$valid" -eq 0 ] || [ "$negative" -eq 0 ]; then
    echo "  expect.txt lists $listed cases, $valid valid and $negative refusals"
    problems=$((problems + 1))
fi
if [ $((accepted + refused + wrong)) -ne "$listed" ]; then
    echo "  $listed cases listed, $((accepted + refused + wrong)) accounted for"
    problems=$((problems + 1))
fi
for kind in $REQUIRED; do
    if ! grep -qx "$kind" "$WORK/kinds"; then
        echo "  no chain was refused with $kind"
        problems=$((problems + 1))
    fi
done
fixtures=$(cd "$FIX" && ls ./*.der 2>/dev/null | wc -l | tr -d ' ')
used=$(sort -u "$WORK/used" | wc -l | tr -d ' ')
if [ "$fixtures" -eq 0 ] || [ "$used" -ne "$fixtures" ]; then
    echo "  $fixtures fixtures on disk, $used read by a case"
    problems=$((problems + 1))
fi

kinds=$(sort "$WORK/kinds" | uniq -c | awk '{printf "%s%s %s", sep, $2, $1; sep=", "}')
echo "chains: $listed   valid accepted: $accepted of $valid   refused as expected: $refused of $negative   wrong: $wrong   fixtures: $used   ($kinds)"
[ "$wrong" -eq 0 ] && [ "$problems" -eq 0 ]
