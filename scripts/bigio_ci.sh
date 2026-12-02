#!/usr/bin/env bash
# What CI makes of `scripts/bigio.sh` on its four hosts (.github/workflows/
# stage2.yml; docs/self-hosting.md §6.34, the coordinator's decision of
# 2026-12-02).
#
#   scripts/bigio_ci.sh exempt HOST LOG   the check job's step, after bigio
#   scripts/bigio_ci.sh summary DIR       the summary job, over the logs
#   scripts/bigio_ci.sh selftest          the exemption's control
#
# bigio needs 6,800 MiB of memory (its comment says how that was measured),
# and the arm64 macOS runner has about 3.4 GiB free. On that host alone, a
# NOT RUN whose reason is memory -- the guard's own message, with the guard
# the script holds today -- is allowed and stated, the coverage named; any
# other NOT RUN there, and any NOT RUN or failure on another host, fails.
# When the arm64 runner has the memory, bigio runs there and must pass: there
# is no flag that skips it.
#
#   exempt   exit 0, printing the coverage line, when HOST is macos-arm64 and
#            LOG's last `bigio` line is the memory NOT RUN; else exit 1
#   summary  each host's last `bigio` line; exit 0 when the three other
#            hosts passed with their controls (2 on macOS, 1 on Linux) and
#            macos-arm64 passed or is exempt
#   selftest planted logs: a pass on every host, the exemption, and four
#            that must be refused -- a NOT RUN on arm64 for another reason, a
#            memory NOT RUN on another host, a guard other than the script's,
#            a failure on another host beside an exempt arm64
set -uo pipefail
cd "$(dirname "$0")/.."
NEED=$(sed -n 's/^NEED_MB=\([0-9][0-9]*\)$/\1/p' scripts/bigio.sh)
[ -n "$NEED" ] || { echo "bigio_ci: no NEED_MB in scripts/bigio.sh"; exit 2; }
HOSTS="macos-arm64 macos-x86_64 linux-x86_64 linux-arm64"

last_line() { # log
    grep '^bigio' "$1" 2>/dev/null | tail -1
}

exempt() { # host log
    local line avail
    [ "$1" = macos-arm64 ] || return 1
    line=$(last_line "$2")
    avail=$(printf '%s\n' "$line" | sed -n "s/^bigio: NOT RUN: \([0-9][0-9]*\) MiB of memory available, and the gate needs $NEED MiB\$/\1/p")
    [ -n "$avail" ] || return 1
    echo "bigio NOT RUN on macos-arm64 ($avail MiB available, $NEED needed): covered by Darwin x86_64 (same system calls) and Linux aarch64 (same code generator)"
}

summary() { # dir
    local h line want b=0 log
    for h in $HOSTS; do
        log="$1/hostcheck-$h/bigio-$h.log"
        line=$(last_line "$log")
        if exempt "$h" "$log"; then
            b=$((b + 1))
            continue
        fi
        echo "${line:-bigio $h: no log}"
        want=2
        case "$h" in linux-*) want=1 ;; esac
        case "$line" in
            *"runs: 54   right: 54   controls: $want   caught: $want") b=$((b + 1)) ;;
        esac
    done
    echo "hosts with every 2 GiB read and write right and the control caught, or arm64 exempt for memory: $b of 4"
    [ "$b" = 4 ]
}

selftest() {
    local w ok=0 bad=0 name
    w=$(mktemp -d "${TMPDIR:-/tmp}/bigio_ci.XXXXXX")
    # removed at the end
    plant() { # case host line
        mkdir -p "$w/$1/hostcheck-$2"
        printf '%s\n' "$3" >"$w/$1/hostcheck-$2/bigio-$2.log"
    }
    pass_all() { # case
        plant "$1" macos-arm64 "bigio (Darwin arm64, 9000 MiB available): engines: 3 (grasm-run grasm-native rust-native)   runs: 54   right: 54   controls: 2   caught: 2"
        plant "$1" macos-x86_64 "bigio (Darwin x86_64, 9664 MiB available): engines: 3 (grasm-run grasm-native rust-native)   runs: 54   right: 54   controls: 2   caught: 2"
        plant "$1" linux-x86_64 "bigio (Linux x86_64, 15019 MiB available): engines: 3 (grasm-run grasm-native rust-native)   runs: 54   right: 54   controls: 1   caught: 1"
        plant "$1" linux-arm64 "bigio (Linux aarch64, 15041 MiB available): engines: 3 (grasm-run grasm-native rust-native)   runs: 54   right: 54   controls: 1   caught: 1"
    }
    memory_line() { # avail need
        echo "bigio: NOT RUN: $1 MiB of memory available, and the gate needs $2 MiB"
    }
    pass_all all-pass
    pass_all arm64-memory
    plant arm64-memory macos-arm64 "$(memory_line 3432 "$NEED")"
    pass_all arm64-other
    plant arm64-other macos-arm64 "bigio: NOT RUN: no Rust command"
    pass_all x86-memory
    plant x86-memory macos-x86_64 "$(memory_line 3432 "$NEED")"
    pass_all arm64-lowered
    plant arm64-lowered macos-arm64 "$(memory_line 3432 1024)"
    pass_all hidden-failure
    plant hidden-failure macos-arm64 "$(memory_line 3432 "$NEED")"
    plant hidden-failure linux-arm64 "bigio (Linux aarch64, 15041 MiB available): engines: 3 (grasm-run grasm-native rust-native)   runs: 54   right: 53   controls: 1   caught: 1"
    for name in all-pass arm64-memory; do
        if summary "$w/$name" >/dev/null; then ok=$((ok + 1)); echo "  accepted, as it must be: $name"; else bad=$((bad + 1)); echo "  REFUSED, wrongly: $name"; fi
    done
    for name in arm64-other x86-memory arm64-lowered hidden-failure; do
        if summary "$w/$name" >/dev/null; then bad=$((bad + 1)); echo "  ACCEPTED, wrongly: $name"; else ok=$((ok + 1)); echo "  refused, as it must be: $name"; fi
    done
    rm -rf "$w"
    echo "bigio_ci selftest: cases: 6   right: $ok   wrong: $bad"
    [ "$bad" = 0 ] && [ "$ok" = 6 ]
}

case "${1:-}" in
    exempt) [ $# -eq 3 ] || { echo "usage: $0 exempt HOST LOG"; exit 2; }; exempt "$2" "$3" ;;
    summary) [ $# -eq 2 ] || { echo "usage: $0 summary DIR"; exit 2; }; summary "$2" ;;
    selftest) selftest ;;
    *) echo "usage: $0 exempt HOST LOG | summary DIR | selftest"; exit 2 ;;
esac
