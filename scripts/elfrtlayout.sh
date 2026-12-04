#!/usr/bin/env bash
# The runtime's numbers for its operating system against the C library's
# own headers (docs/self-hosting.md §6.18, §6.32): on Linux
# `compiler/rt/os/linux.gr` against glibc's, on macOS `compiler/rt/src/os.gr`
# against the SDK's. A C probe, compiled here with the system's `cc`,
# prints each constant those modules take from C -- the error numbers, the
# `open` flags, the clock, `sysconf`'s name, `mmap`'s flags, `dlsym`'s
# handles, `struct dirent`'s name offset, the socket numbers and offsets,
# `O_CLOEXEC` and the size of a `posix_spawn_file_actions_t` (§6.35) --
# and each must be the module's `pub let`. `RTLD_MAIN` is checked as what it
# stands for: RTLD_MAIN_ONLY on macOS, and on Linux RTLD_DEFAULT, glibc
# having no RTLD_MAIN_ONLY.
#
# The modules' comments named this gate before it existed; the constants
# were held only by what the corpus programs did with them. Its own control:
# the module with `EAGAIN` changed by one is compared too, and exactly that
# one difference must be found. Counts are derived and asserted.
#
# On CI it runs on each Linux runner (`.github/workflows/stage2.yml`);
# elsewhere than Linux and macOS it does not run (exit 77).
set -uo pipefail
cd "$(dirname "$0")/.."
case "$(uname -s)" in
Darwin) MOD=compiler/rt/src/os.gr; MAIN=RTLD_MAIN_ONLY ;;
Linux) MOD=compiler/rt/os/linux.gr; MAIN=RTLD_DEFAULT ;;
*) echo "not run: neither Linux nor macOS"; exit 77 ;;
esac
CC=${CC:-cc}
command -v "$CC" >/dev/null || { echo "not run: no C compiler ($CC)"; exit 77; }
WORK=$(mktemp -d "${TMPDIR:-/tmp}/elfrtlayout.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cat >"$WORK/probe.c" <<EOF
#define _GNU_SOURCE
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
#include <sys/mman.h>
#include <dlfcn.h>
#include <dirent.h>
#include <sys/socket.h>
#include <netdb.h>
#include <spawn.h>
#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif
int main(void) {
    printf("EAGAIN %ld\n", (long)EAGAIN);
    printf("EILSEQ %ld\n", (long)EILSEQ);
    printf("O_APPEND %ld\n", (long)O_APPEND);
    printf("O_CREAT %ld\n", (long)O_CREAT);
    printf("O_TRUNC %ld\n", (long)O_TRUNC);
    printf("O_NONBLOCK %ld\n", (long)O_NONBLOCK);
    printf("CLOCK_MONOTONIC %ld\n", (long)CLOCK_MONOTONIC);
    printf("SC_NPROCESSORS_ONLN %ld\n", (long)_SC_NPROCESSORS_ONLN);
    printf("MAP_PRIVATE_ANON %ld\n", (long)(MAP_PRIVATE | MAP_ANONYMOUS));
    printf("RTLD_DEFAULT %ld\n", (long)RTLD_DEFAULT);
    printf("RTLD_MAIN %ld\n", (long)$MAIN);
    printf("DIRENT_NAME %ld\n", (long)offsetof(struct dirent, d_name));
    printf("SOL_SOCKET %ld\n", (long)SOL_SOCKET);
    printf("SO_REUSEADDR %ld\n", (long)SO_REUSEADDR);
    printf("AF_INET6 %ld\n", (long)AF_INET6);
    printf("SA_FAMILY %ld\n", (long)offsetof(struct sockaddr, sa_family));
    printf("AI_ADDR %ld\n", (long)offsetof(struct addrinfo, ai_addr));
    printf("O_CLOEXEC %ld\n", (long)O_CLOEXEC);
    printf("SPAWN_ACTIONS %ld\n", (long)sizeof(posix_spawn_file_actions_t));
    return 0;
}
EOF
if ! "$CC" -o "$WORK/probe" "$WORK/probe.c" >"$WORK/cc.log" 2>&1; then
    echo "the probe does not compile:"
    sed 's/^/  /' "$WORK/cc.log" | head -10
    exit 1
fi
"$WORK/probe" >"$WORK/c.txt" || { echo "the probe does not run"; exit 1; }

# Each `pub let NAME = <integer>` of module $1 against the probe's: the
# count compared and the names that differ, into $2.
compare() {
    local mod=$1 out=$2 name want have
    local n=0
    : >"$out"
    while read -r name have; do
        want=$(sed -n "s/^pub let $name = \(-\{0,1\}[0-9][0-9]*\)$/\1/p" "$mod")
        if [ -z "$want" ]; then
            echo "$name: not a \`pub let\` of $mod" >>"$out"
        elif [ "$want" != "$have" ]; then
            echo "$name: $mod says $want, the C library $have" >>"$out"
        fi
        n=$((n + 1))
    done <"$WORK/c.txt"
    echo "$n"
}
n=$(compare "$MOD" "$WORK/diff.txt")
want=$(grep -c . "$WORK/c.txt")
# The control: one constant planted wrong, which must be the one found.
sed 's/^pub let EAGAIN = \(-\{0,1\}[0-9][0-9]*\)$/pub let EAGAIN = 999\1/' "$MOD" >"$WORK/planted.gr"
compare "$WORK/planted.gr" "$WORK/planted.txt" >/dev/null
caught=no
[ "$(grep -c . "$WORK/planted.txt")" = 1 ] && grep -q '^EAGAIN: ' "$WORK/planted.txt" && caught=yes

ndiff=$(grep -c . "$WORK/diff.txt")
echo "$MOD against $("$CC" --version 2>&1 | head -1)$( [ "$(uname -s)" = Linux ] && echo ", $(ldd --version 2>&1 | head -1)"): constants: $n   the same: $((n - ndiff))   different: $ndiff   control (EAGAIN planted wrong) caught: $caught"
if [ "$ndiff" -gt 0 ]; then
    echo
    echo "FAILED:"
    sed 's/^/  /' "$WORK/diff.txt"
    exit 1
fi
[ "$n" = 19 ] && [ "$want" = 19 ] || { echo "expected 19 constants compared, compared $n"; exit 1; }
[ "$caught" = yes ] || { echo "the control was not caught: $(cat "$WORK/planted.txt")"; exit 1; }
exit 0
