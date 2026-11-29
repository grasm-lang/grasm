#!/usr/bin/env python3
"""An arm64e-only copy of an SDK, for `scripts/linkdiff.sh` (docs/self-hosting.md §6.29).

    link_sdk_arm64e.py <sdk> <dir>

Writes <dir>/MacOSX.sdk: the SDK's SDKSettings.json and SDKSettings.plist and
its usr/lib, every text stub in it (the usr/lib/system/*.tbd files included)
with `arm64-macos` and `arm64-maccatalyst` taken out of every `targets` list,
as SDK 26.5's stubs read. Other files and symlinks are copied as they are.
The copy is named MacOSX.sdk because clang takes its default deployment
target from the sysroot's name.

The counts are asserted, so a copy that changed nothing it should have
fails: there must be stubs, no list may still name `arm64-macos`, and no list
that named it may be left without `arm64e-macos` -- the arm64e entries must
be the very entries that listed arm64, or the copy's links could not be the
real SDK's bytes. An SDK that already lists no `arm64-macos` gives a copy
with nothing removed, which is allowed; the line printed says so.
"""
import os
import re
import shutil
import sys

DROP = {"arm64-macos", "arm64-maccatalyst"}
LIST = re.compile(r"(targets:\s*)\[([^\]]*)\]")


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src, out = sys.argv[1], os.path.join(sys.argv[2], "MacOSX.sdk")
    if os.path.exists(out):
        print(f"error: {out} exists")
        return 1
    os.makedirs(out)
    for f in ("SDKSettings.json", "SDKSettings.plist"):
        p = os.path.join(src, f)
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(out, f))
    if not os.path.exists(os.path.join(out, "SDKSettings.json")):
        print(f"error: {src} has no SDKSettings.json")
        return 1
    counts = {"stubs": 0, "lists": 0, "dropped": 0, "orphaned": 0, "left": 0}

    def rewrite(m):
        items = [x.strip() for x in m.group(2).split(",") if x.strip()]
        names = [x.strip("'\"") for x in items]
        keep = [x for x, n in zip(items, names) if n not in DROP]
        counts["lists"] += 1
        counts["dropped"] += len(items) - len(keep)
        if "arm64-macos" in names and "arm64e-macos" not in names:
            counts["orphaned"] += 1
        return m.group(1) + "[ " + ", ".join(keep) + " ]"

    lib = os.path.realpath(os.path.join(src, "usr/lib"))
    for dirpath, dirnames, filenames in os.walk(lib):
        rel = os.path.relpath(dirpath, lib)
        to = os.path.join(out, "usr/lib", rel)
        os.makedirs(to, exist_ok=True)
        for name in dirnames + filenames:
            p = os.path.join(dirpath, name)
            q = os.path.join(to, name)
            if os.path.islink(p):
                os.symlink(os.readlink(p), q)
                if name in dirnames:
                    dirnames.remove(name)
            elif name in filenames and name.endswith(".tbd"):
                with open(p, encoding="utf-8") as f:
                    text = LIST.sub(rewrite, f.read())
                with open(q, "w", encoding="utf-8") as f:
                    f.write(text)
                counts["stubs"] += 1
                for m in LIST.finditer(text):
                    if "arm64-macos" in [x.strip().strip("'\"") for x in m.group(2).split(",")]:
                        counts["left"] += 1
            elif name in filenames:
                shutil.copyfile(p, q)
    print(
        f"arm64e-only SDK: stubs: {counts['stubs']}   targets lists: {counts['lists']}"
        f"   targets removed: {counts['dropped']}   lists still naming arm64-macos: {counts['left']}"
        f"   lists that lose their only arm64 kind: {counts['orphaned']}"
    )
    if counts["stubs"] == 0 or counts["lists"] == 0:
        print(f"error: no text stub in {lib}")
        return 1
    if counts["left"] or counts["orphaned"]:
        print("error: the copy is not arm64e-only, or lost entries the real SDK has")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
