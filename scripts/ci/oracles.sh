#!/usr/bin/env bash
# The outside programs a shard's gates compare with, installed on a
# macos-latest runner and pinned as the local run pins them (scripts/
# allgates.sh's first line; docs/self-hosting.md §6.36, the decision of
# 2026-12-19). The workflow's setup actions have put Python 3.13 and 3.14,
# Node, and for `oracles` Java 17 and Go on the PATH; this does the rest,
# by profile (scripts/ci/shards.txt):
#
#   base     every shard: Pillow, fontTools and scapy for python3 (3.14), pip
#            for python3.13 as the local run has it, SDL2 (the corpus's
#            three programs that link a system library, and clidiff's
#            journal section), and a directory first on the PATH that names
#            the system's perl 5.34, ruby 2.6, tclsh and jq 1.7.1 -- the
#            versions the oracles were written against -- over the image's
#            newer ones, GNU coreutils' timeout and its kin by their plain
#            names, and Homebrew's bash 5 (the image's only bash is 3.2)
#   llvm     Homebrew's llvm@21, at the path encodetest_wasm and
#            wasmcontrols read
#   sysroot  nothing here: the workflow unpacks the Linux runners' sysroots
#            for reproarchive and ddc
#   ld1115   nothing here: the workflow runs the shard on macos-15 with
#            Xcode 16.2 selected, whose ld-1115.7.3 and SDK 15.2 are the ones
#            compiler/link's layout follows (scripts/ci/coverage.py, RUNNERS)
#   oracles  the rest of the leaf gates' references: llvm@21, OpenSSL 3 (its
#            libcrypto, in process) and 4 (the command), SQLite, Lua, xz,
#            zstd, ffmpeg, tshark, SBCL, lz4, the Go modules the Go oracles
#            build from (downloaded once here, then read with GOPROXY=off),
#            and a venv with mcp and xxhash (MCP_PYTHON)
#
#   scripts/ci/oracles.sh <profile>[,<profile>]
#
# Settings for the later steps go to $GITHUB_ENV and $GITHUB_PATH; every
# version is printed.
set -euo pipefail
cd "$(dirname "$0")/../.."
PROFILES=",${1:-base},"
has() { [[ "$PROFILES" == *",$1,"* ]]; }
ENVF=${GITHUB_ENV:-/dev/null}
PATHF=${GITHUB_PATH:-/dev/null}
export HOMEBREW_NO_INSTALL_CLEANUP=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1
brewget() {
    local f
    for f in "$@"; do
        brew list --versions "$f" >/dev/null 2>&1 || brew install --quiet "$f"
    done
}

# base
# Rosetta, which the x86-64 gates run their programs under (hostx64,
# xrtswap, fuzz_x64, x64controls): installed if the image lacks it, so
# that hostgate's "no Rosetta" is never the runner's doing.
if ! arch -x86_64 /usr/bin/true 2>/dev/null; then
    sudo softwareupdate --install-rosetta --agree-to-license
fi
python3.14 -m pip install --quiet --disable-pip-version-check pillow==12.2.0 fonttools==4.63.0 scapy==2.7.0
python3.13 -m pip install --quiet --disable-pip-version-check pip==26.2.2
brewget sdl2
SHIM="$RUNNER_TEMP/oracle-shim"
mkdir -p "$SHIM"
ln -sf /usr/bin/perl "$SHIM/perl"
ln -sf /usr/bin/ruby "$SHIM/ruby"
ln -sf /usr/bin/tclsh "$SHIM/tclsh"
# And the system's jq, 1.7.1, which b55's jq formats and b61 follow: the
# image puts Homebrew's jq 1.8.2 before /usr/bin, and in the second whole
# run b55 disagreed with it in 829 of 84,000 lines.
if [ -x /usr/bin/jq ]; then ln -sf /usr/bin/jq "$SHIM/jq"; fi
# GNU coreutils by their plain names, as this Mac has them in
# /opt/homebrew/bin (only these; sed, date and the rest stay BSD): clidiff's
# dap and lsp sections, mixer_test, walkdirtest and lib/linux.sh call
# `timeout`, and the second whole run's clidiffH shard failed every dap
# session with "timeout: command not found" -- the runner has coreutils only
# under their g names, if at all.
brewget coreutils
CU="$(brew --prefix coreutils)/bin"
for t in timeout nproc shuf tac stdbuf b2sum base32 basenc numfmt factor ptx shred; do
    if [ -x "$CU/g$t" ]; then ln -sf "$CU/g$t" "$SHIM/$t"; fi
done
"$SHIM/timeout" --version | head -1
# Bash 5, as this Mac has it first on the PATH, for every gate's
# `#!/usr/bin/env bash`: the image's only bash is /bin/bash 3.2, and the
# second whole run's gates ran under it. There `"${a[@]}"` of an empty array
# is an unbound variable under `set -u` (linkdiff and linkdiff_x64 stopped
# on it), and `declare -A` is refused, after which a string subscript is
# read as arithmetic and its unbound word ends the script with exit 0 --
# playtest and wasmsubset stopped part way and were counted as passing. In
# the shim directory, first on the PATH of every later step, so `bash` and
# `env bash` are this one whatever else the image puts before /bin.
brewget bash
ln -sf "$(brew --prefix bash)/bin/bash" "$SHIM/bash"
"$SHIM/bash" -c 'echo "bash $BASH_VERSION"'
echo "$SHIM" >>"$PATHF"
echo "GRASM_PYTHON3=$(command -v python3.14)" >>"$ENVF"
echo "GRASM_PYTHON313=$(command -v python3.13)" >>"$ENVF"

if has llvm || has oracles; then
    brewget llvm@21
fi
if has oracles; then
    # SBCL, the Common Lisp b56, b60 and b61 compare with, which the image
    # lacks ("sbcl is required" in the second whole run), and lz4, b47's,
    # which the image's readme does not list.
    brewget openssl@3 openssl@4 sqlite lua xz zstd ffmpeg wireshark sbcl lz4
    echo "$(brew --prefix openssl@4)/bin" >>"$PATHF"
    echo "GRASM_SQLITE_ORACLE=$(brew --prefix sqlite)/lib" >>"$ENVF"
    # The Go oracles' modules, into the module cache, so that the gates'
    # GOPROXY=off builds find every one.
    for d in scripts/lib/gomods scripts/lib/b47/gob scripts/lib/b58/tools; do
        (cd "$d" && GOFLAGS=-mod=mod go mod download)
    done
    python3.14 -m venv "$RUNNER_TEMP/mcpvenv"
    "$RUNNER_TEMP/mcpvenv/bin/pip" install --quiet --disable-pip-version-check mcp==2.3.0 xxhash==4.0.1
    echo "MCP_PYTHON=$RUNNER_TEMP/mcpvenv/bin/python" >>"$ENVF"
fi

# What the gates will meet.
export PATH="$SHIM:$PATH"
has oracles && export PATH="$(brew --prefix openssl@4)/bin:$PATH"
v() { printf '%-12s %s\n' "$1" "$("${@:2}" 2>&1 | head -1)"; }
v macos sw_vers -productVersion
v bash sh -c 'echo "$(command -v bash): $(bash -c '\''echo $BASH_VERSION'\'')"'
v rosetta sh -c 'arch -x86_64 /usr/bin/true && echo "runs x86-64 programs"'
v python3.14 python3.14 --version
v python3.13 python3.13 --version
v pip3.13 python3.13 -m pip --version
v node node --version
v perl perl -e 'print "perl $^V\n"'
v ruby ruby --version
v tclsh sh -c 'echo "puts [info patchlevel]" | tclsh'
v jq sh -c 'echo "$(command -v jq): $(jq --version)"'
v sdl2 brew list --versions sdl2
if has llvm || has oracles; then v llvm-mc "$(brew --prefix llvm@21)/bin/llvm-mc" --version; fi
if has oracles; then
    v java java -version
    v go go version
    v openssl openssl version
    v libcrypto3 brew list --versions openssl@3
    v sqlite brew list --versions sqlite
    v lua lua -v
    v xz xz --version
    v zstd zstd --version
    v ffprobe ffprobe -version
    v tshark tshark --version
    v sbcl sbcl --version
    v lz4 lz4 --version
    v mcp "$RUNNER_TEMP/mcpvenv/bin/python" -c 'import mcp, xxhash; print("mcp", __import__("importlib.metadata").metadata.version("mcp"), "xxhash", xxhash.VERSION)'
fi
