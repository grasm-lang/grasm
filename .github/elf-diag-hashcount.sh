#!/usr/bin/env bash
# Temporary, while iterating on elf.yml (docs/self-hosting.md §6.30); removed
# before the merge. Measures how many names GNU ld enters into its symbol
# hash table for linkdiff_elf's first link (the Grasm backend's object of the
# first program in its sample), on this runner's own glibc:
#
#   ld's table starts at 4051 entries and grows to the next of 8191, 16381,
#   32749 whenever its count passes three quarters of its size, and ld
#   writes .dynsym in the table's order -- by bfd_hash(name@@VERSION) modulo
#   the size. So the link is made again with k padding --defsym names (each
#   enters one name), k bisected for the least k at which .dynsym comes out
#   in the order of a 32749-entry table: ld's count without them is then
#   16381 * 3 / 4 + 1 - k = 12286 - k.
#
# Usage: .github/elf-diag-hashcount.sh <target> <unpacked bundles directory>
set -uo pipefail
t=$1
B=$2/linkdiff_elf
row=$(awk -F'\t' '$4 == "s" { print; exit }' "$B/batch-check.txt")
d=$(cut -f3 <<<"$row")
k=$(cut -f2 <<<"$row")
W=$(mktemp -d)
echo "the link: $d/s.o (program index $k), $B/rt-$t.o, $B/start-$t.o, $B/defsyms-$t.txt"
FLAGS="-pie -z now -z relro --hash-style=gnu --gc-sections --build-id=none -s"

# ld's link with `$1` padding names into `$W/k$1.ld` (or `$W/k$1$3.ld`
# with `-u $2`, given).
link() {
    local n=$1 pad="$W/pad$1.txt" out="$W/k$1${3:-}.ld"
    local -a extra=()
    [ -n "${2:-}" ] && extra=(-u "$2")
    : >"$pad"
    local j
    for ((j = 0; j < n; j++)); do echo "--defsym=grasm_hashcount_pad_$j=0" >>"$pad"; done
    if [ "$t" = aarch64-linux ]; then
        ld $FLAGS -dynamic-linker /lib/ld-linux-aarch64.so.1 "$B/start-$t.o" "$d/s.o" "$B/rt-$t.o" \
            /lib/aarch64-linux-gnu/libm.so.6 /lib/aarch64-linux-gnu/libc.so.6 @"$B/defsyms-$t.txt" @"$pad" ${extra[@]+"${extra[@]}"} -o "$out"
    else
        ld $FLAGS -dynamic-linker /lib64/ld-linux-x86-64.so.2 -rpath-link /usr/lib/x86_64-linux-gnu "$B/start-$t.o" "$d/s.o" \
            "$B/rt-$t.o" /usr/lib/x86_64-linux-gnu/libm.so.6 /usr/lib/x86_64-linux-gnu/libc.so.6 @"$B/defsyms-$t.txt" @"$pad" ${extra[@]+"${extra[@]}"} -o "$out"
    fi
}

# The table size `$1`'s .dynsym is in the order of: 16381, 32749, or "neither".
order() {
    readelf --dyn-syms -W "$1" | python3 -c '
import sys
M = (1 << 64) - 1
def h(s):
    x = 0
    for c in s.encode():
        x = (x + c + (c << 17)) & M
        x ^= x >> 2
    n = len(s.encode())
    x = (x + n + (n << 17)) & M
    x ^= x >> 2
    return x
keys = []
for line in sys.stdin:
    p = line.split()
    if len(p) < 8 or not p[0].rstrip(":").isdigit() or p[0] == "0:":
        continue
    name = p[7]
    if p[4] == "LOCAL":
        continue
    if "@" in name:
        n, v = name.split("@", 1)
        name = n + "@@" + v.lstrip("@")
    keys.append(name)
found = [size for size in (8191, 16381, 32749, 65521) if [h(k) % size for k in keys] == sorted(h(k) % size for k in keys)]
print(" ".join(map(str, found)) or "neither", len(keys))
'
}

link 0 || exit 1
cmp -s "$W/k0.ld" "$d/s.ld" && echo "k=0: ld's link is the check's s.ld, byte for byte" || echo "k=0: ld's link is NOT the check's s.ld"
echo "k=0: .dynsym in the order of a table of: $(order "$W/k0.ld")"
lo=0
hi=2000
link $hi || exit 1
echo "k=$hi: .dynsym in the order of a table of: $(order "$W/k$hi.ld")"
case " $(order "$W/k$hi.ld") " in *" 32749 "*) ;; *) echo "k=$hi did not grow the table: no measure"; exit 1 ;; esac
case " $(order "$W/k0.ld") " in *" 32749 "*) echo "k=0 already grown: no measure"; exit 1 ;; esac
while [ $((hi - lo)) -gt 1 ]; do
    mid=$(((lo + hi) / 2))
    link $mid || exit 1
    o=$(order "$W/k$mid.ld")
    echo "k=$mid: $o"
    case " $o " in *" 32749 "*) hi=$mid ;; *) lo=$mid ;; esac
done
echo "$t: least padding that grows ld's table to 32749: $hi; ld's count without it: $((12286 - hi)) ($(ld --version | head -1))"

# Which names ld enters itself, before .dynsym is numbered: each candidate
# is made undefined with -u on top of one padding name short of growing the
# table. A name ld already counts adds nothing and the table stays at 16381;
# a name it does not count is one more, and the table grows. The candidates:
# every name the -pie script assigns, PROVIDE or not, and the ones bfd's ELF
# code makes (docs/self-hosting.md §6.30). A fresh name must grow the table
# and an object's name must not, or the probe means nothing.
ld -pie --verbose | sed -n '/^==================================================/,/^==================================================/p' >"$W/script.ld"
echo "== the -pie script ($(wc -l <"$W/script.ld") lines)"
cat "$W/script.ld"
cands=$({
    grep -oE '(PROVIDE(_HIDDEN)? *\( *)?[A-Za-z_$][A-Za-z0-9_.$]* *=' "$W/script.ld" | sed -E 's/^PROVIDE(_HIDDEN)? *\( *//; s/ *=$//'
    printf '%s\n' _DYNAMIC _GLOBAL_OFFSET_TABLE_ _PROCEDURE_LINKAGE_TABLE_ _TLS_MODULE_BASE_ __ehdr_start __tls_get_addr __dso_handle __GNU_EH_FRAME_HDR _start
} | sort -u)
under=$((hi - 1))
counted=0
for x in grasm_hashcount_control_new $cands main; do
    if ! link $under "$x" ".$x" >"$W/u.log" 2>&1; then
        echo "-u $x: ld fails: $(head -2 "$W/u.log" | tr '\n' ' ')"
        continue
    fi
    o=$(order "$W/k$under.$x.ld")
    case " $o " in
    *" 32749 "*) echo "-u $x: not counted by ld ($o)" ;;
    *" 16381 "*) echo "-u $x: counted by ld ($o)"; case $x in grasm_hashcount_control_new | main) ;; *) counted=$((counted + 1)) ;; esac ;;
    *) echo "-u $x: neither order ($o)" ;;
    esac
    rm -f "$W/k$under.$x.ld"
done
echo "$t: of the candidates, counted by ld: $counted"

# The names ld put in an unstripped link's symbol table that no input
# object's symbol table holds: where the uncounted rest of ld's names may
# show (same link, without -s); and ld's cross-reference table, for the
# names it saw added (--cref).
FLAGS=${FLAGS% -s}
link 0 "" .unstripped >"$W/u.log" 2>&1 || { echo "the unstripped link fails: $(head -2 "$W/u.log" | tr '\n' ' ')"; }
readelf -sW "$W/k0.unstripped.ld" | awk 'NR > 3 && $8 != "" { print $8 }' | sed 's/@.*//' | sort -u >"$W/out.txt"
for o in "$B/start-$t.o" "$d/s.o" "$B/rt-$t.o"; do readelf -sW "$o" | awk 'NR > 3 && $8 != "" { print $8 }'; done | sort -u >"$W/in.txt"
echo "== names in the unstripped link's .symtab that no input object's symbol table holds:"
comm -23 "$W/out.txt" "$W/in.txt" | grep -v '^\.\|^\$' | sed 's/^/  /'
mkdir -p "$RUNNER_TEMP/diag"
if [ "$t" = aarch64-linux ]; then
    ld $FLAGS --cref -Map "$RUNNER_TEMP/diag/map-$t.txt" -dynamic-linker /lib/ld-linux-aarch64.so.1 "$B/start-$t.o" "$d/s.o" "$B/rt-$t.o" \
        /lib/aarch64-linux-gnu/libm.so.6 /lib/aarch64-linux-gnu/libc.so.6 @"$B/defsyms-$t.txt" -o "$W/cref.ld"
else
    ld $FLAGS --cref -Map "$RUNNER_TEMP/diag/map-$t.txt" -dynamic-linker /lib64/ld-linux-x86-64.so.2 -rpath-link /usr/lib/x86_64-linux-gnu "$B/start-$t.o" "$d/s.o" \
        "$B/rt-$t.o" /usr/lib/x86_64-linux-gnu/libm.so.6 /usr/lib/x86_64-linux-gnu/libc.so.6 @"$B/defsyms-$t.txt" -o "$W/cref.ld"
fi
echo "the map with --cref: $(wc -l <"$RUNNER_TEMP/diag/map-$t.txt") lines, uploaded as diag-$t"
rm -rf "$W"
