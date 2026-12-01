<!--
A DRAFT for the first release built by Grasm itself (docs/self-hosting.md
§6.33, decision (R12)). Nothing is published from it: it is named by no
version until the owner names the release, and is renamed at S9 part six to
<tag>.md, the file release.yml's publish step reads. Each figure in it is to
be checked again against that release's own archives before then.
-->

**macOS 12 or later.** `grasm` and `grasm-link` in this release are built by
Grasm itself and linked for macOS 12.0 (Monterey), on arm64 and on x86-64;
1.1.0's ran on macOS 11 (arm64) and 10.12 (x86-64). 12.0 is the oldest macOS
that reads the chained fixups Grasm's linker writes. On an older macOS,
`grasm` will not start: stay on 1.1.0 there. A program `grasm build
--native` writes is linked for the SDK's macOS version, or for
`MACOSX_DEPLOYMENT_TARGET` when that is set; set it no lower than 12.0.

**glibc 2.38 or later on Linux** (1.1.1's needed 2.39).

Every archive holds `grasm`, the runtime object `rt.o` that `grasm build
--native` links every program with, and `BUILD-INFO`, which names the commit,
the stage 0 the release was built from by its SHA-256, and what the binaries
were linked against; the arm64 macOS archive also holds `grasm-link`. There
is no `libgrasm_rt_abi.a` and no C toolchain is needed to build natively.
The archives are the same bytes when built again from the same commit in
another directory, and the release's `grasm` and `rt.o` were rebuilt from
source by two Rust compilers and by Cranelift's x86-64 backend to the same
bytes (diverse double-compiling).
