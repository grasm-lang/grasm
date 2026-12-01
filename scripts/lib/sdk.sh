# The macOS SDK a release's macOS binaries are linked against
# (docs/self-hosting.md §6.33, decisions (R3) and (R9)), as the Linux
# archives' glibc files are named: `compiler/link` reads from the SDK only
# `SDKSettings.json` (its version, which becomes `LC_BUILD_VERSION`'s sdk)
# and libSystem's text stubs -- `usr/lib/libSystem.tbd`, the link to
# `libSystem.B.tbd`, and the `usr/lib/system/*.tbd` it re-exports -- and
# those bytes reach the binaries (libSystem's current version, and through
# both the LC_UUID). So the files are named by one digest in BUILD-INFO,
# carried between CI's jobs (`sdk_pack`), and named by GRASM_SDK wherever a
# release's macOS binary is linked again.
#
# GRASM_SDK, not SDKROOT: the copy holds only what Grasm's linker reads, and
# SDKROOT is the C toolchain's too -- set to the copy, `cc` linking stage 0's
# build scripts stopped at once, "Failed to open property list
# .../MacOSX.sdk/SDKSettings.plist" (CI's run 46549759140). So a carried SDK
# reaches only the Grasm links, each of which the scripts give SDKROOT
# themselves (`scripts/stage2_package.sh`, `scripts/hostcheck.sh`), and
# stage 0 and every `cc` link use the machine's own SDK.
#
# Sourced; no `set -e` here. bash 3.2 (the macOS runners').

# The SDK a release's Grasm links read: GRASM_SDK, else SDKROOT, else
# xcrun's.
sdk_default() {
    if [ -n "${GRASM_SDK:-}" ]; then
        echo "$GRASM_SDK"
    elif [ -n "${SDKROOT:-}" ]; then
        echo "$SDKROOT"
    else
        xcrun --show-sdk-path 2>/dev/null
    fi
}

# The files of SDK `$1` the link reads, relative to it, one a line, sorted.
sdk_files() {
    (cd "$1" && {
        echo SDKSettings.json
        echo usr/lib/libSystem.B.tbd
        ls usr/lib/system/ | LC_ALL=C sort | sed -n 's|^\(.*\.tbd\)$|usr/lib/system/\1|p'
    })
}

# The SDK's version, from SDKSettings.json ("15.2").
sdk_version() {
    printf '%s\n' "$(sed -n 's/.*"Version"[^"]*"\([0-9.]*\)".*/\1/p' "$1/SDKSettings.json" | head -1)"
}

# One SHA-256 for the files the link reads: of the list of each file's
# SHA-256 and name. Empty, and status 1, when a file is missing or
# libSystem.tbd does not lead to libSystem.B.tbd.
sdk_digest() {
    local sdk=$1 f list
    [ -f "$sdk/SDKSettings.json" ] && [ -f "$sdk/usr/lib/libSystem.B.tbd" ] || return 1
    [ "$(cd "$sdk/usr/lib" && cmp -s libSystem.tbd libSystem.B.tbd && echo same)" = same ] || return 1
    list=$(sdk_files "$sdk" | while read -r f; do
        (cd "$sdk" && shasum -a 256 "$f")
    done)
    printf '%s\n' "$list" | shasum -a 256 | cut -d' ' -f1
}

# The count of files in that digest.
sdk_count() {
    sdk_files "$1" | wc -l | tr -d ' '
}

# A copy of those files of SDK `$1` in directory `$2` (as `$2/MacOSX.sdk`),
# with libSystem.tbd the link it is; the copy's digest is the SDK's.
sdk_pack() {
    local sdk=$1 out=$2/MacOSX.sdk f
    rm -rf "$out"
    mkdir -p "$out/usr/lib/system" || return 1
    sdk_files "$sdk" | while read -r f; do
        cp "$sdk/$f" "$out/$f" || exit 1
    done || return 1
    ln -s libSystem.B.tbd "$out/usr/lib/libSystem.tbd"
    [ "$(sdk_digest "$out")" = "$(sdk_digest "$sdk")" ] || { echo "error: the SDK's copy in $out is not its files"; return 1; }
}
