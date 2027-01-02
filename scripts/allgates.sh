#!/usr/bin/env bash
# Every gate, judged by exit code.
#
# A gate that fails says so in its exit status. Reading its summary line
# instead is how `wasmtest.sh` was reported green while it was exiting 1 over
# four stale committed modules -- the line said "identical: 184 mismatched: 0",
# which was true, and the failure was three lines further down. The same
# mistake in another shape hid nine of eleven `agreetest` failures behind a
# `tail -2`.
#
# So this reads one thing per gate: `$?`. The summary is printed for
# information and is never consulted. Full output goes to a log per gate, named
# on failure.
set -uo pipefail
cd "$(dirname "$0")/.."

# A subset, by name match, so the suite can be run in parts. The whole thing
# takes longer than some runners allow in one go, and the alternative to
# splitting it was a run that gets killed partway and reports nothing.
#
# `./scripts/allgates.sh diff` runs every gate whose name contains "diff".
# Several patterns may be given and a gate matching any of them runs.
#
# A subset run says so on its last line and never says "every gate passed",
# because a partial green quoted as a full one is the mistake this whole
# script exists to prevent.
#
# A pattern that starts with `=` matches the one gate of that name and no
# other: `=gitdiff` runs gitdiff, where `gitdiff` would run gitfilediff too.
# CI's shards name their gates so (scripts/ci/shards.txt), and
# `./scripts/allgates.sh --list` prints every gate's name, in order, and
# runs nothing -- the list scripts/ci/coverage.py holds CI's results to.
#
# `sitefacts` reads other gates' logs to record their figures, and each run
# writes to a fresh `mktemp -d` unless `LOGS` is set. So splitting the suite
# across runs leaves it unable to find them -- it failed with "the crosstest
# gate left no log, so its figure cannot be recorded", which is the gate
# being right. Set `LOGS` to one directory across the slices, or run
# `sitefacts` in the same slice as the gates it reads: difftest, wasmsubset,
# xs3subset, gold, fuzz_laws and depth.
LISTING=
if [ "${1:-}" = --list ]; then
    LISTING=1
    shift
fi
ONLY=("$@")
matches() {
    [ ${#ONLY[@]} -eq 0 ] && return 0
    local pat
    for pat in "${ONLY[@]}"; do
        case "$pat" in
            =*) [ "$1" = "${pat#=}" ] && return 0 ;;
            *) case "$1" in *"$pat"*) return 0 ;; esac ;;
        esac
    done
    return 1
}

if [ -z "$LISTING" ]; then
# The bash the gates run under: each starts `#!/usr/bin/env bash`, so the
# first bash on the PATH, and this script's own. Under bash 3.2 -- macOS's
# /bin/bash, the only one a GitHub runner has -- `"${a[@]}"` of an empty
# array is an unbound variable under `set -u`, and `declare -A` is refused,
# after which a string subscript is read as arithmetic and an unbound word
# in it ends the script with exit 0: the second whole run on CI counted
# playtest and wasmsubset as passing when each had stopped part way
# (docs/self-hosting.md §6.36). A run under it proves nothing, so it stops
# here.
for b in "$BASH" "$(command -v bash)"; do
    v=$("$b" -c 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"' 2>/dev/null)
    if [ -z "$v" ] || [ "${v% *}" -lt 4 ] || { [ "${v% *}" -eq 4 ] && [ "${v#* }" -lt 4 ]; }; then
        echo "bash $b is $(echo "${v:-unknown}" | tr ' ' .): the gates need 4.4 or later (Homebrew's bash first on the PATH)"
        exit 1
    fi
done
# Exported, so a gate can keep what a failure leaves beside its log
# (clidiff's journal section does).
LOGS=${LOGS:-$(mktemp -d)}
export LOGS
mkdir -p "$LOGS"
# The oracles are pinned for the run. Several gates hold ports to CPython's
# standard library, to pip, and to SQLite through Python's sqlite3 module, and
# the ports document the versions they follow: CPython 3.13.1, pip 24.3.1,
# SQLite 3.51.1. On 2026-10-25 a Homebrew upgrade moved all of them at once --
# `python3` to 3.15 (no Pillow), `python3.13` to 3.13.17, pip to 26.2.2,
# SQLite to 3.54.1 -- and twenty-five gates failed on code that had not
# changed. `pycookies`, and `pyurlparse` for a bracketed host, follow 3.13.17
# since 2027-01-02, and the oracles of those two refuse an older Python by
# name. Each pin can be overridden; when the pinned version is not
# installed the gate runs against whatever is, and the line below says so.
PYSHIM=$(mktemp -d)
PY3=${GRASM_PYTHON3:-python3.14}
command -v "$PY3" >/dev/null 2>&1 && ln -s "$(command -v "$PY3")" "$PYSHIM/python3"
PY313=${GRASM_PYTHON313:-/opt/homebrew/Cellar/python@3.13/3.13.1/bin/python3.13}
[ -x "$PY313" ] && ln -s "$PY313" "$PYSHIM/python3.13"
export PATH="$PYSHIM:$PATH"
# pip 24.3.1 is the wheel CPython 3.13.1 bundles for ensurepip.
PIPWHL=${GRASM_PIP_ORACLE:-$(dirname "$(dirname "$PY313")")/Frameworks/Python.framework/Versions/3.13/lib/python3.13/ensurepip/_bundled/pip-24.3.1-py3-none-any.whl}
[ -f "$PIPWHL" ] && export PYTHONPATH="$PIPWHL${PYTHONPATH:+:$PYTHONPATH}"
# The SQLite library goes by name rather than as DYLD_LIBRARY_PATH: macOS
# strips DYLD_* from the environment of every protected binary it starts, and
# the gate scripts start through /usr/bin/env, so the variable never reached
# the oracle. b54_diff.py sets it on the oracle process itself.
SQLITELIB=${GRASM_SQLITE_ORACLE:-/opt/homebrew/Cellar/sqlite/3.51.1/lib}
[ -d "$SQLITELIB" ] && export GRASM_SQLITE_ORACLE="$SQLITELIB"
echo "oracles: python3 $(python3 -c 'import sys; print(sys.version.split()[0])' 2>/dev/null)," \
    "python3.13 $(python3.13 -c 'import sys; print(sys.version.split()[0])' 2>/dev/null)," \
    "pip $(python3.13 -c 'import pip; print(pip.__version__)' 2>/dev/null)," \
    "sqlite $(DYLD_LIBRARY_PATH=${GRASM_SQLITE_ORACLE:-} python3.13 -c 'import sqlite3; print(sqlite3.sqlite_version)' 2>/dev/null)," \
    "java $(java -version 2>&1 | sed -n 's/.*version "\([^"]*\)".*/\1/p' | head -1 | grep . || echo none)," \
    "go $(go version 2>/dev/null | awk '{print $3}' | grep . || echo none)," \
    "node $(node --version 2>/dev/null || echo none)," \
    "$(openssl version 2>/dev/null)"
# The commands the suite holds (docs/self-hosting.md §6.36, decisions (Q2)
# and (Q10)): GRASM the command under test; RUST_FINAL the Rust reference
# (`scripts/rustfinal.sh`'s kit, each file checked against
# `scripts/lib/rust-final.sha256` by the gates that read it); STAGE0 what
# builds stage 1 (the kit's command until part six's pinned release). Named
# here with their SHA-256s. A command under test with no reference would make
# every gate that compares with Rust compare it with itself, so that stops
# the run before its first gate.
[ -n "${GRASM:-}" ] && export GRASM
[ -n "${RUST_FINAL:-}" ] && export RUST_FINAL
if [ -z "${STAGE0:-}" ] && [ -n "${RUST_FINAL:-}" ]; then
    STAGE0="$RUST_FINAL/grasm"
fi
[ -n "${STAGE0:-}" ] && export STAGE0
for v in GRASM RUST_FINAL STAGE0; do
    eval "val=\${$v:-}"
    if [ -z "$val" ]; then
        echo "$v: unset"
    elif [ -f "$val" ]; then
        echo "$v: $val sha256 $(shasum -a 256 "$val" | cut -d' ' -f1)"
    elif [ -f "$val/grasm" ]; then
        echo "$v: $val (grasm sha256 $(shasum -a 256 "$val/grasm" | cut -d' ' -f1))"
    else
        echo "$v: $val (missing)"
    fi
done
if [ -n "${GRASM:-}" ] && [ -z "${RUST_FINAL:-}" ] &&
    [ "$(cd "$(dirname "$GRASM")" 2>/dev/null && pwd -P)/$(basename "$GRASM")" != "$(pwd -P)/target/release/grasm" ]; then
    echo "GRASM names a command and RUST_FINAL is unset: the gates that hold the Grasm"
    echo "toolchain to the Rust one would compare GRASM with itself. Name the reference"
    echo "with RUST_FINAL (scripts/rustfinal.sh), or leave GRASM unset."
    exit 1
fi
# Whether the Rust toolchain is on the PATH: part four's exit is a run with
# neither, and a green run with them is never quoted as that.
TOOLCHAIN=$(for t in cargo rustc; do command -v "$t" >/dev/null 2>&1 && printf '%s ' "$t"; done)
# What git did not track before the run, so the `litter` gate can tell what
# the run itself left behind.
git ls-files --others --exclude-standard | sort > "$LOGS/untracked-before.txt"
# And what sits at the top of the checkout: git lists no empty directory,
# and two conformance programs left two empty ones at the root for weeks.
ls -A | sort > "$LOGS/top-before.txt"
fi
failed=0
ran=0
skipped=0
notrun=0
xfailed=0
declare -a FAILED=()
declare -a NOTRUN=()
declare -a XFAILED=()
# Gates expected to fail, by name, each with its reason: never a blanket skip.
# One runs and keeps its log like any other; failing, it is counted apart and
# said so; passing, it is a failure of the run, so that the list cannot outlive
# its reason. Nothing joins it without the coordinator's word.
EXPECTED_FAIL=(selfperf)
expected_why() {
    case "$1" in
    selfperf) echo "the bar of docs/self-hosting.md §6.31 (4b), part five's (§6.36)" ;;
    esac
}
expected() {
    local e
    for e in "${EXPECTED_FAIL[@]}"; do [ "$e" = "$1" ] && return 0; done
    return 1
}

# Runs one gate and reports it. `$1` is the label, the rest is the command.
run_gate() {
    local name="$1"; shift
    if [ -n "$LISTING" ]; then
        echo "$name"
        return 0
    fi
    if ! matches "$name"; then
        skipped=$((skipped + 1))
        return 0
    fi
    ran=$((ran + 1))
    local log="$LOGS/$name.log"
    printf '%-16s ' "$name"
    if "$@" >"$log" 2>&1; then
        # The last whole line carrying two or more counts, for information
        # only. Matching the counts themselves cut "not compiled: 0" down to
        # "compiled: 0", which says the opposite of what the gate found -- and
        # a runner built so a summary cannot mislead should not print a
        # misleading summary of its own.
        local note
        note=$(grep -hE '[a-z-]+: [0-9]+.*[a-z-]+: [0-9]+' "$log" | tail -1)
        if expected "$name"; then
            echo "UNEXPECTED PASS  ${note:-ok} -- take $name off EXPECTED_FAIL in scripts/allgates.sh"
            failed=$((failed + 1))
            FAILED+=("$name")
            return 0
        fi
        echo "PASS  ${note:-ok}"
    else
        local code=$?
        # 77 is a gate saying it could not run here -- the Linux gates when
        # the OrbStack machine is not there (scripts/lib/linux.sh) -- which
        # is neither a pass nor a failure, and is counted as neither.
        if [ "$code" = 77 ]; then
            echo "NOT RUN  $(tail -1 "$log")"
            notrun=$((notrun + 1))
            NOTRUN+=("$name")
            return 0
        fi
        if expected "$name"; then
            echo "EXPECTED FAIL  (exit $code) $log -- $(expected_why "$name")"
            xfailed=$((xfailed + 1))
            XFAILED+=("$name")
            return 0
        fi
        echo "FAIL  (exit $code) $log"
        failed=$((failed + 1))
        FAILED+=("$name")
    fi
}

run_gate difftest      scripts/difftest.sh
run_gate leakcheck     scripts/leakcheck.sh
run_gate usecheck      scripts/usecheck.sh
run_gate agreetest     scripts/agreetest.sh
run_gate nativegaps    scripts/nativegaps.sh
run_gate tirtest       scripts/tirtest.sh
run_gate tirinterp     scripts/tirinterp.sh
run_gate tirccall      python3 scripts/tirinterp_ccall.py --check
run_gate s3subset      scripts/s3subset.sh
run_gate encodetest    scripts/encodetest.sh
run_gate encodetest_x64 scripts/encodetest_x64.sh
run_gate xs3subset     scripts/xs3subset.sh
run_gate objtest_x64   scripts/objtest_x64.sh
run_gate ra_check_x64  scripts/ra_check_x64.sh
run_gate xrtswap       scripts/xrtswap.sh
run_gate linkdiff_x64  scripts/linkdiff_x64.sh
run_gate fuzz_x64      scripts/fuzz_x64.sh
run_gate objtest_elf   scripts/objtest_elf.sh
run_gate elfsubset     scripts/elfsubset.sh
run_gate elfrtswap     scripts/elfrtswap.sh
run_gate linkdiff_elf  scripts/linkdiff_elf.sh
run_gate objtest       scripts/objtest.sh
run_gate ra_check      scripts/ra_check.sh
run_gate s3rc          scripts/s3rc.sh
run_gate s3controls    scripts/s3controls.sh
run_gate x64controls   scripts/x64controls.sh
run_gate elfcontrols   scripts/elfcontrols.sh
run_gate linktest      scripts/linktest.sh
run_gate linkdiff      scripts/linkdiff.sh
run_gate linkcontrols  scripts/linkcontrols.sh
run_gate rtlayout      scripts/rtlayout.sh
run_gate rtswap        scripts/rtswap.sh
run_gate fuzz_rtfmt    scripts/fuzz_rtfmt.sh
run_gate fuzz_rtmath   scripts/fuzz_rtmath.sh
run_gate fuzz_rtrelease scripts/fuzz_rtrelease.sh
run_gate fuzz_rtmaps   scripts/fuzz_rtmaps.sh
run_gate fuzz_rteq     scripts/fuzz_rteq.sh
run_gate fuzz_rtshow   scripts/fuzz_rtshow.sh
run_gate fuzz_rtstructs scripts/fuzz_rtstructs.sh
run_gate fuzz_rtrefs   scripts/fuzz_rtrefs.sh
run_gate fuzz_rtbytes  scripts/fuzz_rtbytes.sh
run_gate fuzz_rtlists  scripts/fuzz_rtlists.sh
run_gate fuzz_rtstrings scripts/fuzz_rtstrings.sh
run_gate fuzz_rtcase   scripts/fuzz_rtcase.sh
run_gate fuzz_rtparse  scripts/fuzz_rtparse.sh
run_gate fuzz_rttasks  scripts/fuzz_rttasks.sh
run_gate fuzz_rtout    scripts/fuzz_rtout.sh
run_gate fuzz_rtsys    scripts/fuzz_rtsys.sh
run_gate spawntest     scripts/spawntest.sh
run_gate fuzz_rtpar    scripts/fuzz_rtpar.sh
run_gate rtcontrols    scripts/rtcontrols.sh
run_gate rtdialect     scripts/rtdialect.sh
run_gate rtdialectcontrols scripts/rtdialectcontrols.sh
run_gate rtlint        scripts/rtlint.sh
run_gate tokentest     scripts/tokentest.sh
run_gate asttest       scripts/asttest.sh
run_gate parsediag     scripts/parsediag.sh
run_gate frontcontrols scripts/frontcontrols.sh
run_gate loaddiff      scripts/loaddiff.sh
run_gate tomldiff      scripts/tomldiff.sh
run_gate tirdiff       scripts/tirdiff.sh
run_gate tirrefuse     scripts/tirrefuse.sh
run_gate frontsmoke    scripts/frontsmoke.sh
run_gate tircontrols   scripts/tircontrols.sh
run_gate diagdiff      scripts/diagdiff.sh
run_gate latetest      scripts/latetest.sh
run_gate erasetest     scripts/erasetest.sh
run_gate writetable    python3 scripts/writetable.py
run_gate rowtable      python3 scripts/rowtable.py
run_gate partest       scripts/partest.sh
run_gate diagcontrols  scripts/diagcontrols.sh
run_gate querytest     scripts/querytest.sh
run_gate fixpoint      scripts/fixpoint.sh
run_gate stagediff     scripts/stagediff.sh
run_gate fixpointcontrols scripts/fixpointcontrols.sh
run_gate clidiff       scripts/clidiff.sh
run_gate clicontrols   scripts/clicontrols.sh
run_gate reprotest     scripts/reprotest.sh
# S9 part one (docs/self-hosting.md §6.32): the stage-2 archive for each
# macOS host, built and checked on it -- arm64 natively, x86-64 under
# Rosetta -- and the runtime's OS numbers against the C library's headers.
# The Linux archives are checked on CI (.github/workflows/stage2.yml).
run_gate elfrtlayout   scripts/elfrtlayout.sh
run_gate hostarm64     scripts/hostgate.sh aarch64-apple-darwin
run_gate hostx64       scripts/hostgate.sh x86_64-apple-darwin
# S9 part two (docs/self-hosting.md §6.33): the stage-2 release built twice
# in two directories is the same bytes, stage 0 included; and rebuilt by T1
# through `ddc`, with its three controls. T2 and T3 run on CI on every run of
# the stage-2 release path, and here before a release (`scripts/ddcgate.sh
# t1 t2 t3`).
run_gate reproarchive  scripts/reproarchive.sh
run_gate ddc           scripts/ddcgate.sh t1
run_gate brokertest    scripts/broker_test.sh
run_gate audiodiff     scripts/audio_diff.sh
run_gate mixertest     scripts/mixer_test.sh
run_gate langdiff      scripts/lang_diff.sh
run_gate lang2diff     scripts/lang2_diff.sh
run_gate replaytest    scripts/replaytest.sh
run_gate wasmsubset    scripts/wasmsubset.sh
run_gate playtest      scripts/playtest.sh
run_gate encodetest_wasm scripts/encodetest_wasm.sh
run_gate fuzz_wasmmath scripts/fuzz_wasmmath.sh
run_gate wasmcontrols  scripts/wasmcontrols.sh
run_gate gatecheck     scripts/gatecheck.sh
# S9 part four (docs/self-hosting.md §6.36): the Rust reference and its
# controls; the specification's conformance suite and the kernel check, off
# cargo; and the bar of §6.31 (4b), expected to fail until part five. The
# retired -- inctest (decision (2)), crosstest (for xs3subset), wasmtest (for
# wasmsubset and playtest), gfmttest (for fmttest, the stage-2 command's fmt
# being tools/gfmt) -- are gone from here, and clippy and unittests run in
# ci.yml's Rust job until part six removes the crates.
run_gate rustfinal     scripts/rustfinaltest.sh
run_gate minostest     scripts/minostest.sh
run_gate conformance   python3 scripts/conformance.py
run_gate kernel        python3 scripts/kernel.py
run_gate selfperf      scripts/selfperf.sh
run_gate fmttest       scripts/fmttest.sh
run_gate linttest      scripts/linttest.sh
run_gate grammar       python3 scripts/grammar.py --check
run_gate sdltest       scripts/sdltest.sh
run_gate jpegtest      scripts/jpegtest.sh
run_gate fonttest      scripts/fonttest.sh
run_gate tifftest      scripts/tifftest.sh
run_gate blake3test    scripts/blake3test.sh
run_gate imagetest     scripts/imagetest.sh
run_gate zstdtest      scripts/zstdtest.sh
run_gate rontest       scripts/rontest.sh
run_gate webptest      scripts/webptest.sh
run_gate rmcptest      scripts/rmcptest.sh
run_gate pngwrite      scripts/pngwritetest.sh
run_gate xxhashtest    scripts/xxhashtest.sh
run_gate tiffwrite     scripts/tiffwritetest.sh
run_gate multisearch   scripts/multisearchtest.sh
run_gate walkdirtest   scripts/walkdirtest.sh
run_gate tempdirtest   scripts/tempdirtest.sh
run_gate gostddiff     scripts/gostd_diff.sh
run_gate pubkeydiff    scripts/pubkey_diff.sh
run_gate pqcdiff       scripts/pqc_diff.sh
run_gate gostd2diff    scripts/gostd2_diff.sh
run_gate packetdiff    scripts/packet_diff.sh
run_gate graphdiff     scripts/graph_diff.sh
run_gate dsdiff        scripts/ds_diff.sh
run_gate ds2diff       scripts/ds2_diff.sh
run_gate b28diff       scripts/b28_diff.sh
run_gate numdiff       scripts/num_diff.sh
run_gate b18diff       scripts/b18_diff.sh
run_gate gitdiff       scripts/git_diff.sh
run_gate caldiff       scripts/cal_diff.sh
run_gate sigdiff       scripts/sig_diff.sh
run_gate cjkdiff       scripts/cjk_diff.sh
run_gate packet4diff   scripts/packet4_diff.sh
run_gate b28bdiff      scripts/b28b_diff.sh
run_gate b28cdiff      scripts/b28c_diff.sh
run_gate b29diff       scripts/b29_diff.sh
run_gate b30diff       scripts/b30_diff.sh
run_gate b31diff       scripts/b31_diff.sh
run_gate b32diff       scripts/b32_diff.sh
run_gate b33diff       scripts/b33_diff.sh
run_gate b34diff       scripts/b34_diff.sh
run_gate b35diff       scripts/b35_diff.sh
run_gate b36diff       scripts/b36_diff.sh
run_gate b37diff       scripts/b37_diff.sh
run_gate b38diff       scripts/b38_diff.sh
run_gate b39diff       scripts/b39_diff.sh
run_gate b40diff       scripts/b40_diff.sh
run_gate b41diff       scripts/b41_diff.sh
run_gate b42diff       scripts/b42_diff.sh
run_gate b43diff       scripts/b43_diff.sh
run_gate b44diff       scripts/b44_diff.sh
run_gate b45diff       scripts/b45_diff.sh
run_gate b46diff       scripts/b46_diff.sh
run_gate b47diff       scripts/b47_diff.sh
run_gate b48diff       scripts/b48_diff.sh
run_gate b49diff       scripts/b49_diff.sh
run_gate b50diff       scripts/b50_diff.sh
run_gate b51diff       scripts/b51_diff.sh
run_gate b52diff       scripts/b52_diff.sh
run_gate b53diff       scripts/b53_diff.sh
run_gate b54diff       scripts/b54_diff.sh
run_gate b55diff       scripts/b55_diff.sh
run_gate b56diff       scripts/b56_diff.sh
run_gate b57diff       scripts/b57_diff.sh
run_gate b58diff       scripts/b58_diff.sh
run_gate b59diff       scripts/b59_diff.sh
run_gate b60diff       scripts/b60_diff.sh
run_gate b61diff       scripts/b61_diff.sh
run_gate b62diff       scripts/b62_diff.sh
run_gate grasmwire     scripts/grasmwire_e2e.sh
run_gate cryptodiff    scripts/crypto_diff.sh
run_gate certdiff      scripts/cert_diff.sh
run_gate tlsdiff       scripts/tls_diff.sh
run_gate tlschaindiff  scripts/tls_chain_diff.sh
run_gate tlscontrols   scripts/tlscontrols.sh
run_gate httpsdiff     scripts/https_diff.sh
run_gate h2diff        scripts/h2_diff.sh
run_gate uritdiff      scripts/urit_diff.sh
run_gate patchdiff     scripts/patch_diff.sh
run_gate segmentdiff   scripts/segment_diff.sh
run_gate normdiff      scripts/normalise_diff.sh
run_gate bip39diff     scripts/bip39_diff.sh
run_gate sfdiff        scripts/sf_diff.sh
run_gate linebreakdiff scripts/linebreak_diff.sh
run_gate gitconfigdiff  scripts/gitconfig_diff.sh
run_gate netrcdiff      scripts/netrc_diff.sh
run_gate knownhostsdiff scripts/known_hosts_diff.sh
run_gate ipv6diff       scripts/ipv6_diff.sh
run_gate purldiff       scripts/purl_diff.sh
run_gate rpmvercmpdiff  scripts/rpm_vercmp_diff.sh
run_gate gemdiff        scripts/gem_version_diff.sh
run_gate sniffdiff      scripts/sniff_diff.sh
run_gate cpiodiff       scripts/cpio_diff.sh
run_gate checksumdiff   scripts/checksum_diff.sh
run_gate mimeworddiff   scripts/mimeword_diff.sh
run_gate addressdiff    scripts/address_diff.sh
run_gate mboxdiff       scripts/mbox_diff.sh
run_gate wsserverdiff  scripts/wsserver_diff.sh
run_gate respdiff      scripts/resp_diff.sh
run_gate structdiff     scripts/struct_diff.sh
run_gate encodingdiff   scripts/encoding_diff.sh
run_gate md5diff        scripts/md5_diff.sh
run_gate enc4diff       scripts/enc4_diff.sh
run_gate closematchdiff scripts/closematch_diff.sh
run_gate compressdiff   scripts/compress_diff.sh
run_gate damaged        scripts/damaged.sh
run_gate unixcryptdiff  scripts/unixcrypt_diff.sh
run_gate sshkeydiff     scripts/sshkey_diff.sh
run_gate japanesediff   scripts/japanese_diff.sh
run_gate iso3166diff    scripts/iso3166_diff.sh
run_gate mersennediff   scripts/mersenne_diff.sh
run_gate gettextdiff    scripts/gettext_diff.sh
run_gate picklediff     scripts/pickle_diff.sh
run_gate formatspecdiff scripts/formatspec_diff.sh
run_gate xmlrpcdiff     scripts/xmlrpc_diff.sh
run_gate difftextdiff   scripts/difftext_diff.sh
run_gate floatreprdiff  scripts/shortestfloat_diff.sh
run_gate idnadiff       scripts/idna_diff.sh
run_gate encoding5diff  scripts/encoding5_diff.sh
run_gate gitfilediff    scripts/git_diff.sh
run_gate prepdiff       scripts/prep_diff.sh
run_gate paramdiff      scripts/param_diff.sh
run_gate gitsigndiff    scripts/gitsign_diff.sh
run_gate signingdiff    scripts/signing_diff.sh
run_gate repodiff       scripts/repo_diff.sh
run_gate dbcsdiff       scripts/dbcs_diff.sh
run_gate text2diff      scripts/text2_diff.sh
run_gate net3diff       scripts/net3_diff.sh
run_gate pydatadiff     scripts/pydata_diff.sh
run_gate gitwirediff    scripts/gitwire_diff.sh
run_gate unixdiff       scripts/unix_diff.sh
run_gate kvcrash       scripts/kvstore_crash.sh
run_gate zlibdiff      scripts/zlib_diff.sh
run_gate casefolddiff  scripts/casefold_diff.sh
run_gate wasmdiff      scripts/wasm_diff.sh
run_gate asminterop    scripts/asm_interop.sh
run_gate gitinterop    scripts/git_interop.sh
run_gate northstar     scripts/northstar.sh
run_gate depth         scripts/depthtest.sh
run_gate deepshape     scripts/deepshape.sh
run_gate bigio         scripts/bigio.sh
run_gate panics        scripts/panictest.sh
run_gate gold          ProjectGold/run.sh
run_gate findings      scripts/findings_index.sh --check

for f in scripts/fuzz_*.py; do
    run_gate "$(basename "$f" .py)" python3 "$f"
done

# The site states what the gates found. Rather than let somebody retype a
# figure, the run that proved it writes it down and the site is regenerated
# from that record, so a number on the page is the last green run's or the
# page does not build. Last, because there is nothing to record until the
# gates above have finished.
site_facts() {
    python3 - "$LOGS" <<'FACTS'
import datetime, json, os, re, sys

logs = sys.argv[1]
# gate log -> (the site's name for it, the count that gate's summary prints)
# (`wasmtest` and `crosstest` were retired by S9 part four, docs/self-hosting.md
# §6.36: their figures come from their successors, `wasmsubset` and
# `xs3subset`.)
WANT = {
    "difftest":   [("corpus", r"\bidentical: ([0-9]+)")],
    "wasmsubset": [("wasm_ok", r"\bas grasm run: ([0-9]+)"), ("wasm_skip", r"\b([0-9]+) set aside")],
    "xs3subset":  [("cross", r"\bidentical: ([0-9]+)")],
    "gold":       [("agreeing", r"\bagreeing: ([0-9]+)")],
    "fuzz_laws":  [("laws", r"\blaws: ([0-9]+)")],
    "depth":      [("depth_cap", r"\bcapacity: ([0-9]+)")],
}
out = {}
for gate, wants in sorted(WANT.items()):
    path = os.path.join(logs, gate + ".log")
    if not os.path.exists(path):
        print(f"the {gate} gate left no log, so its figure cannot be recorded")
        sys.exit(1)
    text = open(path).read()
    for key, field in wants:
        hit = re.findall(field, text)
        if not hit:
            print(f"the {gate} gate no longer prints what {field!r} reads. Writing the")
            print("site from this run would state a figure nobody measured.")
            sys.exit(1)
        out[key] = int(hit[-1])
        # The date this figure was taken, because the file carried none and
        # the one written in September was still being read in October --
        # under a page claiming every number came from the run that proved
        # it. `scripts/site.py` prints this beside the figure.
        out.setdefault("taken", {})[key] = datetime.date.today().isoformat()
os.makedirs("site", exist_ok=True)
with open("site/facts.json", "w") as f:
    json.dump(out, f, indent=2, sort_keys=True)
    f.write("\n")
print("   ".join(f"{k}: {v}" for k, v in sorted(out.items()) if k != "taken"))
FACTS
}

# A gate that writes into the checkout. `pngwrite-demo` and `tiffwrite-demo`
# wrote 31 images into the repository root whenever a gate ran them with no
# arguments, and a commit that staged everything published them. A file
# created by hand while the suite runs shows up here too; that is a false
# alarm worth reading rather than a reason to look less.
litter() {
    git ls-files --others --exclude-standard | sort > "$LOGS/untracked-after.txt"
    local new
    new=$(comm -13 "$LOGS/untracked-before.txt" "$LOGS/untracked-after.txt")
    ls -A | sort > "$LOGS/top-after.txt"
    local entry
    for entry in $(comm -13 "$LOGS/top-before.txt" "$LOGS/top-after.txt"); do
        # Ignored paths (target/, a build's cache) are allowed to appear.
        git check-ignore -q "$entry" || new="$new
$entry/"
    done
    new=$(printf '%s\n' "$new" | sed '/^$/d' | sort -u)
    if [ -n "$new" ]; then
        echo "files that appeared in the checkout during this run:"
        echo "$new" | sed 's/^/  /'
        return 1
    fi
    echo "new untracked files: 0"
}
run_gate litter litter

if [ "$failed" -eq 0 ]; then
    run_gate sitefacts site_facts
    run_gate site      python3 scripts/site.py
fi
[ -n "$LISTING" ] && exit 0

echo
# The gates' in-place reruns: a native program written over an old file's
# inode and killed by the system's code signing, run again from a fresh
# inode by `scripts/lib/inplace.py` (docs/self-hosting.md §6.34). Counted
# across every log, for information: a rerun killed again is the gate's own
# failure, and a kill of a file nothing wrote over in place reopens the
# investigation.
reruns=$(cat "$LOGS"/*.log 2>/dev/null | grep -c '^inplace: ')
echo "in-place reruns across the gates' logs: $reruns"
# The whole suite runs on CI too, in shards (.github/workflows/allgates.yml,
# docs/self-hosting.md §6.36, the decision of 2026-12-19); scripts/cigates.sh
# is the quick subset.
if [ ${#ONLY[@]} -gt 0 ]; then
    echo "a subset of the suite: CI runs the whole of it in the shards scripts/ci/shards.txt names"
else
    echo "the whole suite; CI runs it in the shards scripts/ci/shards.txt names"
fi
if [ -n "$TOOLCHAIN" ]; then
    echo "on the PATH for this run: $TOOLCHAIN-- not the no-toolchain run of S9 part four"
else
    echo "on the PATH for this run: neither cargo nor rustc"
fi
if [ "$xfailed" -gt 0 ]; then
    for e in "${XFAILED[@]}"; do echo "expected to fail, and failed: $e -- $(expected_why "$e")"; done
fi
if [ "$failed" -gt 0 ]; then
    echo "$failed gate(s) failed: ${FAILED[*]}"
    echo "logs under $LOGS"
    exit 1
fi
if [ "$ran" -eq 0 ]; then
    # Nothing matched, which is a typo in the pattern and not a pass.
    echo "no gate matched ${ONLY[*]}, so nothing ran"
    exit 1
fi
if [ "$notrun" -gt 0 ]; then
    # Never "every gate passed" while one did not run.
    echo "$((ran - notrun)) gate(s) passed; $notrun did not run here: ${NOTRUN[*]}"
    [ "$skipped" -gt 0 ] && echo "and $skipped skipped by ${ONLY[*]} — this is a subset"
    echo "the whole suite is $((ran + skipped)) gates"
    exit 0
fi
if [ "$skipped" -gt 0 ]; then
    echo "$ran gate(s) passed, $skipped skipped by ${ONLY[*]} — this is a subset"
    echo "the whole suite is $((ran + skipped)) gates"
    exit 0
fi
# The count comes from here and not from counting `run_gate` lines. Fifteen
# of the gates come out of a loop over `scripts/fuzz_*.py`, so a grep for
# the call sees one where there are fifteen -- which is how this was being
# quoted as 110 when it is 123.
if [ "$xfailed" -gt 0 ]; then
    echo "every gate passed but the $xfailed expected to fail (${XFAILED[*]}) — $ran of them"
    exit 0
fi
echo "every gate passed — $ran of them"
