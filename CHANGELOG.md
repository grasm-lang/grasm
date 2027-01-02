# Changelog

Anything marked `stable` in `spec/stability.md` will not change incompatibly
before 2.0. Anything marked `provisional` may change in a minor release with a
migration note here; anything `experimental` may change in any release. See
`docs/stability.md`.

## Unreleased

### Changed

- **The next macOS release needs macOS 12 or later, and the Linux one
  glibc 2.38 or later** -- when the release is the one Grasm builds itself
  (docs/self-hosting.md §6.33; not yet released). Its `grasm` and
  `grasm-link` are linked for macOS 12.0, the oldest that reads the chained
  fixups Grasm's linker writes; 1.1.0 ran on macOS 11 (arm64) and 10.12
  (x86-64), and 1.1.1 on Linux needed glibc 2.39. The draft of its notes is
  `ci/release-notes/stage2-draft.md`.

## 1.1.2 — not yet published

Wrong output and crashes in the Rust-built `grasm`, which is what every
release so far ships. Where an entry says a defect was *shown* in 1.1.0, that
is its published arm64 macOS binary; 1.1.1 is Linux only and was not run for
these, but its source has the same lines. A program already built natively
keeps the defects it was built with: build it again. The archives are for
macOS and Linux, each on arm64 and x86-64; macOS users coming from 1.1.0 get
everything under 1.1.1 below as well.

### Changed

- **A map key of a type that is no key is refused wherever it stands**
  ([T-MAP-KEY]): in a literal, `{2.5: 1}` or `{(1, P{ x: 1 }): 1}`, in `has` and
  `delete`, in a generic function called with such a type or used as a value for
  it, and where the type is known only later. 1.1.0 accepted these, and the
  program stopped with "invalid map key" when it got there.
- **What is used before its type is known is checked with that type**
  ([T-INFER-LOCAL]). The type of `var xs = []` comes from a later `xs.push(..)`,
  and a method called on `xs[0]` above it, its arguments, a field and what the
  result is used as were not checked at all: `let n: i64 = xs[0].to_upper()`
  was accepted, `grasm run` stopped with a panic, and a native build printed a
  number that is nowhere in the program. The same held of what `f(2)` gives for
  `let f = |k| ..`, of a `None` and of `map()`. Each is checked now as if the
  type were written at the literal, and refused in the same words. So is what is
  asked of a type once: that `sort` and `max` can order it, that a parallel
  operation reaches no `ref`, that a region gives a number, that a linear value
  is consumed once. In every published version. A program refused for one of
  these was wrong; where the message says that a type is known only later,
  write it at the literal, as in `var xs: [str] = []`.
- **A failure is not lost where its type is known only later**
  ([T-FALLIBLE-UNHANDLED], [G-TYPE-FALLIBLE]). After `let f = |k| risky(k)`, the
  line `let x = f(1)` was accepted although `risky` can fail, and nothing said
  so when it did; `print(f(1))` and `"{f(1)}"` were accepted too. **A program
  that compiled may stop compiling over this**: write `let x = try f(1)`,
  `let x = f(1) ?? 0`, or `match f(1) { .. }`, or, to keep the failure as a
  value and look at it later, `let x: i64 ! str = f(1)`. That is what
  `let x = risky(1)` always asked for. In every published version.
- **What a method performs, its caller performs** ([T-EFFECT-ROW],
  [T-EFFECT-DISCHARGE]). A call of an actor's method, or of an `impl`'s method on
  a value of a concrete type, was charged nothing, so a program could reach an effect
  nobody handles and stop with "unhandled effect". Such a program is refused now,
  and so is a function that declares `/ {}` and prints by a method, and an actor's
  method that waits by another of its own. Shown in 1.1.0. Handle the effect
  around the call, or declare it.
- **A package's `capabilities` hold for what it does by another package's
  methods** ([T-CAPABILITY]). A package with `capabilities = []` that called a
  method of a type or an actor of a package that permits `io` could read a file
  so: 1.1.0 accepted it, and `grasm deps` said that it performs nothing. It is
  refused now. Add the capability to that package's manifest if it should have it.
- **A function that performs something by a call through a field, a value or a
  parameter is refused where one that performs nothing is asked for**
  ([T-PAR-MAP-PURE], [T-FN-TYPE-ROW]): `boxes.par_map(field)`, where `field` calls `b.f(1)`
  and `f` prints. 1.1.0 accepted it, and a native build printed from several threads,
  in another order each time. Use `map`, or a function that prints nothing.
- **A module-level `let` changed in place is refused**, as [T-LET-IMMUTABLE] and
  [T-INOUT-MUTABLE] have it: `C.push(4)`, `C[0].push(1)`, `lib.C.push(1)`, and
  `add(C, 3)` with an `inout` parameter; and so is a function's name, or a
  variant, given to one. `grasm check` accepted them, shown in 1.1.0, and
  `grasm run` then stopped with a panic.
- **A `go` task may not lend a variable from outside it `inout`**
  ([E-CONCURRENT]): `add(x, 5)`, `x.add(5)` or `keeper.put(x)` in it is "a task
  cannot write `x`, which belongs outside it", as `x += 5` was. The write was
  lost, under `grasm run` and in a native build, shown in 1.1.0. Send the value
  on a channel, or keep it in an actor.
- **A function with an `inout` parameter is refused as a value**
  ([T-FN-VALUE-INOUT]): `let g = cut`, `H{ f: cut }`, `xs.map(cut)`. A function
  type has no `inout`, so `grasm run` lost what `cut` wrote, shown in 1.1.0, and
  native builds never took one. Call it directly, or in a closure that lends it
  a `var` of its own.
- **What an `inout` argument is when a later argument writes its variable is
  now specified** ([E-INOUT-WRITEBACK]): "An `inout` argument is a place, not
  a value: its indices are evaluated at its turn, and what the place holds is
  taken when the call is made, after every argument has been evaluated. If an
  argument leaves, the call is not made and the place is as it was." `grasm
  run` already took the first sentence so; native builds did not.
- **An `IoFailed` carries the system's message alone** under `grasm run` too:
  `IoFailed(Is a directory)`, where it was `IoFailed(Is a directory (os
  error 21))`. A native build always said the first.
- **An index that passes its own list to a function costs a little more in a
  native build**: about 6.5 ns a read on an M1 Pro for `v[at(v, k)]`, where
  `at` only reads `v`, 0.76 s before and 2.07 s now for 200 million of them.
  It is the price of the fix for `v[f(v)]` below; `v[k]` and `v[v.len() - 1 - k]`
  compile to the same instructions as before.
- **What the packages of a program perform in it is worked out once**, not once for
  each package whose manifest has `capabilities`. A program is checked a second
  time now where its functions perform more than their types say (above).
- **Some programs cost a little more than in 1.1.0.** Under `grasm run`, a
  method that changes an element or a field in place, `v[i].push(x)` or
  `s.xs.push(x)`, takes about a quarter and an eighth more cycles in a loop of
  nothing else, and one on a plain variable up to a tenth: the place is looked
  for before the arguments run and again after them, a reference on the way
  followed each time. Passing a list `inout` takes a seventh of what it did. Also
  under `grasm run`, a loop that only compares structs, lists and options takes
  about 3 per cent longer and one that only writes their text about 5, the price
  of comparing and printing a value of any depth. In a native build
  `wordfreq` of the benchmarks runs 4.4 per cent more instructions; the likely
  cause is the fix for an interpolation appended onto the string it reads,
  below.

  `grasm check` itself takes 2.6 to 3.7 per cent more instructions than in 1.1.0
  on four of the five large packages measured (`unicodenorm`, `big5hkscs`,
  `gb18030` and `chinesecal`) and 19 per cent fewer on the fifth, `uts46`. On two
  applications, `linkstore` and `apigateway`, it takes about a half and a third of
  what it took, and on a third, the demo of `http_server`, about the same.
- **A long chain of `^` is refused with a message.** Each `^` counts towards
  the nesting cap ([G-NEST-LIMIT]), so a chain past it is "code is nested too
  deeply". 1.1.0 accepted one of 100,000 terms and overflowed its stack on
  one of 1,000,000 (`docs/self-hosting.md` §6.34).

### Security

- **`packages/tlsclient`, `https_client` and `http2client` accepted a forged
  certificate for any host.** `packages/tlsverify`, which checks the server for
  them, put the certificates together by name and never asked whether one had
  signed the next, nor whether it may sign any. So anyone between the program
  and the server could name a trusted root in a certificate of their own, and
  the connection was opened and called verified. Shown with the packages of
  1.1.0 and of 1.1.1 on 1.1.0's published macOS binary, natively, in a bundle
  and under `grasm run`; 1.0.0 has no such package. Each signature is checked
  now, and with it that an issuer is a CA and may sign, how long the path is, the
  dates, the purpose, that no critical extension is unknown, and that the name
  constraints of every CA on the path allow the host and the names in the
  certificate. An address is looked for among the certificate's addresses only,
  and no longer among its host names. What OpenSSL asks beyond that is in
  `docs/known-issues.md`. **If a program of yours used these packages over a
  network you do not trust, change the passwords and keys it sent.** Build it
  again with 1.1.2's packages. They are in the repository and not in the
  archives, so a copy in a project has to be replaced. `packages/certchain` took a
  certificate for the root because it had the root's name, so `verify_chain` of
  1.1.0 and 1.1.1 holds valid what a forger signed himself under that name.

  **A program that reads these errors may stop compiling**, and we saw no way
  round it: `TlsError` has nine new variants (`BadChainSignature`, `NotACa`,
  `NoCertSign`, `PathTooLong`, `UnsupportedAlgorithm`,
  `UnknownCriticalExtension`, `AlgorithmMismatch`, `WrongPurpose`,
  `NameNotAllowed`) and `ChainError` six (`NoCertSign`, `UnknownCriticalExtension`,
  `UnsupportedAlgorithm`, `AlgorithmMismatch`, `LeafUsage`, `NameNotAllowed`), so a `match` over
  them without `_` needs one; and `CertFacts` has four new fields
  (`key_usage_present`, `extended_key_usage`, `unknown_critical`,
  `algorithms_match`), which a program that builds one has to give. To check every
  kind of signature, `tlsverify`, `tlsclient`, `https_client` and `http2client` bring
  six more packages with them: `ecc`, `ecdsa`, `ed25519`, `modarith`, `rfc6979` and
  `sha1`, and `tlsverify` also `x25519`. A program that uses one of the four and has a
  package of its own with such a name, or a type named `EcCurve`, `EcPoint`,
  `EcError`, `EcdsaSignature`, `EcdsaError`, `Ed25519Point`, `Ed25519Error`,
  `ModField`, `ModError`, `Rfc6979`, `Rfc6979Error` or, with `tlsverify`, `Fe`, has to
  rename it. No other type or signature that a caller meets changed in a package
  since 1.1.1, and no other package brings one that it did not.
- **`packages/zstd` read a damaged file as a good one.** One to three bytes
  after the last frame were passed over, so a file cut to its first three bytes
  decoded to nothing, without an error; so did a skippable frame that says it is
  longer than the file. Both are refused now, and an empty file too, as `zstd -d`
  does. `packages/debfile` reads packages through it. Shown in 1.1.0; not in
  1.0.0, which has no such package.
- **`packages/pycookies` could write a line break into the `Set-Cookie`
  header**, and so a second header that the program did not set. An attribute was
  written as it was given, and `load` made a line break out of the octal
  escapes of `Path="/\015\012Set-Cookie: admin=1"`, a header in which there is
  none; a value read with one in it was written back with it. A control character
  is refused now wherever it comes in, with CPython's message, as CPython does
  since 3.13.12 to 3.13.14 (CVE-2026-3644 among them). **`set` refuses one too**,
  which it used to escape. In a cookie put together by hand, `morsel_string` and
  `output` write it escaped, `\015` for a CR; the new `output_checked` fails
  there, as Python's `output` does. Shown in 1.1.0; not in 1.0.0.
- **`packages/pyurlparse` accepted text beside a bracketed host**:
  `http://[::1]evil.example/` had the host `::1`. A program that checks the host
  and then hands the whole text on could be led to another one. Such a URL is
  refused now with "Invalid IPv6 URL", as CPython does since 3.13.2 (gh-105704,
  CVE-2025-0938); and `[V1.x]` is read as `[v1.x]` is. Shown in 1.1.0; not in
  1.0.0.
- **Output changed: `packages/http` and `packages/http_client` write a CR or LF
  in a header as a space.** `render` wrote a header's name and value, and the
  content type, as they were given, so a line break in one that came from outside
  started a header of its own. `request` did the same, with the method, the path
  and the host as well. Each is one line now, as with Go's `net/http`; the new
  `http.one_line` does it. No call changes. A program that put two headers into
  one value, or folded a long one, sends one line instead: call `with_header` for
  each. In every published version. The same is done now by
  `https_client`, `http2client`, `websocket`, `netdiscovery`, `gopher`, `whois`, `respserver`, `sse`, `mime`,
  `contentline` (and so `icalendar` and `vcard`) and `mboxfile`; and
  `formdata.build` writes `%0D`, `%0A` and `%22` in a name, as browsers do. What
  is left to the caller is in `docs/known-issues.md`.
- **Seven more readers took a damaged file for a good one, or stopped on it.**
  Each was shown in 1.1.0, and none of these packages is in 1.0.0.
  - `packages/bzip2` read the first stream of a file and passed over the rest, so
    what `cat a.bz2 b.bz2` or `pbzip2` writes lost everything after the first
    part, without an error. Every stream is read now. One that is cut off is
    refused; what starts no stream is passed over, as `bzip2 -d` does.
  - `packages/gif` panicked on a picture cut off inside an extension, and did not
    come back from a code size that no GIF has. Both are errors now.
  - `packages/flacdec` panicked on a file cut off inside its metadata, and gave
    no samples, without an error, for one that holds no frame at all.
  - **`packages/xzfile` refused good files too.** Where bytes that do not
    compress stand between bytes that do, `xz` stores them and goes on with the
    settings it had; that was read as damage. And it accepted damaged ones: an
    empty file, padding that is not in fours, a second stream whose first bytes
    are wrong, and blocks without their end. `packages/debfile` reads packages
    through it. The new `lzma_decode_from` says where a stream ended.
  - `packages/lzmaalone` passed over whatever follows the stream. What starts as
    another header would is refused now, as `xz` refuses it; Python does unless it is a whole file.
  - `packages/lz4` and `block_decode` of `packages/lz4frame` took a block that
    was cut off after a match, and gave what came before. A block ends with five
    literals at least, and `liblz4` holds it to that; so do they now.
    `decompress_framed` compares the length the frame gives.
  - `packages/apng` gave the frames it found when a file was cut off between two,
    fewer than the file says it has. It holds the count to what is there now.
- **Sixty-one more packages stopped on what they read, never came back from it,
  took all the memory, or gave a wrong answer without a word.** Most were found by
  giving every reader of the packages a small good file cut at every length, with
  stray bytes after it, and with its bytes changed. All are mended, and a gate,
  `damaged`, does the same from now on for 1,280 functions of 426 packages, and
  names the others with a reason. Shown in 1.1.0; in
  1.0.0 are only `postgres`, `wasmvm` and `x25519`. No signature changed. **With
  1.1.0 or 1.1.1**, what each did and what to do is in `docs/known-issues.md`.

  *What a peer or a client sends.*
  - `packages/formdata`: a file name such as `filename*=UTF-8''日.txt`, with the
    character written out, ended the program, and one in Latin-1 came out
    wrong. A part whose `filename` came before its `name` had the file's name for
    its own. Names come out as they were sent, in the charset they name.
  - `packages/grpcwire`: the same for a status message beyond Latin-1.
  - `packages/tlshandshake`, and so `tlsclient`: an X25519 share shorter than 32
    bytes from the server ended the client. `packages/tlsverify`: so did a
    signature whose lengths run past it, and one written in a form that DER does
    not have could hold; and it refused a good server whose P-256 key a CA with
    an RSA or a P-384 key had signed, which is common. `packages/x25519`: `shared_secret` gives `None` for a key
    that is not 32 bytes long.
  - `packages/amqpframe`: a frame or a table that is not all there ended the
    program, and so did tables nested deep enough; more than a hundred deep is
    refused now. A 64-bit integer was not read, and written wrong. `split_body`
    did not end for a largest frame of eight bytes or less, which the server
    says.
  - `packages/multipart`: the faults of `formdata` above: a part had its file's
    name for its own, and a name with `\"` in it was cut. An empty field was
    left out.
  - `packages/postgres`: a cut row from the server ended the client.
  - `packages/icmpv6`, `packages/pflog`: a short message or header did.
  - `packages/dnssec`: a name beyond ASCII ended the program or was packed wrong.
  - `packages/sshcert`: a certificate was held valid whose CA's signature, Ed25519,
    RSA or ECDSA, had bytes left over behind it, or an ECDSA one bytes inside it
    or a number without the zero that keeps it positive. OpenSSH refuses each of them. The signed text was not
    another one: what was lost is that one certificate has one form.
  - `packages/keymap`: a character of more than one byte that a terminal's read
    cut in two ended the program. It is held until the rest comes.

  *Wrong answers from good files.*
  - `packages/gitindex`: after `git update-index --split-index` the file holds only
    what changed, and was read as if it were the index. It is refused, as by any
    reader that does not know the extension.
  - `packages/tiff`: of a picture in more than 64 strips only the first 64 were
    read and the rest left black.
  - `packages/gpx`: a point that closes itself took the name and the elevation of
    the next one; an attribute in single quotes was not seen and made a place 0
    and 0; `write` left routes out and wrote an `&` as it was.
  - `packages/codepage`: ISO 8859-9 was taken for 8859-15. It is refused; the page
    is not here.
  - `packages/bencode`: lengths counted characters and not bytes, so a torrent
    with a name beyond ASCII had another infohash.
  - `packages/tzrule`: `EST5EDT`, a zone without dates, was always in summer time;
    it has the dates of the United States now, as in the C libraries. Day 365 of
    a year without a leap day ended the program, and `/-1`, Greenland's, was
    refused.
  - `packages/properties`: a character beyond U+FFFF, which Java writes as two
    escapes, ended the program.
  - `packages/plist`, `packages/flatbuffers` and `packages/ion`: a 32-bit float of
    minus infinity, minus zero, or one too small for an exponent came out as
    another number.
  - `packages/dwarfaddr`: a name beyond Latin-1 ended the program.
  - `packages/jpeg`: a picture kept as red, green and blue, as Adobe's programs
    may write it, was converted as if it were luma and chroma; and one with a
    byte of filling before a marker was refused.

  *Files that are damaged or made to harm.*
  - Cut off, and read as if they were whole: `caffile`, `aiff`, `aufile`, `midi`,
    `gpx`, `jpeg`, `uuencode`, `wasmvm` and `flacmeta`. They refuse it now.
  - Never came back, or took all the memory: `bmpread`, `tiff`, `rpmfile`,
    `wavmeta`, `isobmff`, `dyldinfo`, `dwarfaddr`, `jpeg`, `gpx` and, from ten
    thousand lists in one another, `bencode`; and where what a file asks for is
    small in each place and large in all of them together, `isobmff`, `plist`,
    `apng`, `gif`, `wasmvm`, `cmap`, `cff`, `ion`, `dyldinfo`, `chainedfixups` and
    `machofat`. 154 bytes of a property list took 2.6 GB. Each has a limit for
    the whole now, far above any real file we have.
  - `packages/xzfile` held the limit that a caller gives for each block and not
    for the file, so 15 KB gave 200,000 bytes where 1,000 were allowed.
  - Ended the program: those, and `matroska`, `jpegmeta`, `symtab`,
    `chainedfixups`, `elfread`, `ranlibindex`, `debugnames`, `dwarfline`, `cff`,
    `cmap`, `glyf`, `basetable`, `varstore`, `codesig`, `csreq`, `jks`, `midx`,
    `xar`, `zipcrypto`, `terminfo`, `tzfile` and `wkt`.
  - `packages/jpeg` refuses, by name, what it gave wrong pixels for: a picture of
    four components, and one whose first scan does not hold them all.
  - `packages/pytokenize` refuses 150 f-strings in one another, 201 brackets and
    100 indentations, as Python does. Each f-string took the whole line again, so
    a thousand of them, in five kilobytes, took 1.4 GB; a line is kept once now.

### Fixed

- **A call in a `test` or a `bench` is held to a type parameter's bound**
  ([T-INTERFACE-UNSATISFIED]), as one in a function is: `say(3)` for `fn say[T:
  Show](x: T)` was accepted there where no function came after it, and the test
  failed when it ran. Shown in 1.1.0.
- **`grasm check` could end in a stack overflow** where a value is put into a
  `ref` of its own type before that type is known: `var r = ref(None)` and then
  `r.value = Some(r)`. It says now that the type is not determined. Shown in
  1.1.0.
- **A number changed because of a string elsewhere in the program.** An integer
  in a string inside another string's `{...}`, as the `3` of
  `"a{"b{half(3)}"}"` with `half` taking an `f64`, could make a float of an
  integer anywhere else, in another module even: `7 / 2` was `3.5` under `grasm
  run`, and another number altogether in a native build. It took an exact
  distance to meet. Shown in 1.1.0.
- **A native build said "No such file or directory" of a host it could not
  find**, where `grasm run` gives the resolver's words, "failed to lookup
  address information: ..." ([L-LIB-IO]). It also took an empty host for this
  machine, and `tcp_listen_on("localhost", p)` failed where `p` was taken on
  the first of its two addresses only. Shown in 1.1.0.
- **A native build cut a file's name at a NUL character.** A program that checks
  how a name ends and then opens it could be led to another file:
  `"private.key\u{0}.txt"` opened `private.key`. The same held for every
  built-in that takes a path, for a host's name, `env`, `proc_run` and
  `proc_pipeline`. They fail now, as they did under `grasm run`. Shown in 1.1.0.
- **`grasm run` gave a `go` task no socket but its own.** One opened outside it
  was "not open" there, and one it opened had the number of another of the
  program's, so a task could write to another connection than the one meant. It
  was closed with the task. A native build has one table. Shown in 1.1.0.
- **`grasm run` numbered sockets otherwise than a native build** after a
  `net_close`: the next one gets the lowest free handle in both now. And a
  `tcp_accept` could fail with "no connection is waiting" on a listener whose
  handle had been another's. A handle's number means nothing ([L-LIB-NET]).
- **`grasm run` crashed comparing, printing or freeing a very deep value**, a
  list of 3,000,000 structs each holding the next. Shown in 1.1.0.
- **`grasm dap` crashed on a deep recursion**, in the middle of a session, where
  `grasm run` reports a panic. Shown in 1.1.0.
- **`grasm dap` computed other values than `grasm run`.** The debugger ran a
  program without what the checker had found: `xs.push(3)` on a `[f64]` kept
  an integer, a `u8` did not wrap, and an actor's method called from a task
  stopped the program, shown in 1.1.0; a `u64` was signed, and raw memory and
  `call_c`, which 1.1.0 does not have, were "not resolved".
- **A native build kept a struct in a form that a constant could not use**, where
  only the constant used it so: `[mk(1), mk(2)].contains(mk(1))` in a
  module-level `let` stopped with "expected a list", a `map` there with exit 133,
  and the compiler itself stopped on some. Shown in 1.1.0.
- **`v[-1].push(5)` wrote to the last element** under `grasm run`, and a native
  build called `f` on it in `f(v[-1])` with an `inout` parameter, before it
  stopped. Both stop with "index -1 out of bounds (len 2)" now, in the words of
  a read, and after the value on the right has run. Shown in 1.1.0.
- **`grasm run` ran an index and an argument twice** in
  `rs[0].g[next(n)].push(next(n))` with a `ref` in `rs`, and in a call, as a
  method, of a function of your own named like a built-in that changes its
  receiver: `set`, `push`, `remove`.
- **A struct assigned from a variable or an element shared its text or its list
  with it**, natively, where the program only reads that field: `q = p` or
  `rows[0] = rows[2]` ended the program with exit 134, or left other text in
  one of the two. Shown in 1.1.0.
- **Two tasks of a `parallel` block could change one variable at once**,
  natively, where both pass it to a function that takes it `inout`:
  `spawn { a = next(n) }` beside `spawn { b = next(n) }` gave `1 1 0` for
  `1 2 2`, and a list lost what was pushed. Such tasks run in order now. Shown
  in 1.1.0.
- **Tasks of a `parallel` block that print by an actor's or an `impl`'s method ran
  at once**, natively, and their lines came in any order. They run in order now, as
  under `grasm run`. Shown in 1.1.0.
- **An actor's method that declares a row could not read the actor's fields**:
  `fn told(self) -> i64 / {io} { self.held }` was refused with "has no field `held`".
- **`grasm run` lost what an actor's method wrote to an `inout` argument.** A
  native build kept it. Shown in 1.1.0.
- **A native build's loop over `bytes` missed its "index out of bounds"** where
  a method of an actor had moved the index, or replaced the buffer, that it was lent
  `inout`: it printed a number and left with 0, where `grasm run`
  stops. Shown in 1.1.0.
- **`x.f(a)` differed from `f(x, a)` where `f` takes `x` `inout`.**
  `g[next(n)].zap(next(n))` called `next` three times and wrote to another
  element, natively and under `grasm run`; `h.zap(h.zap(3))` lost the inner
  call's write under `grasm run`. Shown in 1.1.0.
- **An assigned place's index ran twice, or late**, natively:
  `xs[next(n)] = { m = 1  5 }`, whose value holds an assignment, called `next`
  twice; and `ps[f()] = g()`, with `ps` a list of small structs, called `g`
  first ([E-ORDER-LTR]). Shown in 1.1.0.
- **A recursion through a function kept in a struct, a list, a tuple, an option
  or a map crashed at the end of the stack**, natively, with exit 139 and no
  message, in place of the promised "stack overflow" panic. Shown in 1.1.0.
- **A closure in a loop over `bytes`, or in a generic function used at two
  types, stopped the native build** with "internal compiler error" and
  "Duplicate definition". Shown in 1.1.0.
- **A constant was computed with its reader's variables.** With
  `let B = A + 1`, a function that has a variable `A` of its own read a wrong
  `B`, natively and under `grasm run`, where the first such reader set it for
  the whole run; a closure in a constant kept such a variable too. Shown in
  1.1.0.
- **A native build read and wrote outside a buffer in some loops.** A loop
  over `bytes` checks its bound once, before it, and one over a list may; a
  change of the index, the bound or the buffer that the check had not seen --
  by an `inout` argument, in a guard, by an inner variable of the same name,
  or an `i = i + 1` ahead of the read -- left the reads, and in a `for` over a
  list the writes, unchecked. A program that should stop with "index out of
  bounds" printed what was in memory there, or changed it, and exited 0.
  Shown in 1.1.0; `grasm run` checked every one.
- **A native build changed a list that another value held.** A loop that
  indexes `v` and also puts it in a map, a closure, a struct or a tuple `let`
  wrote through to those copies; a list of structs did so to any other
  variable that held it; and where the loop replaced the list it went on
  using the freed one. Shown in 1.1.0.
- **A native build read a list or a string it was filling as it was before
  the loop**, where the read is in a range, a guard, an `unsafe` block or the
  loop's own condition. Shown in 1.1.0.
- **A native build confused two variables, or a variable and a constant, of
  one name.** A small function that names the constant `limit` answered with
  its caller's variable `limit`; a handler bound by `let h` answered for every
  `h` in the program; a text used as a map's key was found again under a
  pattern's or a closure's variable of its name, and a `set` changed the wrong
  entry; and in a generic function an inner variable was given the type of an
  outer one, which lost text or printed bits. Shown in 1.1.0.
- **A closure kept in a variable was checked with the names of its first call,
  not of the place it is written at.** With `let x = "a"`, `let f = |k| "{x}{k}"`
  and then `let x = 7`, the `x` in `f` was taken for the number: a native
  build read a field at another type's place, or printed an address as a
  number, where `grasm run` was right; and a value that had been given away
  could be used. Shown in 1.1.0.
- **A `par_map` given a closure by name could take another closure of that
  name for it**, from an inner block or another function, so that one that
  writes a `ref` from outside ran in two threads, and a sound one was refused.
  Shown in 1.1.0.
- **Two tasks of a `parallel` block could write one `ref` from two threads**,
  natively. `spawn { a = many(r) }` beside `spawn { b = many(r) }`, with
  `many` writing through the `ref` `r`, lost writes, another number each run,
  or stopped with an internal error. Tasks that read a value which may reach a
  `ref` run in order now. Shown in 1.1.0.
- **The wrong element or task could end a program**, natively. Where two
  elements of a `par_map` or `par_filter`, or two tasks of a `parallel` block,
  panic or call `exit`, the first in order ends the program now, however long
  it takes; the first to get there did. A later element that never returns no
  longer keeps an earlier one from being reached. Shown in 1.1.0.
- **A `par_map`, `par_filter` or `net_workers` could write one `ref` from
  several threads**, natively, where its function reaches the `ref` by a way
  its type does not show: a function passed as a parameter, a closure in a
  closure, or one held in a struct, a list, an option or a handler. Such a
  `par_map` or `par_filter` runs in order now, and `net_workers` with more than
  one worker panics, under `grasm run` too. Shown in 1.1.0.
- **A `match` arm that is a map literal was checked outside its arm.**
  `Some(k) -> {k: 1}` was refused for want of `k`, or took an outer `k` of
  another type and panicked. Shown in 1.1.0.
- **A type with an underscore in its name could be taken for an unknown one.**
  A map or a tuple of a struct named `My_point` crashed in a native build, and
  `Some(My_point{ x: 6 })` was refused. Shown in 1.1.0.
- **A handler in a generic function answered with the types of its first
  use**, natively: a text printed as a number. Shown in 1.1.0.
- **One range's `map` inside another's read the wrong range**, natively.
  Shown in 1.1.0.
- **A generic function named `e` or `pi` was answered with the constant**, and
  a type named `T` was taken for a generic function's `T`, natively. Shown in
  1.1.0.
- **A list of lists set to `[]` stopped the program at the next `push`**,
  natively, with "scalar list element of the wrong type". Shown in 1.1.0.
- **A recursion through a method, an interface or another module had no stack
  check in a native build**, and ended in a crash where
  [E-RECURSION-DEPTH] promises a panic. Shown in 1.1.0.
- **Programs refused by a native build for how they are named are built**: two
  modules whose names run together, tuples whose types do, and a struct handed
  to a function that is generic in another module.
- **A native build read an element of a list after freeing the list**, where a
  small function reads `items[0]`, hands `items` on, and then uses the
  element. Shown in 1.1.0.
- **A native build read the wrong list where an index changes the list it
  indexes.** `v[f(v)]`, with `f` taking `v` `inout`, or an index that is a
  block writing `v`, reads `v` as it was before the index ([E-ORDER-LTR]). A
  native build read it after: another element, freed memory printed as text,
  or a crash. Shown in 1.1.0; `grasm run` was right.
- **`contains` and `assert_eq` held two equal ranges unequal in a native
  build.** `[0..3].contains(0..3)` was `false` and `assert_eq(0..3, 0..3)`
  panicked, and so for an option, a tuple, a record, a variant, a map or a
  list that holds a range. `==` was right, and so was `grasm run`. Shown in
  1.1.0.
- **An `inout` argument was lost when a later argument left the function.**
  `put(xs, try f(n))`, when `f` failed, left `()` in the caller's `xs` under
  `grasm run`, with no error; `put(p.xs, try f(n))` left `false` there in a
  native build, and `()` under `grasm run`. `return`, `break`, `continue`
  and `fail` inside an argument did the same in a native build. The caller's
  value is now what it was. Affects `grasm run`, bundles, `grasm test` and
  native builds; shown in 1.1.0.
- **A native build lost, or freed, an `inout` argument that a later argument
  writes.** `put(d.xs, put(d.xs, 6))` gave `[1, 6]` where `grasm run` gives
  `[1, 6, 6]`, and `put(e, { e = [9, 9] 7 })` crashed. Shown in 1.1.0.
- **A native build evaluated the index of an `inout` argument twice.**
  `put(xs[f()], 3)` called `f` once for the read and again for the write, so
  an `f` that prints printed twice, and one that counts read one element and
  wrote another. Shown in 1.1.0.
- **A native build ended the program when a `par_map` or `par_filter` closure
  using `try` failed**, with "unhandled error from main", where the failure
  is the surrounding function's to return or handle. Shown in 1.1.0.
- **A native build lost the sign of a NaN** where two negated floats are
  multiplied, `(-x) * (-y)`. The number is not affected; the sign of a NaN
  shows in `to_bits`, `cmp` and where `sort` puts it. Shown in 1.1.0.
- **Every command crashed on a `\u{...}` escape with no `}`** whose sixth
  byte falls inside a character, `"\u{12ok皐"`, instead of reporting an
  unterminated escape. Shown in 1.1.0; 1.0.0's and 1.1.1's lexers are the same.
- **On macOS a read, write or send of 2 GiB or more was lost**
  (`docs/self-hosting.md` §6.34).
- **On macOS a child process could be killed before it ran**, its status -1,
  when another thread was resolving a name for the first time. Children are
  started with `posix_spawnp` now (`docs/self-hosting.md` §6.35).
- **A native build appended an interpolation onto the string it read.**
  `w = w + "-{w.len()}"` gave `xxx-4` where `grasm run` gives `xxx-3`, and
  `w = w + "-{w}"` gave `xxx-xxx-`, whenever `w` was made at run time and
  held once: the pieces went onto `w` one at a time, in place, and a later
  piece read what the earlier ones had written. With an earlier piece
  reading `w` as well, the later one read a freed string -- other text, or
  a crash. And `s = s + f(s)`, with `f` taking `s` `inout`, appended to
  what `f` wrote where `grasm run` appends to `s` as it was. A right side
  of `s = s + ...` that mentions `s` is now built left to right rather than
  appended, and `s += "..."` builds such an interpolation whole before
  appending it; the loops that build text keep their fast path
  (`docs/self-hosting.md` §6.38). Affects native builds by every published
  binary -- 1.0.0's macOS ones, 1.1.0 and 1.1.1; `grasm run` and the bundle
  were right. The native build of the command Grasm builds itself had the
  `inout` order too, and is fixed the same way.
- **A native build kept part of an append that was never finished.** A
  right side of `s = s + ...` or `s += ...` can be left part-way by
  `return`, `break`, `continue`, `try` or `fail`, and then `s` is as it was;
  the native build left what came before the exit on it -- `xa` for `x` --
  and, when another name held the string, released it twice, which crashed.
  And a loop whose body only appends to a string, or only pushes to a list,
  lost everything it had added when it was left from a loop inside it, or
  from inside an interpolation, an index or an `unsafe` block: `[7]` for
  `[7, 0, 1]`. Every such exit is seen now (`docs/self-hosting.md` §6.38).
  Affects native builds by every published binary -- 1.0.0's macOS ones,
  1.1.0 and 1.1.1; `grasm run` and the bundle were right.
- **arm64 macOS 26.7 refused to start a native build.** dyld there stops a
  program with no `LC_UUID` load command, and every native build took the
  UUID out for reproducibility. Every macOS native build now carries one
  that depends on the program alone: `cc` links with no debug map
  (`-Wl,-S`) and `strip` keeps ld's UUID; `grasm-link -strip` keeps a
  SHA-256 of the image. Builds stay byte-for-byte reproducible
  (`docs/self-hosting.md` §6.28). Affects 1.0.0 and 1.1.0 on arm64 macOS
  26.7, by the code; shown fixed by CI's arm64 macOS job.
- **`grasm-link` bound no symbol against SDK 26.5.** Xcode 26.6's text
  stubs list `arm64e-macos` and not `arm64-macos`, and `grasm-link` read
  only `arm64-macos` entries. It now chooses per document as ld does, and
  reads a re-exported library from the SDK's own stub for it when there is
  one (`docs/self-hosting.md` §6.29). The arm64
  macOS archive carries `grasm-link` from this release on. On macOS 11 set
  `GRASM_LINKER=cc`: `grasm-link` writes chained fixups, which Apple's linker
  writes on arm64 only for macOS 12 and later. This is
  untested: there is no macOS 11 here or on CI.

## 1.1.1 — 2026-11-27

The first archives for Linux, on x86-64 and arm64, and only those: there is
no macOS archive in this release. GitHub's arm64 macOS 26.7 runner refuses a
program that has no `LC_UUID` load command, and every native build takes
the UUID out (`docs/known-issues.md`); 1.1.0's native builds take it out the
same way. The changes below that are arm64 macOS's own -- `grasm-link` among
them -- reach no archive until a macOS release. The archives were built,
run from an empty directory, published and downloaded again by CI's release
workflow on GitHub's Ubuntu runners.

### Security

- **A function could reach the network or run programs while declaring that
  it performs nothing.** `net` and `proc` were not reserved as effect
  names, so a program could declare `effect net { ... }` and wrap code in
  `with net handled_by ...`, which discharged the built-in capability: a
  function declared `/ {}` opened a listening socket, another ran
  `/usr/bin/touch`, and `grasm check` reported no errors. A package
  declaring `capabilities = []` could do the same. `io` had been closed
  this way already; `net` and `proc` arrived in August without it. Every
  capability name is now reserved from one list. Affects 1.0.0 and 1.1.0.

### Fixed

- **A native build on Linux could not link a program that calls a maths
  function** (`sin`, `log`, `pow` and the rest): glibc keeps them in libm,
  which `cc` does not link unless told, and macOS keeps them in libSystem.
  48 corpus programs failed to link on the first CI run; the link line now
  names `-lm`.
- **An incremental `grasm build --native` could link a caller compiled for
  the wrong calling convention.** A function that can reach itself takes a
  hidden stack-floor argument, which is decided from bodies, and the object
  cache did not key on it: editing one module so a function became
  recursive (or stopped being) reused its callers' objects, which then
  passed their first argument where the floor was read. The binary crashed,
  or printed a wrong answer with exit 0; a `--no-incremental` build was
  right. Found as an incremental build of `compiler/link` that stopped with
  "stack overflow: recursion too deep" on every input. The set of
  floor-taking functions is now part of every module's key, and a new gate,
  `inctest`, requires a rebuild over a warm cache to be byte-identical to a
  cold one across five kinds of edit.
- **`+=` on a string field or list element was a use after free in the
  compiled build** from its second application on: the old string was
  released once by `+` and again by the write. `c.tag += "+"` twice on a
  struct, through a `ref`, on a nested field or on `xs[i]` crashed or
  corrupted the heap. The Grasm backend's fuzzer found it. Interpolating a
  `ref` into a string, and `print(r)` of one, were internal compiler errors
  in the compiled build; both now write `ref#slot.generation`, as `grasm
  run` does.
- **The gates hold every port to the oracle version it follows.** A Homebrew
  upgrade moved `python3` to 3.15, `python3.13` to 3.13.17, pip to 26.2.2,
  SQLite to 3.54.1 and OpenSSL to 4.0.3 in one step, and twenty-five gates
  failed on code that had not changed. `scripts/allgates.sh` now pins
  `python3` to 3.14, `python3.13` to 3.13.1, pip to the 24.3.1 wheel CPython
  3.13.1 bundles, and SQLite to 3.51.1 (passed to the b54 oracle by name,
  since macOS strips `DYLD_*` from scripts started through `/usr/bin/env`),
  each overridable, and prints the versions it ran against. The curve table's
  staleness check no longer counts the OpenSSL version in its header.
- **A `return` inside a closure passed to `map`, `filter`, `fold`,
  `sort_by` or a search returned from the calling function in the compiled
  build**, because the closure was inlined into the caller's loop: wrong
  answers, a crash in `sort_by`, a refused build for `filter`. Such a
  closure is now compiled as a function of its own.
- **TIR wrote `3 + f` as an `i64` operation** when an integer literal on the
  left was promoted to a double; it writes `f64` now.
- **A bare `Ok` or `Err` pattern over a fallible value is refused**, as
  [G-PAT-BIND] already said for every variant that carries fields. It was
  accepted as a binding, and `grasm run` and the compiled build then took
  different arms of the same `match`.
- **A `() ! E` function whose body ends in a value leaked it in the compiled
  build**, once per call. It is released now.
- **Three packages declared type names other packages already used**
  (`JsonReader`, `WrapOptions`, `WrapError`, `Breaker`), so no program
  could import both packages of a pair. The newer packages now prefix
  them: `jqformat`'s `JqReader`, `perltextwrap`'s `PerlWrapOptions`,
  `PerlWrapError` and `PerlBreaker`.
- **Native builds were not reproducible.** The same program compiled to a
  different executable from one build to the next -- 120 of 156 sampled
  corpus programs. The backend released a scope's variables in the scope
  map's hash order, and the loader named a package reached by two paths
  after whichever path a hash map walked first, which also changed symbol
  names. Both now follow a fixed order, and the new gate `reprotest` builds
  a quarter of the corpus twice and requires identical bytes. Releases up to
  and including 1.1.0 were built without this.
- **`walkdir-demo` walked the whole checkout when given no argument**, so
  the interpreter and the compiled program counted different trees whenever
  a build ran beside them. It walks a fixed directory now.
- **`sqlitejournal` failed a rollback SQLite completes** when a later
  journal header had a damaged page or sector size. SQLite reads those
  from the first header only, and treats bad ones there as the end of the
  journal, not an error; the package now does both. `b42diff` pins the
  shapes. `i64 ^` also ignored exponent bits above 2^32-1 in both engines.
- **`lsm` read every table from disk on every lookup.** It opens each one
  once now: `kvstore verify` on a 250-table store went from 14 min to 9 s.
- **Two demos wrote 31 images into the repository root**, and a commit that
  staged everything published them, together with an unreferenced
  screenshot from the WebAssembly work. `pngwrite-demo` and `tiffwrite-demo`
  defaulted their output directory to `.`, and the gates that run every demo
  with no arguments run from the root. They write under `target/` now, the
  files are deleted, and the new gate `litter` fails a run that leaves an
  untracked file in the checkout.

### Added

- **Linux release archives**, `grasm-linux-x86_64.tar.gz` and
  `grasm-linux-arm64.tar.gz`: `grasm`, `libgrasm_rt_abi.a` and
  `BUILD-INFO`. `--native` links with `cc`.
- **CI runs**: on Linux x86-64, Linux arm64, arm64 macOS and x86-64 macOS,
  from 2026-11-26, with Rust pinned to the toolchain the local gates use.
  Before that every result came from one arm64 Mac and a virtual machine on
  it.
- **TIR** (`docs/tir.md`): `grasm tir` prints a checked program with every
  decision the checker made written down, the first stage of the
  self-hosting plan. The `tirtest` gate holds the whole corpus to it.
- **A TIR interpreter written in Grasm** (`tools/tirinterp`), which runs a
  program from its TIR alone. `tirinterp` holds it to `grasm run` on every
  corpus program with a `main`.
- **`u64`**, bit operations (`rotate_left/right`, `count_ones`,
  `leading_zeros`, `trailing_zeros`, `swap_bytes`) on every integer type at
  its own width, and **`StrBuilder` / `ByteBuilder`**, whose appends are
  amortised rather than copying ([T-U64], [L-LIB-BITS-WIDTH],
  [L-LIB-BUILDER]).
- **An aarch64 backend written in Grasm** (`compiler/`, self-hosting stage
  S3, part one): TIR to MIR to machine code to a Mach-O object, on a
  subset of the language. 37 corpus programs build with it and behave as
  the Cranelift build does. `grasm build` still uses Cranelift. Part two
  added heap values -- strings, bytes, lists, tuples, structs, sum types,
  options, maps -- with every reference count change an explicit `inc` or
  `dec` instruction of the backend's MIR, fallible functions by the
  Cranelift build's split-result convention, and the built-in methods and
  one-call built-ins those programs use, arguments past the eighth on the
  stack and places passed `inout`: 289 corpus programs, each leak-free
  and free of uses after free (the new `s3rc` gate). Part three added
  `f64` as a second register class -- selection, allocation, the
  allocation checker and the encoder, AAPCS64's d0..d7 for doubles --
  closures and function values with environments captured by value and
  reference-counted, the higher-order list methods, and generic functions
  by monomorphization, interface methods on generic receivers included:
  474 corpus programs. Part four added the rest: references read, matched
  and written through the shared heap, ranges held as values, effect
  handlers and operations, the parallel maps, `net_workers`, `parallel`
  and `concurrent` blocks and channels, the clock, process and network
  built-ins, raw memory with load-acquire, store-release and the LSE
  compare-and-swap and fetch-add, thread-local cells, C functions called,
  used as values and addressed through the global offset table, `call_c`,
  `export fn`, the builders and the bit operations at a width: all 648
  corpus programs with a `main` that do not link a system library (the
  three that link SDL are set aside, as `difftest` does).
- **Raw memory and atomics**, only inside `unsafe` and only in a package
  that declares the new `mem` capability: an `addr` type, allocation, typed
  loads and stores, and atomic load/store/compare-exchange/add with
  explicit orderings ([T-ADDR], [L-LIB-MEM], [L-LIB-ATOMIC]). `grasm run`
  checks every access in a sandbox; a native build checks none.
- **Function addresses and calls through them**: `mem_fn_addr(f)` is a
  named function's address, a Grasm function's or a C function's, and
  `a.call_c(Sig, ..)` calls the code at an address by the C convention,
  with `Sig` a type alias for its signature. Both are raw-memory operations
  ([T-FN-ADDR], [L-LIB-CALL-C]). `extern fn` takes and returns `addr`, so C
  can be handed a callback -- a `qsort` comparator, a thread's entry -- by a
  compiled build; `grasm run` cannot make machine code for a Grasm function
  and refuses to hand C any address it made up.
- **`export fn`**: an ordinary function that C can also call by its own
  name. Declaring one makes its package perform `unsafe` ([T-EXPORT]).
- **Thread-local cells**: `thread_local POOL: addr` declares one value of a
  layout type per thread, zero until written, and `mem_tls(POOL)` is the
  calling thread's cell, only inside `unsafe` and under `mem` ([T-TLS]).
- **Tuple map keys**: a key may be a tuple of key types, `Map[(str, i64),
  V]`, iterating component by component ([T-MAP-KEY], [E-MAP-ORDER]).
- **The runtime dialect, for the runtime written in Grasm alone**
  ([T-RUNTIME]): a package whose manifest says `runtime = true` may declare
  process cells (`process_local`) and use `mem_process`, `mem_static`,
  `mem_static_len`, `ctx_switch` and `ctx_init`; only the Grasm backend
  compiles such a package, and `grasm run`, `test`, `bench` and the
  Cranelift build refuse it. Every other package is refused each part by
  name. The five names are now built in, so no package may declare a
  function called one of them.

### Changed

- **`grasm build --native` links with Grasm's own linker on arm64 macOS**
  (`compiler/link`, self-hosting stage S4), not `cc`: `grasm-link`, shipped
  beside `grasm` in the release archive and built into `target/release` by
  the gates. It writes the bytes `cc` and `strip -no_uuid` wrote, but for
  one: LC_BUILD_VERSION names no tool, since it is not ld. With
  `GRASM_KEEP_SYMBOLS` the sections and symbols are ld's, without ld's debug
  map. `GRASM_LINKER=cc` links with `cc` as before, for this release; on
  other hosts `cc` still links.
- **The TIR interpreter runs the eight programs that declare a C
  function.** It finds the function in its own process with `dlsym` and
  calls it through `call_c`, as `grasm run` finds one in itself, so
  `tirinterp` now compares every corpus program with a `main` and skips
  none.

## 1.1.0 — 2026-10-20

### Added

- **Fixed-width integers.** `i8 i16 i32 u8 u16 u32` are types of their own
  rather than names for `i64`: a literal takes the type it is written
  against and is range-checked, the types do not mix without `.as_U()` or
  `.try_U()`, and arithmetic wraps to the width ([T-INT-FIXED]). `u64`,
  `usize` and `f32` are refused rather than accepted as aliases that do not
  do what they say.
- **Release archives that carry their runtime.** `scripts/package.sh`
  builds an archive holding `grasm`, `libgrasm_rt_abi.a` and a BUILD-INFO
  naming the commit, and checks it from an empty directory before writing
  its checksum: run, build natively, run the result. v1.0.0 shipped bare
  binaries, with which `grasm build --native` failed.
- **124 libraries in sixteen batches (B47-B62)**, each held by a gate of its
  own to the runtime it ports: CPython 3.13, Go 1.25, Java 17, Node 25,
  Ruby 2.6, Perl 5.34, Lua 5.5, SQLite 3.51, jq 1.7.1, SBCL 2.6.8 and rustc
  1.99. Counted as packages that export a `pub fn`, the set is 1015 libraries
  (`docs/packages-to-1000.md`).
- **The plan for a self-hosted toolchain**, `docs/self-hosting.md`: the
  compiler, its backends, the linker and the runtime in Grasm, with the
  stages, gates and decisions that get there.

### Fixed

- **A replay ran C functions for real.** Under `GRASM_REPLAY` an
  `extern fn` was called again rather than replayed; both engines now stop
  at the first C call of a replay with exit 7.
- **`leakcheck` counted a crash as leak-free.** Only the runtime's own
  `leak check: nothing live at exit` counts now, and a death by signal fails
  the gate.
- **A `for` loop over a list leaked its body's last value** in compiled
  code, one per iteration, as did a `parallel` block's body and each
  `spawn`. `examples/loop_tails.gr` holds all three forms.
- **`grasm lint` called an import unused when only its types were used.**
- **`bigint` turned `i64::MIN` into 0 and back into None.**
- **Gates that judged the wrong thing:** `b40diff` required output from an
  emitter for a document the oracle itself refuses to load; Java oracles
  could report a `null` exception message once HotSpot compiled a hot throw
  site (they now run with `-XX:-OmitStackTraceInFastThrow`); `fmttest` and
  `linttest` read any `.gr` file under the directory, including a
  git-ignored worktree, rather than the repository's own files.

### Added

- **Value structs, and fields stored inline.** A struct field of scalar type
  holds its bits rather than a pointer to a box, and a list or string field
  can live inside the struct too. Eligible structs were chosen by analysis and
  turned on by default. The backend refuses the two ways an inline field could
  be mishandled rather than trusting itself, and a field is addressed by its
  offset instead of its index times eight.
- **Concurrency that runs, not only type-checks.** `grasm_fiber` supplies
  stacks and a context switch; tasks get a run queue, fibers made on first
  turn and a pool of stacks; channels and `chan_select` work in both engines;
  `grasm test --schedules` runs a program under more than one interleaving.
  Actors hold state several tasks may use, exclusive without a lock.
  **1,000,000 tasks run in 22 seconds** on a compiled build and 2,000,000 in
  97, checked by their answer rather than only by the clock.
- **Interfaces.** An `impl` is for a shape and may bring its own parameters,
  and a method may declare an effect row.
- **`bindgen`: C headers into `extern fn` declarations**, with `--link` so the
  result actually links.
- **A pull reader for JSON**, so a program decodes into its own types without
  building a tree first, matching keys as bytes.
- **`net_workers`, and `net_wait` on kqueue**, so concurrent I/O on one thread
  does not poll.
- **A gate for the recursion margin.** `scripts/depthtest.sh` checks the
  10,000 nested calls [E-RECURSION-DEPTH] guarantees on every engine, bisects
  the interpreter's real capacity, and fails if the margin falls under twice
  the guarantee. Nothing had ever measured it, which is how capacity fell at
  least 15% unnoticed.
- **A generated website in `site/`.** Twenty-four pages, no build step for a
  reader and no external request. Every figure is either counted from the
  repository as the page is written or read from the document that recorded
  it, with the date it was taken; an unknown figure name fails the build
  rather than printing blank.

### Changed

- **Speed: the geomean against Rust is 0.965x**, or 0.955x with the harness
  floor taken out of both sides, measured 2026-10-02 on an idle machine at
  load 2.09 against a 0.95x target. Five of eight programs are at or above
  parity; `tree` at 0.51x is what the mean still carries. **No benchmark here
  claims a win over Rust.** What moved it: value structs, inline list and
  string fields, a proved scan that reads its buffer without a bounds check
  per byte, a counted loop running four iterations at a time, small functions
  spliced into their callers, a constant power-of-two divisor becoming shifts,
  a parameter the callee only reads being lent rather than given, interned
  integers in one block, strings built in one buffer, and a map that hashes
  the way Zig's does. Many more optimisations were **measured and not built**,
  which is recorded in `docs/performance.md` so the next person starts from
  evidence.
- **A hello-world static binary is 85.7 KB**, down from 351.1 KB and 3.5x
  inside the 300 KB target, on a **stable** toolchain. All four crates a
  compiled program links are `no_std` and `grasm_rt_abi` supplies the
  allocator and panic handler; `nm` shows no trace of Rust's backtrace
  symbolizer, which was about 135 KB of the old figure. Nine defects came out
  of that work, two of which would have shipped silently.
- **The task scheduler is linear, not quadratic.** A round used to resume every
  live task, so 40,000 tasks took 199 seconds. Per-channel wait queues make a
  round cost what is runnable, and `[E-SCHEDULE]` now wakes the longest-waiting
  sender or receiver instead of going round-robin. That is a change to an
  *experimental* clause and left all 257 conformance programs' output
  identical.
- **The native build compiles 6.9x faster.** One line was making the backend
  quadratic. Compile speed had never been measured before that, which is why a
  superlinear backend could sit there.
- **`publish` requires a `capabilities` key**, and all 838 manifests declare
  one.

### Fixed

- **Two S1 crashes with one cause: spans are not unique across modules.** A
  table keyed by a byte offset collided between files.
- **The compiler was not in its own cache key.** `build_native_incremental`
  keyed a cached object on the module's name, its source and the program's
  signature surface, and on nothing about the compiler doing the compiling, so
  a session spent changing code generation linked yesterday's objects. It
  presented as two programs releasing a value twice and segfaulting natively
  while running correctly under the interpreter, and the output path mattered,
  because the cache lives beside the output.
- **A value struct returned as a tail was released before it was read** — one
  decrement too many, narrowed to nineteen lines, with a silent wrong answer
  on the way to the crash.
- **`replaytest` checked none of the 39 builtins it reported on, and exited 0.**
  Its grep found zero and said so in a message nobody read. It now runs each
  builtin under an empty journal and requires it to refuse, which is what the
  gate was always supposed to mean.
- **Five defects found by auditing rather than by a failure**: two missing
  `EINTR` retries, a reported address length that may exceed its buffer,
  `OnceLock` with no `Drop` where std's has one, and `thread::scope` letting
  its reference escape into a `transmute` — the signature quantified one
  lifetime where std quantifies two.
- **The backend's internal-compiler-error diagnostic was dead in every release
  build.** `[profile.release] panic = "abort"` — required, because the `no_std`
  runtime staticlib cannot unwind — stops the process at the panic site, so the
  `catch_unwind` that turns a Cranelift assertion into an `error:` line never
  ran. The text is now printed from a panic hook, which does run before the
  abort. The process still aborts; a hook can print, it cannot resume.


### Added

- **Five formats a program speaks to sit between other programs.** `shlex`
  splits a command line the way a shell does and quotes so a filename with a
  space in it survives being one. `querystring` is Node's: a key with no `=`,
  a repeated key, a `+` that is a space in a query and a plus everywhere else,
  and a broken escape left alone. `cformat` is `printf` — round-half-to-even
  on the binary value, flags that are a table rather than a guess, positional
  arguments and `*` widths. `configparser` is Python's INI, which lower-cases
  keys, takes `:` as a separator, joins an indented line with a newline and
  interpolates. `pytokenize` splits Python source the way `tokenize` does,
  indentation stack and f-strings included. Checked against Python, Node and
  Perl, with every Python file in `scripts/` tokenized token for token;
  `lang2diff` is a gate. **That is 650 packages.**
- **How five other languages write things down.** `jsnumber` is JavaScript's
  number-to-string and back — shortest round-trip, `toFixed`, `toExponential`,
  `toPrecision`, `Number` and `parseFloat`, which disagree with each other on
  purpose. `tcllist` is Tcl's list format, where quoting is decided per element
  and splitting is not `split " "`. `luaformat` is what `%q` writes and `load`
  reads back, including the padded numeric escape a digit forces and the
  hexadecimal floats Lua prefers. `rubymarshal` reads and writes Ruby's
  `Marshal`, object and symbol back-references included. `perlpack` is `pack`
  and `unpack`: every letter, `/` counts, groups, `@` positions and BER
  integers. 75,569 cases against node, tclsh, lua, ruby and perl themselves;
  `langdiff` is a gate.
- **A multi-track audio editor, and the arithmetic under it.** `audiodsp` is
  gain, fades, equal-power panning, RBJ cookbook filters, echo, two
  resamplers and metering, all in f64; `audiodiff` checks 22 cases against
  ffmpeg's own `volume`, `biquad`, `lowpass`, `equalizer`, `afade` and
  `aecho`, worst disagreement 1.2e-07 of full scale. `apps/mixer` is the
  editor: tracks of clips with their own trim, reverse, gain and fades, a
  filter and an echo per track, undo and redo, a waveform drawn on a decibel
  scale through `tuibox`, keys through `termios`, and a render handed to
  `afplay`, `aplay` or `ffplay`. There is no live stream and no window, and
  `apps/mixer/src/main.gr` says why in its first paragraph. `mixertest` is a
  gate: three engines agree on the self-test *and* on the frame the editor
  draws, a project renders byte for byte identically twice, ffprobe accepts
  the file, and one file through one track matches ffmpeg's own pan exactly.
- **A message broker, and what it took to make one.** `apps/broker` serves
  topics over a length-framed binary protocol, keeps an append-only log per
  topic in segments with a CRC per record, delivers to subscribers as records
  are written, and replicates to a follower — which is a subscriber that
  appends at the leader's offsets, so there is one protocol rather than two.
  `brokerwire` is the framing and `topiclog` the storage, both usable without
  a socket. It is one process and one `net_wait` loop, because `spawn` does
  not carry `net` and `parallel` is not multicore; `docs/apps-phases.md`
  records the numbers and the ceiling. `brokertest` is a gate: three engines
  agree on the self-test, a live server publishes and subscribes over a real
  socket, SIGKILL during a write loses only what was never acknowledged and
  the offsets continue, and a follower's segments match the leader's byte for
  byte.
- **Four formats the Unix toolbox writes.** `posixcksum` is `cksum`'s POSIX
  CRC and the two historic `sum` algorithms. `opensslenc` reads and writes
  `openssl enc` files — `Salted__` headers, PBKDF2 or the legacy
  `EVP_BytesToKey`, AES in CBC, ECB and CTR — and `aes` gained the inverse
  cipher it needs. `sshcert` reads OpenSSH certificates, prints what
  `ssh-keygen -L` prints and verifies Ed25519, P-256 and RSA CA signatures.
  `terminfo` reads compiled terminfo entries with a capability table
  generated from `infocmp` itself, and prints them as `infocmp -1` does for
  every entry on the system. 8,452 cases against the tools; `unixdiff` is a
  gate.
- **More of git without git.** `gitrefname` is `git check-ref-format`:
  which names git accepts for a ref or a branch, with refspec patterns and
  normalizing. `gitcolor` turns `color.*` settings into the escape codes git
  writes. `shortlog` is `git shortlog` over a log's text, with `-s`, `-n`,
  `-e`, `-c` and the `.mailmap`. `gitrawdiff` reads and writes `git diff
  --raw`, quoted paths, renames, copies and the combined form of a merge,
  with and without `-z`. `gitbundle` reads and writes bundle headers,
  versions 2 and 3, SHA-1 and SHA-256, with filters. 31,154 cases against
  git itself; `gitwirediff` is a gate.
- **The formats Python writes its own data in.** `pyliteral` reads exactly
  what `ast.literal_eval` reads — every number notation, every string
  prefix and escape, containers, and the one sum that writes a complex
  number — keeps Python's idea of which dict keys are equal, and writes
  values back as `repr` does, with the unprintable characters escaped from
  a table generated out of Python's Unicode database. `pymarshal` reads
  `marshal` data at every version, back-references included, and writes it
  byte for byte as versions 0 to 2 do. `prettyrepr` is `pprint.pformat` with
  every option. `floatmath` is the float operations with one right answer:
  `fsum`, `nextafter`, `ulp`, `frexp`, `ldexp`, exact `fmod`, IEEE
  `remainder`, and `float.hex`/`float.fromhex` with half-even rounding.
  `getopt` is `getopt.getopt` and `gnu_getopt`, including 3.14's optional
  values. 91,589 cases against Python; `pydatadiff` is a gate.
- **The network as the C library describes it.** `inetaton` reads IPv4
  addresses as `inet_aton` does — `127.1`, octal `017`, hex `0x7f`, text
  after a space ignored — which is what a check has to use when another
  program will connect to the address; `pton` is the strict reading.
  `netdb` answers `getservbyname`, `getservbyport` and `getprotobyname` from
  the files themselves. `rfc2822date` reads mail dates as
  `email.utils.parsedate_tz` does, keeping `-0000` apart from `+0000`, and
  writes them as `formatdate`. `maildir` is Maildir's file-name rules and
  flag conversions to mbox, MH and Babyl, as Python's `mailbox` has them.
  `ftpwire` is the control connection's text as `ftplib` reads it:
  multi-line replies, passive-mode replies, quoted directory names, MLSD.
  146,551 cases against Python and this machine's C library; `net3diff` is
  a gate.
- **Python's text tools.** `ndiff` is `difflib.Differ` line for line — the
  fuzzy pairing of similar lines and the `? ` lines marking what changed
  within one — and `restore` recovers either side from its output.
  `formatfield` parses and fills `str.format` templates with Python's own
  field grammar, including the corners where `{[}` is a field and `{!}}` is
  a conversion. `stringtemplate` is `string.Template`, `expandvars` is
  `os.path.expandvars` and `expanduser`, and `z85` is ZeroMQ's base-85 as
  `base64.z85encode` writes it. `closematch` gained difflib's junk
  elements, which `ndiff` needs. 37,750 cases against Python, including
  every string of up to five characters from the field grammar's alphabet;
  `text2diff` is a gate.
- **The encodings text actually arrives in, as opposed to the ones it is
  labelled with.** `cp932` is the Shift-JIS Windows writes — with NEC's
  circled numbers and IBM's extended kanji, and with Microsoft's mapping of
  the six characters where it and JIS disagree, which is the "wave dash
  problem". `cp949` is Korean with all 11,172 modern syllables, where EUC-KR
  has 2,350. `big5hkscs` is Traditional Chinese as Hong Kong writes it, with
  about 1,700 characters outside the Basic Multilingual Plane and four byte
  pairs that are a letter and a combining mark. `ebcdic` is five mainframe
  code pages, and splits record files on EBCDIC's own newline, which does not
  decode to `\n`. None of the tables were typed: `scripts/gen_dbcs.py`
  decodes every byte pair with Python's own codec and writes the package.
  107,765 cases in both directions; `dbcsdiff` is a gate.
  `docs/packages-to-650.md` is the tracker from here.

### Changed

- **`formatspec` formats floats now.** It refused `f`, `e`, `g`, `%` and the
  bare precision because doing them means correctly-rounded decimal
  conversion, and claiming that without doing it would have been worse than
  leaving it out. `shortestfloat` supplied the conversion, so the caveat is
  gone and the gate grew from 15,519 cases to 19,567 — every presentation
  type over a hundred doubles including the infinities and the subnormals.
  `g` is the one worth reading twice: its precision counts significant
  digits, a precision of zero means one, and the choice between fixed and
  scientific is made on the exponent *after* rounding, so `{:.2g}` of 99.9
  is `1e+02`. A bare precision with no type is `g` that switches to an
  exponent one step sooner and keeps a digit after the point, which is why
  `{:.1}` of zero is `0e+00` where `{:.1g}` is `0`.

### Added

- **Five packages that finish reading a git repository without git.**
  `gitrefs` reads `packed-refs` and loose refs, with loose ones winning —
  not a preference: `git pack-refs` writes the packed file and deletes the
  loose files afterwards, so a loose ref that still exists is either newer or
  the only copy. It also keeps the `^` line a packed annotated tag carries,
  which `git show-ref` does not print and which a tool resolving a tag to a
  commit needs. `gitreflog` reads where a ref has been, parsing from the tab
  backwards because a name may contain spaces and most do. `gitmodules` reads
  what a repository says about the repositories inside it, and asks the two
  questions that come from real vulnerabilities: does the path stay inside
  the working tree, and is the URL a location rather than an option.
  `gitdate` renders the timestamp in an object the six ways git renders it,
  in the writer's own offset rather than the reader's. `gitobjectid` computes
  the shortest abbreviation unique in a given set of objects, which is what
  `git rev-parse --short` prints and why a stored short id eventually stops
  working. 156 cases against `git show-ref`, `git reflog`, `git config
  --list`, `git log --date=` and `git rev-parse --short`; `repodiff` is a
  gate.

  **That is 600 packages.**

- **The three files around an SSH signature.** `sshprivkey` reads
  `-----BEGIN OPENSSH PRIVATE KEY-----`, a format documented in OpenSSH's
  own source and no RFC. An encrypted key still parses: the header and the
  public key are never encrypted, so "is this key encrypted, and whose is
  it?" — the question most callers actually have — is answerable without a
  passphrase, and this never needs to hold one. `allowedsigners` reads the
  file that turns a verified signature into a name, keeping the `namespaces`
  option as the restriction it is rather than a label, and splitting options
  on the commas outside quotes. `gitstripspace` cleans a commit message the
  way `git stripspace` does, and takes the subject as the *first paragraph*
  rather than the first line — which is what `git log --format=%s` prints and
  what a tool taking the first line disagrees with. 74 cases against
  `ssh-keygen -y`, `ssh-keygen -l`, `git stripspace` and `git log --format`;
  `signingdiff` is a gate.

- **A stable name for a change, and a way to check who signed something.**
  `patchid` reproduces `git patch-id`: the same fix cherry-picked onto three
  branches has three commit hashes and one patch id, because the line numbers
  in each hunk header and all whitespace are stripped before hashing. That is
  what `git cherry` and every "already upstream?" check are built on, and it
  is why a patch that survived a mail client's reflowing still matches. The
  consequence worth knowing is written in the source: two changes differing
  only in whitespace share an id, so it is not a checksum. `sshsig` verifies
  `ssh-keygen -Y sign` signatures — the format git uses to sign commits with
  an SSH key, which needs no keyring beyond the `authorized_keys` people
  already keep. What is signed is not the message but a structure naming the
  namespace and holding a hash of it, which is what stops a signature made
  for one purpose being replayed as another. ed25519 signatures are checked
  cryptographically through the tree's own implementation; an RSA or ECDSA
  one is parsed and reported rather than claimed, because a verifier that
  returns true for what it did not examine is worse than none. 105 cases
  against `git patch-id` and `ssh-keygen`; `gitsigndiff` is a gate.

- **The parameter encoding behind every non-ASCII attachment name.**
  `rfc2231` reads `filename*=UTF-8''%D0%BE...` and the numbered
  continuations that split a long value across several parameters, joining
  them in order and decoding the two charsets that account for almost all of
  it. A charset it does not know is reported as undecoded rather than
  guessed at, because a wrong guess produces a filename that looks plausible
  and is not the one that was sent. `base64mime` wraps base64 at 76
  characters the way a MIME body needs and reads back whatever somebody
  else's encoder produced — broken at 64, at 72, with CRLF, with the padding
  missing — while still refusing a character outside the alphabet, which
  means corruption rather than re-wrapping. `dbmdumb` reads the two-file
  format `dbm.dumb` writes and `shelve` is built on; its index is
  ISO-8859-1 rather than UTF-8, so it is taken as bytes, which is what a
  key holding 0xFF needs. 74 cases against `email`, `base64` and `dbm.dumb`;
  `paramdiff` is a gate.

- **What happens to a password before it is hashed.** `saslprep` is RFC 4013,
  which SCRAM requires and `postgres` therefore needs: two people typing what
  they believe is the same password on two keyboards can produce different
  bytes — a non-breaking space, a precomposed `é`, a fullwidth letter from an
  IME — and without preparation one of those logins fails and nobody can say
  why. It is nameprep with two differences: no case folding, because a
  password is case-sensitive, and ASCII control characters prohibited where
  nameprep leaves them alone. A *stored* string may not contain an unassigned
  code point and a *query* string may, so that a password stored today still
  verifies after a Unicode update; `prepare` takes which it is rather than
  guessing. `unicodeescape` reads and writes the backslash escapes in a
  source literal — where an unknown escape keeps both characters and a
  truncated one is refused rather than guessed at. `passwdfile` reads
  `/etc/passwd`, `/etc/group` and `/etc/shadow`, keeping apart the three
  things a shadow field can mean: a hash, `*` or `!` for an account no
  password will open, and *empty*, which means no password is needed at all.
  82 cases against `stringprep`, `unicode_escape`, and `pwd` and `grp`
  reading the same machine's files; `prepdiff` is a gate.

- **Three files git keeps beside a repository.** `gitindex` reads
  `.git/index` — the staging area, which is a complete snapshot of the next
  commit rather than a list of changes, and where a merge conflict lives as
  three entries for one path instead of one. All three index versions,
  including version 4, which reuses part of the previous path and does not
  pad, so a reader that assumes padding reads rubbish from the second entry
  onwards. The trailing SHA-1 is verified, because a truncated index is
  otherwise indistinguishable from a valid one until the names stop making
  sense. `gitattributes` reads what a repository says about each path,
  expands macros, and keeps *unset* and *unspecified* apart — the second
  means "fall back to git's own guess", and collapsing them gives the
  opposite behaviour on the files where it matters. `mailmap` applies the
  file that says two commits were by the same person, including the form
  that tells apart two people who once shared a machine account. 72 cases
  against `git ls-files --stage`, `git check-attr` and `git check-mailmap`;
  `gitfilediff` is a gate.

- **Four more encodings, three of them seven-bit.** `utf7` is what non-ASCII
  looked like before 8BITMIME and is the basis of the encoding IMAP uses for
  mailbox names, so a client without it cannot show a folder by the name its
  owner gave it. Its awkward parts are all in the encoder: the base64 is of
  UTF-16 rather than UTF-8, the run has no padding, and the closing `-` is
  written only when what follows could be mistaken for more of the run — a
  `+` already inside a run is just another character, while one interrupting
  plain text is its own escape. `utf32` is the fixed-width encoding without
  surrogate pairs, which refuses surrogates and anything past 0x10FFFF
  rather than passing them through. `iso2022kr` and `hzgb` are the Korean
  and Chinese escape encodings; both go through the tables `euckr` and
  `gb18030` already carry rather than keeping a second copy, and both have
  one rule that catches implementations which assume they resemble
  ISO-2022-JP: Korean's designator appears once, before the first shifted
  run and never again, and HZ's switches are `~{` and `~}` with `~~` for a
  literal tilde. 700 cases against Python's codecs; `encoding5diff` is a
  gate.

- **The shortest decimal that reads back as the same double.**
  `shortestfloat` prints `0.1 + 0.2` as `0.30000000000000004` — not `0.3`,
  which is a different number, and not `0.29999999999999999`, which is the
  same number and does not look like it. It is done with exact integer
  arithmetic over `bigint` rather than in floating point: a double is
  `m × 2^e`, so rounding it to k digits is a question about integers. Slow
  and right, where the fast algorithms are several hundred lines of tables
  and proofs. `formatspec` and `picklefile` each had to write down a float
  caveat for want of this. 22,653 cases against `repr` and `%.*f`, including
  eighteen thousand random bit patterns.

- **Internationalised domain names.** `idna` is IDNA2003 — nameprep's four
  steps, with the tables generated from Python's own `stringprep` — so that
  `MÜNCHEN.de` and `münchen.de` become the same bytes. `punycode` gained a
  decoder, and lost a bug: RFC 3492 appends the delimiter after the basic
  code points whether or not anything follows, so an all-ASCII label encodes
  to `example-`; without it a decoder reads the whole label as encoded digits
  and produces three characters nobody asked for. `encode_domain` never hit
  the case, which is why it went unnoticed. `idnadiff` and `floatreprdiff`
  are gates.

### Fixed

- **`patchid` disagreed with `git patch-id` about binary files.** A binary
  diff has no hunks, so git hashes the `diff --git` line and the two blob
  hashes off the `index` line — not the `Binary files … differ` line, which
  contributes nothing — and then does not hash the `diff --git` line of
  whatever file comes next, having already consumed it. Both were wrong here,
  which made the id wrong for every commit touching a binary file. Found when
  a rebuilt `.wasm` entered the gate's corpus, which is this repository's own
  history.

- **`jsnumber` lost the sign of negative zero.** `Number("-0")` and
  `parseFloat("-0")` applied the sign by subtracting from zero, and IEEE-754
  says `0.0 - 0.0` is *positive* zero — so `-0` parsed to `0`, and with it
  went `Object.is(-0, 0)` being false and `1 / -0` being `-Infinity`. It
  multiplies by -1 now. (The text is the same either way: the specification's
  `ToString` and `toFixed` both test `x < 0`, which -0 is not.)

- **`par_map` refused the cores to the work that wanted them most.** The
  runtime decided by counting elements — fewer than 256 meant one core,
  whatever was in them — so a thousand-element `x * x` was threaded and an
  eight-clip audio mixdown, each clip forty milliseconds of filtering, was
  not. It now computes the first element on the calling thread, times it, and
  splits the rest when what remains is worth more than the spawns. A
  compute-bound eight-element `par_map` went from 2.09 s to 0.90 s. The answer
  is unchanged — the function is effect-free and each worker writes its own
  indices — and `spec/conformance/T-PAR-MAP-SMALL.gr` is the case that keeps
  it that way.

- **The compiled backend refused an `inout` argument that was not a plain
  variable**, through a module-qualified call and through a method receiver —
  "inout arguments that aren't plain variables" — though a plain call accepted
  one and the interpreter accepted all three. So a program keeping its state
  in one struct could not hand a piece of it to a package function that
  appends to it. `spec/conformance/T-INOUT-PLACE-ARG.gr` is the regression
  case.

- **`mailmap` did not map the way git does.** An entry that only fixes a
  name replaced the commit's address with the entry's spelling of it, so
  `Jane <JANE@X>` under `Jane Doe <jane@x>` became `jane@x` where git keeps
  `JANE@X`; names were compared exactly where git ignores their case; two
  lines for one address did not combine, where git takes the name from one
  and the address from the other; a `#` anywhere started a comment, where
  only one at the start of a line does; and addresses were trimmed. It is
  now `read_mailmap_line`, `add_mapping` and `map_user` as git has them,
  checked by 2,400 `git check-mailmap` cases over generated mailmaps as well
  as the original 72. Found by `shortlog`'s differential.

- **`grasm fmt` indented the doc comment of any declaration that followed a
  sum type**, taking the indent of the last variant. A comment now takes the
  indent of the code after it; the tree is reformatted.

- **A write that ended at a reference-valued field went through the
  reference instead of replacing it, in the interpreter.** `node.next =
  other`, where `node` is a `ref` and `next` holds one, wrote `other` over
  whatever the old `next` pointed at: the field kept its old reference, and
  every other holder of that node saw it replaced — or, when the shapes did
  not match, the next read panicked `has no field`. The compiled backend
  replaced the field, so the two disagreed. A path ending at a reference now
  names the place holding it, which is what [T-REF-WRITE] says, and
  `T-REF-WRITE.gr` checks both a field reached through a reference and one in
  a plain struct. Found by `pyliteral`, whose parse tree is exactly this
  shape.

- **`shortestfloat` printed 46 powers of two with a digit too many.** At a
  power of two the doubles below are half as far away as the doubles above,
  so the interval that reads back as the double is lopsided, and the nearest
  decimal of a given length can fall outside it while the neighbour on the
  other side falls inside. It tried only the nearest; `2^-381` came out as
  `5.0758836746312984e-116` where Python prints `5.075883674631299e-116`.
  Both neighbours are tried now, nearest first, and the gate covers every
  power of two — random doubles almost never have an all-zero mantissa,
  which is how 22,751 cases missed it. Found by `pymarshal`'s differential.

- **`punycode.encode` left off the delimiter for an all-ASCII label**, which
  made its output undecodable by every other implementation. `encode_domain`
  is unaffected — it leaves ASCII labels alone — and the demo that asserted
  the old behaviour now asserts the RFC's.

- **Two formats the other end still speaks.** `xmlrpcwire` marshals XML-RPC
  request and response bodies — supervisord, Odoo, a good deal of WordPress
  and a long tail of internal services — where the type of every value is
  written down in the document, so a reader never has to guess whether `1`
  was a number or a string. It gets the three rules implementations disagree
  about right: an untyped `<value>` is a string, `<i4>` is `<int>` under the
  original implementation's name, and a fault travels with HTTP 200, so a
  client that only reads the status sees success. `difftext` writes unified
  and context diffs byte-identical to `difflib`'s, which matters exactly
  when the output is fed to something else: `patch` rejects a diff whose
  `@@` line is off by one, and both of the ways to get it wrong — a
  one-line range written `-5,1`, an empty range written `-1,0` — look
  reasonable. It builds on `closematch`, which gained `matching_blocks`.
  404 cases against `xmlrpc.client` and `difflib`: `xmlrpcdiff` and
  `difftextdiff` are gates.

- **Two packages for reading and writing what Python does.** `picklefile`
  reads pickles — protocols 0 to 5, the memo, contexts, every integer
  encoding — and refuses the four opcodes that name and call a Python
  callable, which is what makes a reader safe where a full unpickler is a
  remote-code-execution primitive with a friendly name. The handful of pure
  constructors Python uses to store `bytes`, `set` and `frozenset` at older
  protocols are allowed by name and nothing else is. A structure that
  contains itself is refused rather than returned one level deep.
  `formatspec` is the mini-language after the colon in `{n:>8,d}`, for
  integers and strings: fill, alignment, sign, `#`, the leading zero that is
  not a width digit, grouping every three digits or every four in hex,
  precision, and the presentation types. Float presentations are refused
  rather than approximated — correctly-rounded decimal conversion is its own
  piece of work. 15,868 cases against `pickle` and `format()`:
  `picklediff` and `formatspecdiff` are gates.

- **Two packages whose whole purpose is agreeing with somebody else.**
  `mersenne` is MT19937 — a worse generator than the xoshiro256** `random`
  already has, and the only right answer when a paper says "seeded with
  12345" or a fixture came out of a Python script, because "random" in those
  sentences means this exact algorithm. Seeding is what differs between
  languages, not the generator, so `python_seeded` reproduces what
  `random.seed(n)` does. `gettextmo` reads compiled `.mo` catalogues, which
  is what `msgfmt` produces and what every translation that exists is stored
  in: both byte orders, contexts and plurals hidden inside the key, and the
  `Plural-Forms` rule evaluated as the C expression it is — Japanese has one
  form, English two, Polish three, Arabic six, and a reader that hardcodes
  "one or many" is wrong for most of the world. 1,356 cases against Python's
  `random` and `gettext`: `mersennediff` and `gettextdiff` are gates.

- **Two more ways to write Japanese, and the country table.** `eucjp` is the
  Unix encoding of JIS X 0208 — every byte of a multi-byte character has its
  high bit set, which is the property Shift-JIS gives up and the argument
  that produced UTF-8. `iso2022jp` is the seven-bit, stateful one that
  Japanese email is still in, where escape sequences switch character set and
  a stream that ends in kanji is a stream the next reader cannot start. Both
  go through the 6,879-entry table `shiftjis` already carried rather than
  copying it; the conversion between the two byte layouts is arithmetic.
  `iso3166` is the country codes, their names and the time zones each uses,
  taken from the tz database's `iso3166.tab` and `zone.tab` — which is also
  what the gate re-reads, so a tzdata update fails the gate instead of
  leaving the table quietly stale. The alpha-3 and numeric codes are
  deliberately absent: no table on a normal machine carries them, and
  writing 249 of them from memory is the thing rule 6 exists to prevent.
  27,789 cases: `japanesediff` and `iso3166diff` are gates.

- **Three packages about who a machine lets in.** `unixcrypt` computes the
  password hashes in `/etc/shadow` and `.htpasswd` — md5crypt, Apache's
  `$apr1$`, sha256crypt and sha512crypt — which is what checking an existing
  account database needs; none of them should be chosen for something new,
  and `argon2`, `scrypt` and `bcrypt` were already here for that. `sshkey`
  reads an `authorized_keys` line, its length-prefixed blob, and both
  fingerprint formats `ssh-keygen -l` prints, and splits the options on the
  commas that are not inside a quoted value — the difference between one
  `command="a,b"` restriction and two. `crc64` is the ECMA-182 checksum `.xz`
  uses by default, which `xzfile` could previously read past and not verify;
  it now verifies it, and eight more gate cases flip each of those bytes in
  turn. Checked against `openssl passwd`, the sha-crypt specification's own
  vectors and `ssh-keygen`: `unixcryptdiff` and `sshkeydiff` are gates.

- **Compression that compresses, and a reader for `.xz`.** `zlib` could read a
  deflate stream and could write exactly one kind — stored blocks, deflate's
  word for "no compression" — so `gzip`, `zip` and `png` could all emit files
  that other tools accept and that nothing made smaller. `deflate` is the
  encoder: LZ77 matching through hash chains, fixed-Huffman blocks, and a
  stored block whenever that is smaller, so incompressible input costs five
  bytes rather than growing. `gzip` is RFC 1952 in both directions, with the
  optional header fields, multiple members, and the trailer actually
  verified. `xzfile` reads `.xz` down to the range decoder — container,
  LZMA2 chunking with its state resets, LZMA itself, and the index and footer
  checked, which is what catches a file whose blocks each decoded cleanly and
  which is still not the file that was written. Checked against Python's
  `zlib`, `gzip` and `lzma` over 194 cases including corrupted ones;
  `compressdiff` is a gate. Dynamic Huffman blocks are not implemented and
  the roadmap says so rather than the package implying otherwise.

- **Six packages for things that were decided a long time ago.** `md5`,
  because a `MD5SUMS` file beside a download cannot be checked without it and
  version 3 UUIDs name it in their definition; `uuidnamed`, the v3 and v5
  UUIDs built on MD5 and SHA-1; `base32hex`, RFC 4648's other alphabet, whose
  whole point is that encodings sort the way the bytes do; `filemode`, the ten
  characters `ls -l` prints, including the three that replace an execute
  column rather than adding one; `htmlentities`, all 2231 of HTML's named
  references, where `htmlparse` knew a dozen; and `closematch`, the
  `difflib` ratio behind every "did you mean", auto-junk cutoff included.
  Checked against `hashlib`, `uuid`, `base64`, `stat`, `html` and `difflib`
  over 590 cases: `md5diff`, `enc4diff` and `closematchdiff` are gates now.
  `docs/packages-to-600.md` is the tracker from here; the 200 one is closed.

### Changed

- **Fifty-three clauses promoted from `provisional` to `stable`**, taking the
  stable set to 167 of 239 — forty-nine on 2026-09-10 and four more on
  2026-09-13, when their clause texts passed a month unchanged and the same
  audit cleared them. Nothing about the language changed; what changed is
  what 1.0 promises not to break. Each was checked against the five-part test in
  `docs/stability.md` on its own evidence — a conformance program passing under
  both engines, a program history with no expectation ever reversed, an age past
  a month, a clause text that admits nothing unfinished, and no membership of an
  area with open design work. Thirty provisional clauses did not pass and are
  listed with their reasons in the commit; `E-RECURSION-DEPTH` passed and was
  held back anyway, because the stack check its text describes is being looked
  at.

- **The allocation path resolves one thread-local instead of four.** On macOS a
  thread-local is a call, and `sample` put that call at the top of the profile
  of the allocation benchmark with about a third of the samples: the allocator
  asked for three separate ones and releasing a value asked for two. They are
  one structure now, and the "is a region open" test reads a counter rather than
  borrowing a `RefCell`. Paired measurements, best of nine alternating runs:
  `tree` 1.19x, `wordfreq` 1.10x, `sort` 1.03x, and no change to the programs
  that do not allocate. The machine was not idle, so `benchmarks/README.md`
  keeps its own table and is due a re-measure.

### Added

- **The package set passed 500** — 513 directories that are not group demos, of
  which 31 are gate harnesses. The eight batches that took it there are in
  `docs/ecosystem-roadmap.md`, each checked against the implementation that owns
  its format, and thirteen of those checks became gates.

## 1.0.0 — 2026-08-31

The release bar in `docs/release-scope.md` is met: **S1 zero, S2 zero**, every
gate green, and every known S3/S4 in `docs/known-issues.md` with a reproducer.

What 1.0 commits to is the 113 clauses listed `stable`, not the whole language:
79 clauses are `provisional` and 46 `experimental`, and those tiers mean today
exactly what they meant yesterday. A version number is not a promotion.

### Added

- **`grasm fmt` formats**, rather than only indenting. Each line is reprinted
  from its tokens, so the output depends on the program and not on the
  whitespace it arrived with. `crates/grasm_syntax/tests/fmt_preserves_tokens.rs`
  requires the token stream to be identical before and after across every `.gr`
  file in the tree, and idempotence in the same pass; `scripts/fmttest.sh`
  requires the tree to be in that form. `spec/conformance/L-WHITESPACE.gr` is
  exempt by name — its odd layout is the fixture.

- **`grasm lint`**, over the syntax tree: unused bindings, unused parameters,
  unused imports, shadowing, and over-long functions — the five rules
  `apps/grlint` names as needing a tree rather than lines. A name counts as
  used only when it is *read*, so `var n = 0` followed by `n = 1` is an unused
  binding. `scripts/linttest.sh` requires it to report on every program it can
  parse without falling over.

- **A monotonic clock and a sleep**: `monotonic_millis()` and
  `sleep_millis(n)`, `[L-LIB-CLOCK]`, in all three engines. The wall clock
  moves backwards; a duration measured with it goes negative twice a year. On
  wasm32 the embedder supplies both, as it already did the wall clock. A replay
  does not sleep.

- **Certificates, in Grasm**: `packages/asn1` (DER), `packages/p256`
  (verify-only P-256) and `packages/x509`, checked by `scripts/cert_diff.sh`
  against OpenSSL over 30 certificates — signature verdicts, DER structure node
  for node against `openssl asn1parse`, every certificate also presented with a
  byte changed inside the signed region, and an RSA certificate that must be
  refused rather than accepted. It checks one signature against one key: no
  chain building, no trust store, no dates, no hostname matching.

- **`packages/termios`**, raw terminal mode with no new builtin. `extern fn`
  reaches libc, `bytes` crosses as a pointer, and what C writes through it is
  visible coming back — which is all `tcgetattr` needs. Verified under a real
  pty, not reasoned about.

### Fixed

- **F92**: a value produced by the last expression of a loop body was handed to
  nobody and never released. A loop body is a block in statement position, and
  neither `while` nor `for` released its tail. One helper, called from every
  loop form, so a fourth cannot be added that forgets.

- **A gate reported the opposite of what it found.** `set -o pipefail` with
  `… | grep -q …`: `grep -q` exits at the first match, SIGPIPE kills the
  upstream, and the pipeline's status comes from *that* — so it failed exactly
  when the pattern matched, and only on inputs long enough that the upstream
  was still writing. Two runs of the same gate on the same tree disagreed.
  Eight sites across five scripts; `gatecheck` now refuses the combination.

- **A wasm import no embedder supplied.** Adding `monotonic_millis` added
  `env.grasm_monotonic_millis` to the module's imports, and a missing import is
  an instantiation failure — all 256 programs failed at once with nothing
  pointing at the cause. `wasmtest` now reads the import section out of the
  module and fails if any embedder does not supply every entry.

- **`\s` in a gate's `grep -E`** is not POSIX, so the gate's answer depended on
  which grep was installed.

- `spec/stability.md`'s own tally had drifted by eleven clauses. It is now
  checked by `crates/grasm_spec`.


- **GrasmWire**, a VPN protocol written entirely in Grasm. 2,580 lines from
  the field arithmetic up, against a budget of five thousand:
  `packages/x25519`, `chacha20`, `poly1305`, `chachapoly`, `blake2s`, `hkdf`,
  `noise` and `grasmwire`, with `apps/grasmwire` as the endpoint. Nothing
  underneath but the compiler — no C, no `.rs` in the protocol, nothing
  shelling out.

  Every primitive that has published vectors is checked against them: RFC 8439
  for the cipher, the authenticator and the AEAD, RFC 7693 for the hash, RFC
  7748 for the curve — both scalar multiplications and the whole §6.1 exchange
  — and all three RFC 5869 cases for the key schedule. The handshake has no
  published vectors, because the construction is Noise_IKpsk2 and the
  identifier string is this protocol's own, so it is checked as nineteen
  properties plus three pinned values. The protocol layer is forty-five more.

  **Every package below the endpoint declares no capabilities at all.** The
  curve, the hash, the AEAD, the handshake and the protocol cannot open a
  socket or read a clock, and `grasm deps` says so. A handshake needs
  randomness and a clock but not the *capability* to reach either: both arrive
  as arguments. That is also what makes three minutes of session lifetime
  testable in no time at all, and what let the handshake be pinned.

  It is **not wire-compatible with WireGuard** and the reason is one line — a
  different identifier string. Claiming compatibility would mean testing
  against a peer this project does not have. `docs/grasmwire.md` has the rest,
  including the one piece that is missing and why it is not being added blind.

- GrasmWire's four post-handshake behaviours, each demonstrated between two
  running processes rather than only asserted. It **rekeys**: a new ephemeral,
  a newer timestamp, both sides landing on the same replacement session, and
  traffic carried under keys that differ from the old ones. It **follows a peer
  that moves**, and only on a datagram that authenticates — moving on an
  unauthenticated one would let anyone redirect a live session by spoofing a
  single packet. It **refuses a recording**, on the timestamp. And **under load
  it stops allocating**: it answers an initiation with a cookie keyed to the
  sender's own address, remembers nothing, and requires `mac2` on the retry.

- `chacha20.hchacha` and `chachapoly.xseal`/`xopen` — HChaCha20 and
  XChaCha20-Poly1305, which the cookie needs and which nothing else here did.
  A 12-byte nonce is safe when a counter guarantees it never repeats; a cookie
  has no counter, goes to whoever just wrote in, and is sealed under a key that
  does not change, so the nonce must be random — and 96 random bits collide
  around 2^48. HChaCha20 is the same twenty rounds with the final addition left
  out, which is the whole construction rather than an optimisation, and it
  matches the XChaCha20 draft's vector.

- `udp_recv_from(h) -> (bytes, str, i64) ! IoError`, in all three engines. A
  datagram socket has no fixed peer, so `udp_recv` dropping the sender's
  address meant a receiver could only answer peers it was configured with in
  advance — which rules out roaming, one of the things a VPN is *for*. Found
  by writing one. `agreetest` holds the three engines to one answer, and
  `udp_recv` stays for callers that already know where to reply.

- `scripts/grasmwire_e2e.sh`, the thirty-first gate. Two real processes over
  real UDP with fresh ephemeral keys: both derive the same session hash without
  either sending it, three IP packets go through the tunnel and come back
  unchanged, a recorded first message is refused on its timestamp, a valid
  handshake from an unlisted key is refused, and two runs never produce the
  same session.

### Changed

- `[L-LIB-ARGS]`: `args()` was described as "arguments after `--`", which is
  true under `grasm run` and not true of a compiled binary, where there is no
  separator to strip. The behaviour was already right and already checked by
  `agreetest` in all three modes; only the one-line summary was wrong.

- `packages/http` and `packages/http_server`: the first two libraries of a
  first release. `http` parses requests, renders responses and routes with
  `:param` and `*` segments, and **declares no capability** — it cannot open
  a socket, and the compiler checks that rather than the README claiming it.
  `http_server` owns the accept loop and declares `io` and `net`. Both are in
  the corpus, so three engines are held to one answer on every run; the socket
  round trip is opt-in behind `-- serve`.
- `site/`: sixteen pages, generated by `scripts/site.py` from one template.
  Every figure it states is computed — from the tree, or from
  `site/facts.json`, which `scripts/allgates.sh` writes after every gate
  passes. `scripts/site.py --check` fails when the pages, the figures or the
  run disagree.
- `packages/bytes_codec`, `packages/time`, `packages/random`,
  `packages/uuid`, `packages/path`, `packages/url`, `packages/log`,
  `packages/csv`, `packages/cli`, `packages/testing`, `packages/toml`,
  `packages/resilience`, `packages/cache`, `packages/crypto_hash`,
  `packages/regex`, `packages/fs`, `packages/jwt`, `packages/cors`,
  `packages/dotenv`, `packages/sanitize`, `packages/metrics`,
  `packages/errors`, `packages/trace`, `packages/redis`,
  `packages/websocket`, `packages/password`, `packages/protobuf`,
  `packages/postgres`, `packages/xml`, `packages/oauth2`: the first
  wave of the release library, planned in `docs/packages-plan.md`. All but
  `log` declare **no capability at all** — a calendar, a seeded generator, path
  arithmetic and URL text are computation, and the reach each one is usually
  bundled with (the clock, the entropy pool, the disk, the socket) stays with
  the consumer. `log` is the other lever: logging is an *effect*, so a library
  that logs declares `Log` and not `io`, and what logging means is decided
  where the handler is installed.
- `packages/http` now takes its percent coding and query parsing from
  `packages/url` rather than carrying a second copy.
- `packages/xml`: parse and render, with **no DTD and no external entities**.
  That is not a gap: an external entity is a parser that fetches a URL
  somebody else wrote, which is XXE, and every parser that has one has had the
  vulnerability. A DOCTYPE is skipped without being read and an unknown entity
  is then refused, so there are two independent reasons the file is never
  opened — and it is why this package can declare no capabilities and mean it.
- `packages/oauth2`: the authorisation-code flow with PKCE and client
  credentials. PKCE is checked against RFC 7636's own vector, and is not
  optional — `authorize_url` takes a challenge and offers no version without
  one. Neither is `state`, and `callback_matches` compares it in constant
  time. Against a real provider this needs TLS, which the plan lists as
  blocked.
- `packages/protobuf`: the wire format — varints, zigzag, packed repeated
  fields, nested messages. A message without its schema still reads, which is
  what lets one be forwarded or inspected. **Not gRPC**: that is protobuf over
  HTTP/2 over TLS, and this language has neither.
- `packages/postgres`: the version 3 wire protocol and **SCRAM-SHA-256**,
  which is what PostgreSQL 14 and later default to — checked against RFC
  7677's own vector, so the proof and the server signature are values anybody
  can look up. `md5` authentication is deliberately absent. No TLS, so this
  reaches a database on a trusted network or a local socket.
- `packages/websocket`: the upgrade handshake and the frame format, `ws://`
  only. The accept value is checked against RFC 6455's own example, which is
  the difference between computing something and computing the right thing.
  Masking is checked in both directions — a server that accepts an unmasked
  frame sits behind a proxy that can be poisoned — and a control frame is
  refused if it is fragmented or over 125 bytes.
- `packages/password`: PBKDF2-HMAC-SHA256, with a stored form that carries its
  own algorithm and cost, so a file written today survives both changing.
  `needs_rehash` asks the question at the one moment the plaintext is in hand.
- `packages/redis`: RESP2 and RESP3, encode and decode, and a client. Both
  versions, because a RESP3 map and a RESP2 array of pairs mean the same thing
  and a client that reads one refuses half the servers it meets. Command
  lengths are byte counts; a bulk string's terminator is checked in full,
  which is what stops a client reading one byte short and taking the next
  reply from the middle of this one.
- `packages/errors`: a failure that carries its cause, its place and its
  fields, with `one_line`, an indented `full`, and JSON written without the
  `json` package — a reporter that cannot serialise an error when the JSON
  library is what failed has a hole exactly where it is needed.
- `packages/trace`: spans and W3C `traceparent`, with the collector as an
  effect. An all-zero trace or span id is refused: a receiver that accepts one
  joins every unrelated request into a single trace.
- `packages/sanitize`: escaping named by *destination* — HTML text, an
  attribute, a script block, a URL, a shell argument, a header value, a file
  name. There is no general `escape`, because what is safe in one is not safe
  in another; `html_url` refuses `javascript:` by scheme, since no character
  escaping stops it.
- `packages/metrics`: counters, gauges, histograms and the Prometheus text
  format, with the registry as an **effect** — a library that counts something
  declares `Metric` and not `io`, and where the numbers go is the program's
  decision.
- `packages/jwt`: HS256, and the algorithm is an argument to `verify` rather
  than something read from the token — so `alg: none` is refused because it
  disagrees with what the caller required, not by a special case. `exp`,
  `nbf`, `iat`, `iss` and `aud` are checked against a clock the caller passes.
- `packages/cors`: origin matching, preflight, credentials, exposed headers
  and max-age, as a function from a request to the headers a response needs.
- `packages/dotenv`: `.env` files, answering a map and never touching the
  process environment — which is global, and which a library has no business
  writing to.
- `packages/regex`: a Thompson machine — the pattern becomes an instruction
  list and matching runs every live thread in lockstep, so it is linear in the
  input for every pattern. `(a+)+b` against thirty `a`s, which takes a
  backtracking engine longer than the universe has lasted, returns at once.
  Backreferences and lookaround are refused by name: both need the machine to
  remember where it has been, which is the thing that makes the other engine
  exponential.
- `packages/fs`: walking, globbing, copying, temporary paths — the half of the
  filesystem that reaches the disk, declaring `io`. The other half is `path`,
  which declares nothing, so a program that only manipulates paths depends on
  that instead and the compiler holds it to the difference.
- `packages/crypto_hash`: `ProjectGold/lib-sha256` moved here and given the
  two things everything else wants — HMAC-SHA-256 and PBKDF2. Every digest is
  checked against a published vector (FIPS 180-4, RFC 4231, RFC 6070), because
  a hash tested only against itself agrees with nothing. `ProjectGold/37`
  points here, so there is one copy. **Not AES or RSA**: a cipher written here
  would have no constant-time guarantee from the compiler, and a block cipher
  whose timing depends on its key is a key that leaks.
- `packages/json`: `ProjectGold/lib-json` moved here, renamed (`parse`,
  `render`, `escape`) and given what a library needs that a program does not —
  `get`, `at`, `path`, `as_str`, `as_int`, `as_num`, `as_bool`, `is_null`,
  `kind`, `count`, `keys_of`, `items_of` to reach into a document, and
  `object`, `list`, `text`, `number`, `boolean`, `null`, `with_key`,
  `with_item` to build one. Declares no capability. The six ProjectGold
  programs that used it point here, so there is one copy rather than two.
- `packages/http_client`: dials, sends what `http` composed, and reads until
  the declared frame has arrived. Declares `net` and nothing else, so a
  program that only builds requests never acquires the ability to send them.
  Its demo talks to `http_server` over a real socket — a Grasm client and a
  Grasm server, both halves on one thread.
- `scripts/fuzz_modules.py`: the first generator that builds a program of more
  than one file. Every position a name from another module can stand in —
  twenty of them — crossed with how far away the declaring module is, each a
  whole package tree built and run three ways against an exact answer, plus a
  round that checks the capability ceiling in both directions. It found F71 on
  its first complete run.
- `scripts/fuzz_exits.py` grew a sixth way out: `try`. It is the one early exit
  the reader does not see — the branch that leaves is written nowhere — and a
  block that owns cleanup has to release on a path no line names. 71 programs
  to 85.
- `scripts/fuzz_modules.py` also covers a generic function called across a
  module boundary, an effect performed in one package and handled in another,
  and the capability ceiling for a user-declared effect — [T-CAPABILITY]
  charges a package for what it leaves in a `pub` row for its consumer to
  handle, not only for what the runtime discharges. 58 programs to 69, two
  ceiling cases to four.
- `scripts/lib/corpus.sh`: one definition of what the corpus is. Five gates
  were each carrying their own copy of the same four directory names.
  `scripts/gatecheck.sh` now fails any gate that writes the list itself — a
  rule that found a fifth copy in `northstar.sh` the first time it ran.

### Fixed
- A boxed place assigned to itself is freed. `h.a = h.a` on a list field and
  `xs[0] = xs[0]` on a list element each leaked one allocation: the store saw
  the value was already there and dropped neither the slot's reference nor the
  caller's, and the caller's was the surplus one (F79).
- A type name declared in two packages is refused with both modules named and
  a help that says what to do. It said "duplicate type name `Bad`" and pointed
  at one line in a dependency, with nothing to say there was another (F78).
- A generic container may be built empty. `let a: Box[str] = empty_box()` was
  refused for `V` "not determined by the arguments" — the binding determines
  it, the literal inside determines it, and an enclosing instantiation
  determines it, and none of the three was consulted (F77).
- `scripts/difftest.sh` and `scripts/leakcheck.sh` fail when the native
  backend declines a program, and say which. Both counted the skips and
  passed — one printed them after the summary that `allgates.sh` reads, the
  other not at all — so a program that stopped compiling stayed green (F76).
- A call into another module can be typed where the type has to be worked out
  — as a list element, say. The lowering resolved `utils.helper(x)`; the probe
  did not, and refused it naming a *module* as a receiver (F75).
- A handler a call answers may be passed as an argument.
  `with Cfg handled_by make()` compiled and `install(make())` did not, because
  the argument position accepted only a literal or a name (F73).
- A `match` whose live arms all yield nothing is typed as `()` rather than
  refused. The probe skipped unit arms looking for one that said more — right
  for a mixed match — and then refused when every arm was unit (F74).
- Hex and binary literals name a **bit pattern**, so all 64 bits are writable
  and `0xffffffffffffffff` is -1. They went through `i64::from_str_radix`, so
  the whole top half of the range was unwritable — which is where every
  published hash constant lives. Decimal still names a magnitude and is still
  range-checked. The diagnostic now says which fault: no digits, a digit not
  in the base, or more than 64 bits (F72).
- A type alias may name a type from another module, and a type an `effect`
  declares. `type Cb = fn(Thing) -> i64` was "unknown type `Thing`" while
  `fn f(t: Thing)` on the next line resolved, because aliases were resolved in
  the pass that collected their own module. Alias resolution is now its own
  pass over the whole program (F68).
- A generic type declared in one module may be compiled in another. It was
  registered under a module-qualified key, which is what a *function* gets;
  types share one namespace across the program, and an ordinary struct two
  lines away was already keyed by its bare name (F71).
- `ProjectGold/21-http-server` decoded percent escapes one byte at a time, so
  `caf%C3%A9` came out as `cafÃ©` — and `expected.txt` had recorded that as
  the right answer since the program was written (F69).
- The same program declared Content-Length in characters rather than bytes,
  and its own framing check measured the body the same wrong way, so it agreed
  with the bug it exists to catch (F70).

- `scripts/fuzz_laws.py` checks ninety-five laws against arithmetic rather
  than against a second engine — the first gate that can see a wrong answer
  the interpreter and a bundle share. It covers every method
  `spec/library.md` names — failing by name when one has no law — and the
  language's own semantics — one law for every behavioural clause the
  specification states, with both coverage checks failing by name when a
  clause or a method has none (F66).
- A closure may read `.value` through a `ref` it captured. The probe knew
  the struct case and not this one, so the same read outside a closure
  compiled and inside it did not (F67).
- A list, map, tuple or struct literal is released when an element or
  field leaves the function: `[1, if c { return 1 } else { 2 }]` kept the
  partly built value (F65).
- A `parallel` block's task list is released when a `return` or a `fail`
  leaves it, and `parallel { return … }` compiles — the statement never
  said its body had left (F64).
- `break` out of a `region`, `return` out of a plain block, `fail` out of
  an `unsafe` block: each left the following statement emitted after the
  terminator, which Cranelift refused (F63).
- A handler's captures are released when a `fail`, `return`, `break` or
  `continue` leaves its `with` block. Each kept one allocation per boxed
  capture (F62).
- `break` and `continue` pop the handlers of the `with` blocks they leave.
  The third exit from a block, and the same fault as F59 (F61).
- A handler is popped when a `fail` or `return` leaves its `with` block.
  It stayed installed, so the next operation found the wrong one — and
  after a few rounds, a stack slot in a frame that had gone (F59).
- `return` out of a `with` block compiles. The statement after it was
  emitted after the return, which Cranelift refused (F60).
- `GRASM_LEAK_CHECK` counts the NUL-terminated copies handed to C. They
  are `CString` allocations rather than the runtime's, so one leaked was
  invisible to every gate (F57).
- A `with` block's discarded value is released. Every `with` whose body
  ended in a boxed value kept one allocation for the life of the process;
  the output was right either way (F57).
- A write *inside* a referent compiles: `r.value[0] = v`, and the same
  through a list or a struct field. Reading it always worked, and so did
  replacing the whole referent (F56).
- [T-COMPARE] states which types compare. `==` and `!=` on any two values
  of one type; ordering on `i64`, `f64`, `str` and tuples of ordered
  components. It was true before and written down nowhere (F55).
- `fold`, `unwrap_or`, `expect` and `parse_int_base` compile where the
  backend has to name a call's result type — a list literal's element.
  Each worked in every other position (F54).
- A range's type is written `range`, so one can be a parameter, a result
  or a field; and a range reaches its methods from any shape that produces
  one, not only from a name (F53).
- An empty `map()` may be an element of a list literal. Every other
  position accepted one; only that one asked the probe, which had no
  answer for `map` (F52).
- A closure may be declared inside another closure. Every nesting was
  refused natively — with a capture and without, annotated and not (F51).
- A handler operation may capture a unit. It crashed the compiler — the
  two halves that pack a capture into an environment listed every scalar
  but that one (F50).
- `r.value` reads and writes a reference to a sum, `Option` included.
  It was refused because a sum is a named type just as a struct is, which
  left a `ref` to a sum readable through `match` and never writable (F48).
- `return` of an `if` whose branches all fail compiles. It was rejected
  by Cranelift's verifier; the same body without the `return` always
  worked (F46).
- Interpolating a unit compiles natively. It worked under a type
  annotation and was refused without one; both spellings now render `()`
  (F45).
- **`--native` compiles a generic struct declaration.**
  `type Pair[A, B] = { fst: A, snd: B }`, nested, in lists, through generic
  functions, compared, mutated and printed. A generic type is kept whole until a
  use site fixes its parameters — the same treatment a generic function gets —
  and each member is registered under a name built from its arguments. A literal
  reads those arguments off the fields it gives, the same unification a generic
  call does on its arguments.

  The mangled name is how two members are told apart and is **not** what the
  type is called: it stops at the value's edge, so `print` shows `Pair{..}`
  rather than `Pair[i64,str]{..}`.

- **`--native` compiles a generic sum type.** `type Opt[T] = | Has(v: T) |
  Nothing`, including two instantiations in one program. A constructor fixes the
  sum's parameters from its arguments, the way a struct literal fixes a
  struct's from its fields.

  A type parameter no argument mentions still needs an annotation: `Good(1)` for
  `Res[T, E]` says what `T` is and nothing about `E`, so one compiled copy
  cannot be chosen. The refusal names the parameter.
- **`--native` compiles a UFCS call of a generic free function.**
  `[1, 2].describe()` for `fn describe[T](xs: [T])`. A generic function has no
  symbol until a call site fixes its type parameters, and the lookup this path
  used does not carry generics — so the call was refused while
  `describe([1, 2])` compiled. The receiver is the first parameter ([L-UFCS]),
  which is exactly where the type parameters are read from.

  This also removes a refusal that had been *correct*: a generic free function
  with the same name as a function-typed field. The checker resolves it to the
  function; the backend could not see it, and calling the field printed a heap
  address and multiplied it by two. It resolves the same way as the checker now,
  and both directions of that crossing are gated.

  Three refusals remain in §11, down from seventeen.
- **`--native` compiles a handler that outlives the expression that wrote it.**
  Returned from a function, stored in a struct field, held in a list, walked by
  a `for`, printed, instantiated generically, installed inside `parallel` — six
  shapes, one change. A handler value is reference-counted and its operations'
  captured environments are on the heap, so the question *is this environment
  still alive?* has the same answer as for every other value. A handler written
  directly at a `with` never builds one: its operations are lifted at compile
  time and its captures live in the frame that ran the `with`, and that path is
  untouched.

  Four refusals remain in §11, down from seventeen this morning.
- **`--native` compiles an effect handler passed as a parameter.**
  `fn run(h: LogHandler) { with Log handled_by h { … } }` — the shape
  [E-HANDLER-OWN-ROW] documents. Smaller than it looked: effect *operation*
  calls were already fully dynamic, a lookup by effect and operation name
  followed by an indirect call, so nothing about dispatch changed. What was
  missing was a way to *carry* a handler, because operations are lifted from a
  literal at compile time and a `with` on a parameter has no literal to lift. A
  handler value is now a block of `(code, env)` pairs built in the frame that
  wrote the literal — which is exactly why one may be passed down, and still may
  not be returned or stored in a struct: those outlive the frame, and stay
  refused by name.
- **`--native` compiles a type parameter that appears only in a function-typed
  parameter's result.** `fn key_by[T, K](xs: [T], f: fn(T) -> K) -> [K]`.
  Monomorphization binds a type parameter by matching each declared parameter
  against the argument's actual type, and that matcher had no case for a
  *function* type — so `T` was bound from `xs` and `K` was determined by
  nothing, though the closure passed for `f` had always known its own type.
  `ref T` and `T ! E` were missing for the same reason and are handled now too.
- **`--native` compiles a closure whose parameter types nothing local fixes.**
  `let f = |p| p.0 + p.1`, called as `f((i, v))` in a later statement. Such a
  closure learns its parameters from its call site and inference reaches both;
  the backend was reconstructing that from the shapes visible *at the closure*,
  which cannot reach a call site in another statement. The checker now exports
  what it settled (`closure_param_types`), and the backend asks before
  reconstructing. The reconstruction stays as the fallback, for closures
  inference genuinely leaves unresolved — and those are refused by the checker
  itself, so every engine refuses them with one message.
- **`--native` compiles a `fold` seeded with an unannotated `map()`.** The
  cause was asymmetry rather than difficulty: an empty *list* asked the checker
  what it had resolved the literal to and an empty *map* did not, though the
  checker records both ([T-EMPTY-LIT]). So the seed arrived as a map with
  unknown key and value, and the refusal said the seed and the function differed
  when they were written identically.
- **`--native` compiles a call through a callee that is not a name.**
  `TABLE[0](21)`, `fs[0](3)`, `b.f(6)` where `f` is a struct field of function
  type. The callee is evaluated **once**, bound to a name the source cannot
  spell, and called by the path a named function value already used — bound
  rather than called in place because that path reads the value twice, once for
  the code pointer and once for the environment, and evaluating the callee twice
  would run its side effects twice.
- **`--native` compiles `==` on two bare `ref`s.** A `ref` is a slot and a
  generation packed into one word, and two are equal when they name the same
  slot at the same generation — identity, which is what the interpreter answers
  and the only thing a reference can usefully be asked. So the comparison is the
  word. It compiled for a *list* of refs already, because the runtime's deep
  equality reaches the same answer element by element; only two bare ones had
  nowhere to go. Slot reuse after `release` agrees too, which is what the
  generation is for.
- **`--native` compiles `map` with a function that returns nothing.** The
  refusal was stale in one half and advice in the other. `RtPayload::Unit`
  exists precisely so a list of nothings prints as `[(), ()]` rather than
  `[0, 0]`, so there was a representation; the rest of the message — *write a
  `for` loop, which is what a list of nothings was standing in for* — is good
  advice, and advice that makes two engines disagree about which programs exist
  is worse than no advice. Deleting the refusal was the whole fix; three
  engines agree, including on printing the list.
- **`--native` compiles a range held as a value.** `let r = 0..n`, passed,
  printed, compared, walked. `for i in 0..n` written literally is compiled into
  a counted loop and never builds a range at all — which is why it costs
  nothing, and it is unchanged — so there had been no range value for a binding
  to hold. One exists now: three scalars, so `0..2_000_000` costs what `0..2`
  does. It prints as its bounds rather than its elements, and two compare equal
  when bounds and inclusiveness match, so `0..0` is not equal to `5..5` though
  both are empty. `len` is answered from the bounds without building anything.
- **`--native` compiles a match on `IoError`'s variants** (F38). `IoError` is in
  the prelude — nobody declares it in source — and the backend built its type
  table by walking each module's declarations, so there was never anything to
  find. Telling a missing file from a broken one was a build-time refusal, in a
  language where every `io` call hands one of these back. The variant list is
  now read from the checker's own table rather than copied, so a third variant
  cannot make the two disagree again. Two gaps for one fix: `let r: str !
  IoError = read_file(p)` compiles too.
- **A recorded `()` came back as `0` on another engine** (F37). The compiled
  runtime answered `write_file`, `write_bytes`, `make_dir`, `remove_file` and
  both socket writes with `Ok(0)` where the interpreter answers `Ok(())`. No
  direct run could tell them apart — the static type is `()`, and a compiled
  build prints unit from the type rather than from the value — but a journal is
  exactly a value leaving the engine that made it, and a cross-engine replay
  printed `0` and `[0, 0]`. `RtPayload::Unit` already existed for this; six call
  sites had not been converted.
- **Every gate now builds what it tests** (F36). `scripts/wasmtest.sh` read a
  prebuilt wasm module it never built, so when the wasm target stopped
  compiling it went on reporting `identical: 182` against a module from the
  previous week — for two full runs. The audit that followed found the same
  shape in all nine gates: each opened `./target/release/grasm` without
  building it. A gate reporting a number is making a claim about the code as it
  stands, and reading an artefact it did not build is the one way to make that
  claim without checking it.

- **`grasm check` no longer takes exponential time on a chain of method calls**
  either. The same defect as the field chain, one path over: a method call
  infers its receiver to resolve the method, and `check_fn_call` then checks
  that same receiver against the parameter it fills. Twenty `.bump(1)`s took
  0.7 seconds and forty never finished. Inference is now memoized for the
  shapes that cannot hold a closure — narrow deliberately, since a closure's
  type depends on the position it fills and its body is checked against the
  enclosing function's error type, so for those a second visit is not a repeat.
  Found by auditing for siblings of the field-chain defect rather than by an
  evaluator.
- **`grasm check` no longer takes exponential time on a chain of field reads.**
  `infer_field` inferred its receiver twice — once for the handler-operation
  check, once for the read — so cost doubled per link: twenty-two `.next`s took
  1.3 seconds, twenty-six took twenty-one, and forty never finished, at one
  core and 13 MB. Not a stack overflow and not the nesting cap, which
  [G-NEST-LIMIT] says must *report* rather than hang. A thousand links now
  check instantly.
- **A `par_map` inside a closure emits its worker.** The worklists are drained
  to a fixpoint because compiling one body discovers another; the parallel
  workers were drained once, before that loop, so a `par_map` written inside a
  closure or a handler operation had its lifted worker declared and never
  defined — and the *linker* reported it as a missing C function `gp_main_1`,
  for a program containing no `extern fn`. The identical defect the loop
  already existed to prevent for closures.
- **A struct field of function type is reachable again.** [L-UFCS] takes a free
  function in method position only when "its first parameter accepts the
  receiver", and only the name was compared: declaring `fn len(xs: [i64])`
  anywhere in the module made every `n.len()` on a struct with a `len` field a
  type error naming `[i64]`. Worse, the engines resolve by name and had no way
  to know better, so once the checker was fixed they still called the free
  function: the checker now records which calls it resolved to a field, and
  both engines read that.
- **`--native` compiles two more shapes**, and §11 loses two rows: a parallel
  operation given a function *value* (a `fn`-typed parameter, or `let f = sq`),
  which refused with a message about a closure in programs containing none; and
  a closure literal in a `match` or `if` arm whose binding is annotated, which
  refused with "no type says what its parameters are" about a binding that says
  exactly that. The annotation now reaches the arms.
- **A parallel operation may no longer reach a `ref` from outside** — the race
  the previous entry created. [T-PAR-MAP-PURE] had named the shape and said it
  was "not a race today: the native backend refuses a write through a `ref`
  outright". It stopped refusing, and a program `check` accepted then died with
  SIGTRAP, or panicked inside the runtime with `field access on non-struct`, or
  printed a different wrong answer on each run at exit 0 — several workers
  reaching one slot touch a reference count that is not atomic. Reading was as
  unsafe as writing, because a read takes a count on what it finds. Now refused
  three ways: an element type that reaches a reference, any mention of an
  outside reference inside the function, and a generic carrying one in
  (recorded on the generic's parameter and settled at its call sites, the way
  [T-MAP-KEY-GENERIC] settles map keys). Found independently by both evaluators
  of round 42.
- **`--native` compiles writes through a `ref`.** The backend refused every one
  of them, so §11 listed the shape and two conformance programs ran under the
  interpreter alone. The write now lands in the slab rather than rebuilding the
  referent and storing it back — which a cycle proves is not the same thing:
  `a.out[0].out[0].name` arrives back at `a`, and the outer copy, stored
  afterwards, erased the inner write. `grasm_ref_make_unique` gives the slab
  sole ownership so the existing mutators write in place, and the walk
  short-circuits above the reference, since a chain of no-op write-backs leaked
  one reference per level (the setters skip their release when handed back the
  pointer they already hold). 203 programs identical across all three engines,
  203 leak-free.
- **`--native` compiles returning a closure.** The refusal named the return,
  while what was actually missing was the closure's *parameter* types — which
  the declared return type had already written down. Taking them from there
  compiles the shape, capturing values of any type and capturing a function
  value to call inside. With this and the `ref` writes, **every program in the
  repository compiles natively: 204 identical across all three engines, 0
  unsupported, 0 leaking.**
- **The UFCS help no longer promises a call the compiler will not make.**
  `"hi".print()` was refused with "a free function `fn print(str, ...)` would
  also work here (UFCS)" — exactly the call that had just been refused.
  [L-UFCS] now says the language's own free functions are not methods of any
  type, and the help names the spelling that works: `"hi" |> print`.

### Fixed — verification of the day's changes

- **The backend resolved a method call differently from the checker, and
  printed a heap address.** The checker records which method calls it resolved
  to a struct field; the backend read that table only to *suppress* its
  field-call path, which is half a rule. It resolves a free function with a
  lookup that does not carry generics, so a *generic* free function sharing a
  name with a function-typed field left the lookup empty and the call fell
  through to the field — while the checker had resolved it to the function.
  `grasm run` printed `77`; the compiled binary printed a string and then
  multiplied its heap address by two. Exit 0, nothing on stderr, a different
  number every run. The table is authoritative in both directions now: it
  suppresses and it permits, and a call the backend cannot resolve the checker's
  way is refused by name, as §11 promises.
- **A field reached through a `ref` was refused** when a same-named free
  function could not accept the receiver. Reading through a reference is
  [T-REF-READ]; being *passed* as one is not, and `fn step(b: Box, …)` cannot
  take a `ref Box`. Treating them as interchangeable made that function a UFCS
  candidate which then failed its own argument check, so the call reported
  "expected `Box`, found `ref Box`" instead of falling back to the field.

### Fixed — the round-44 list

- **An incremental `--native` rebuild shipped a stale imported constant.** A
  module's cached object was keyed on its own source and on the program's
  *signature* surface — and a signature omits a constant's value, correctly, since
  a constant changing value is not an API break. A cache key is wrong to omit it:
  [E-CONST] makes a module-level `let` one value for the whole program, the
  importer's object materialises it, and changing `pub let K = 10` to `999` left
  the importer's entry valid. Bump a dependency, rebuild, ship the old value —
  across a package boundary too. Now keyed on a fingerprint of everything the
  object read, which is the rule rustc's incremental engine uses.
- **An effect operation's result was not row-checked.** `check_expr` returned
  early for a closure once its *own* row was checked, so rows nested in its
  result type never were — every other expression got that check one line
  further down. `MkHandler{ make: || shout }` for `fn make() -> fn(i64) -> i64`
  handed a printing function through an empty-row result, so a function
  declaring `/ {Mk}` printed and a `capabilities = []` package reached `io`,
  while the same signature written as an ordinary `fn` was refused.
- **The registry was found only from one directory.** [T-MODULE-DEP] says "the
  nearest enclosing `.grasm/registry`" and the walk was written to do that — but
  it walked by `parent()` from a relative path, which has no parents. The same
  package built or did not build depending on where the shell was, and the error
  told the reader to put the registry beside the package, where it already was.
- **A deeply nested tuple literal cost O(n³) to check** — 1000 levels took 7.8
  seconds, now 31 ms. `record_value_row` runs on every expression and copied the
  whole type to look at its head.
- **Two specification statements were false.** [L-LIB-SORT-BY] said a sort key
  "must be `i64`, `f64` or `str`" while tuple keys worked in all three engines
  and [L-LIB-TUPLE] said so; [T-REF-WRITE] said the compiled backend refuses
  writes through a reference, one day after it stopped.

- **A compiled binary is 25% smaller** — 437 KB to 328 KB, against [G5]'s 300 KB
  budget. The symbol table is a quarter of a binary and nothing reads it at run
  time. Two other levers were tried and reverted with their numbers recorded in
  `Cargo.toml`, so the next person does not spend the afternoon rediscovering
  them: `panic = "abort"` saves 1 KB (the unwinding tables come from
  precompiled `std`), and `opt-level = "z"` on the runtime makes the binary
  *bigger* by blocking the inlining link-time optimisation needs.

### Added

- **Record a run, and replay it.** `GRASM_RECORD=j ./prog` writes a journal of
  everything the program read from outside itself; `GRASM_REPLAY=j` makes a
  later run take its answers from that journal and reach outside itself for
  **nothing** — not the reads and not the writes. Record a program that writes
  a file, delete the file, replay: identical output, and the file stays
  deleted. `print` and `eprint` are the deliberate exception, because a replay
  whose output you cannot see is not worth running.

  All **28** journaled builtins on **all four engines** — the whole `io`, `net`
  and `proc` surface. A recording made by the native build replays
  byte-identically under `grasm run` *and inside a wasm module that has no
  sockets, no processes and no filesystem*, TCP session and child process
  included. That is the case that matters: the failure happens in the fast
  engine and the debugger is in the other one.

  The effect system is what makes it cheap. Knowing which calls are
  non-deterministic is normally the hard part of building such a tool; here it
  was already written down, and `crates/grasm_sema/src/builtins.rs` says for
  each builtin what a replay owes it. A builtin with an effect row that says
  nothing about replay fails `cargo test`.

  Divergence is refused rather than guessed: a run that takes a different path
  from the recording stops with exit 7 and names the call that disagreed.

- **`grasm journal <file>`** prints a recording back out — every call in order,
  what it answered, and a tally of which builtins were reached. A journal is a
  file of framed bytes, and evidence nobody can examine is not evidence.
  `--full` stops truncating long payloads.

- **A range answers the list combinators** — `to_list`, `map`, `filter`, `sum`,
  `len` ([L-LIB-RANGE-OPS]). Building a list from a count needed
  `var xs: [i64] = []`, a `for`, a `push` and two closing braces; `(0..n).map(f)`
  says the same thing. It costs no syntactic form — a call is a call — so the
  kernel count in `spec/core.md` does not move. Most of the reason [G11] went
  from 1.41× Python to 1.22×, and 0.74× Go to 0.65×.

- **`spec/core.md` — the Grasm-Core / Grasm-Full split**, the commitment
  MASTERPLAN §19.2 makes binding and that four places in the repository asserted
  while none was true. One rule (a form is Full if and only if a
  meaning-preserving rewrite into other forms is written down), applied: 37 Core,
  18 Full, a rewrite beside every Full form. Thirty-seven is not thirty, and the
  document says so and names the seven forms that would close the gap.
  `cargo test -p grasm_spec --test core` reads the AST rather than a list, so a
  new construct that is neither kernel nor sugar fails the build; it also prints
  all three §19.2 budgets on every run.

## 0.9.0 — 2026-08-16

The first release with a scope. Everything below `1.0` is still pre-1.0 by the
rules in `docs/stability.md`; what changes here is that a version now has a
defined surface and a defined bar, written down in `docs/release-scope.md`.

### The 1.0 surface

**In:** types and inference, functions, pattern matching, collections and the
standard library, modules, fallible values `T ! E`, ownership and `inout`, the
interpreter, the bundle format and the native backend.

**Out, and documented as out:** effects and their rows, the capability ceiling,
parallel purity, regions, Tier-2 `ref`, and FFI. Those clauses are
`experimental` — usable, specified, tested, and not covered by the
compatibility promise.

### What blocks a release

S1 (a crash, a wrong answer, a disagreement between the three engines that
[E-PANIC-TRACE] does not license, or a build that leaks state) and S2 (a
`stable` clause proved unsound) block. S3 and S4 — unsoundness in surface the
specification already labels experimental, over-strictness anywhere, and
diagnostics — are changelog content, and every open one is listed with a
reproducer in `docs/known-issues.md`.

At this release: **no S1, no S2 and no S3 are open.** One S4 (the UFCS help text
promises a call the compiler will not make).

### Effect rows come from the type, not from a guess

The effect pass used to reconstruct, syntactically, a fact the type checker
already had: which function value a name holds, and therefore what calling it
performs. It did that with a name-to-sources map, a pool of every function
value a body mentions, and a special case per binder — `let`, `for`, a `match`
payload, a tuple destructuring, an index, a field, `??`, a block, a closure
parameter. Every missing cell of that grid was a defect, and ten rounds of
cold-model evaluation spent most of their findings there.

A function's row is part of its type and travels through every carrier by
unification, so the checker now publishes the row of each function-valued
expression and of each call whose callee is not an expression of its own, and
the effect pass reads it. **511 lines of guessing deleted**, and the class of
defect they produced no longer has a mechanism.

The deletion was made on evidence: the whole gate set was run first with the
syntactic path switched off, and only what it caught was removed.

### Gates

201 conformance and example programs identical across `grasm run`, the bundle
and the native binary; 16 three-engine agreement programs; 201 leak-free
builds; the §11 gap list proved to match the compiler in both directions; and
five generated-program gates — effect rows (204 programs, both directions,
including across a package boundary), FFI spellings (36), effect handlers,
differential, fallible values and generic instantiation. All of it now runs in
CI rather than by hand.

### Also in this release

- **`scripts/fuzz_extern.py`** — every spelling by which a C function can be
  named or called, each checked against a row missing `io` (must fail) and
  against the complete row (must compile and run).
- **[T-EFFECT-OP-RESULT]** — an effect operation's declared result carries its
  row. An operation answering `-> fn(i64) -> i64 / {io}` handed out a printing
  function that nothing charged.
- Scope decides for a **module alias** and an **effect name**, as it already
  did for a function name.
- Five clauses demoted from `stable` to `experimental`
  (`T-FN-TYPE-ROW`, `T-FN-TYPE-ROW-PARAM`, `T-FN-TYPE-ROW-CARRIED`,
  `T-FN-VALUE-ROW`, `T-UNSAFE-UFCS`): their implementation changed in nearly
  every evaluation round, which is what the promotion criteria forbid.

## Unreleased

### Added

- **Property tests and benchmarks.** `test "name" (xs: [i64]) { ... }` generates
  its inputs; parameters are the only difference from a unit test, so fuzzing is
  the same machinery pointed at `str`. Failures report a shrunk counterexample
  and the seed that found it. `bench "name" { ... }` reports ns/op via
  `grasm bench`. `grasm test --coverage` reports statement-line coverage.
- **Documentation.** `///` comments document the declaration that follows;
  `grasm doc` renders Markdown with signatures taken from the AST. Fenced blocks
  in doc comments are executed by `grasm test`. `docs/tutorial.md` is a guided
  tour whose code the test suite compiles and runs.
- **Debugging.** Panics print a stack trace. `grasm dap` is a Debug Adapter
  Protocol server: breakpoints, stepping, frames, locals, variable lookup.
- **Standard library.** `any` / `all` / `find` / `min` / `max` / `is_empty` on
  lists, `lines` / `pad_start` / `pad_end` / `is_empty` on strings, `is_empty`
  on maps, and `now_millis` / `env` / `exit`.
- **Benchmarks.** Five programs in Grasm, C, Rust, Go, and Python, with a
  harness that verifies answers before reporting timings.
- **Project documents.** LICENSE (Apache-2.0), NOTICE, CONTRIBUTING,
  GOVERNANCE, SECURITY, CODE_OF_CONDUCT, and this file.
- **`grasm deps --locked`** fails when anything differs from `grasm.lock`,
  including a widened capability ceiling, which is reported separately from a
  content change.

- **The native backend compiles structured concurrency and generic functions.**
  `parallel`/`spawn` lower to a recorded list of spawn-site indices dispatched
  after the block, so ordering and joining match the interpreter without
  closures or environment capture. Generic functions are monomorphized per
  instantiation, including across module boundaries.
- **The native backend compiles function values.** A named function used as
  data, a closure bound to a name, closures capturing their environment, and
  lists of either — all dispatched through an indirect call. Native coverage
  goes from 103 programs to **all of them: nothing in the repository is left
  to the interpreter.**

- **Unboxed scalar collections.** `[i64]`, `[f64]`, and `[bool]` store
  elements inline — one word each, no per-element heap cell, no refcount
  traffic. sieve 89→58ms, matmul 187→92ms, sort 97→49ms (now faster than C
  and Go). Representation only; `[E-COW]` says it is never observable, and
  difftest holds every program byte-identical across both engines.

- **Native binaries dead-strip the runtime.** `-Wl,-dead_strip` (macOS) /
  `--gc-sections` (Linux) at link time: 1,503 KB → ~442 KB mean, matching
  Rust. The rest is `std` machinery; going lower needs `no_std` or
  `build-std`.

- **`par_filter` — the other half of effect-proven parallelism.** The predicate
  runs across cores into a mask; compaction then walks the mask in order, so
  the output is the same whatever the core count is ([E-PAR-FILTER-ORDER]).

- **Version requirements on dependencies.** `version = "^0.3.1"` accepts that
  version or any later one that does not change the leading non-zero number;
  `=0.3.1` accepts exactly it; bare `0.3.1` means `^0.3.1`. Before 1.0 the
  minor number carries the weight of a major, the same rule the stability
  policy states for the language.

- **`fold`, `entries`, `expect`.** The three gaps cold-model runs kept hitting.
  `xs.fold(init, f)` is the one combinator whose result is not a function of
  the element type — `[i64].fold("", ..)` is a `str`. `m.entries()` returns
  `[(K, V)]` in key order, so walking a map no longer means iterating `keys()`
  and looking each one back up. `o.expect(msg)` is the escape hatch for
  absence being a bug rather than a case; the message is required, because a
  panic nobody can read is not an improvement on the `??` it replaces.
- **`panic` accepts a computed message.** Natively it took a literal only, so
  `panic("value {n} is out of range")` did not compile.
- **Function types.** `fn(A, B) -> R` may be written wherever a type may be,
  so a program can declare its own higher-order function — `fn apply(f: fn(i64)
  -> i64, x: i64)` — instead of being limited to the built-in combinators. A
  closure passed to such a parameter takes its parameter types from it. The
  type carries an effect row and **no row means the empty row**, so
  `fn(i64) -> i64` accepts only functions that perform nothing and an effectful
  one is rejected where it is passed. That check is what stops a function value
  from being a way to carry an effect past a declared row.
- **`grasm publish` and `grasm add`.** `publish` copies a package into a
  registry after checking it against its own ceiling, and **refuses to
  overwrite a version that already exists** — a published version is
  immutable, which is what makes the lockfile's checksum mean something.
  `add` appends a dependency to `grasm.toml` without reformatting the file.
- **[L-DISPLAY] and [L-UFCS].** How every type renders, because a program's
  output is what its correctness is judged on; and that a free function whose
  first parameter accepts the receiver may be called as `x.f(y)`.
- **A registry, and minimal version selection.** A dependency with a `version`
  and no `path` is resolved from a directory of `<name>/<version>/` packages
  (`GRASM_REGISTRY`, or the nearest `.grasm/registry`). Each package gets the
  highest floor any requirement stated, resolved to the lowest version present
  at or above it, then checked against every requirement. No search and no
  backtracking, so the answer does not depend on walk order and adding a
  dependency cannot silently upgrade one you already had; requirements that
  cannot all hold are an error naming each requirer. The capability ceiling
  now covers code you did not write: a registry package exceeding its declared
  effects fails every consumer's build, and contents changed under a fixed
  version number fail `grasm deps --locked`.

- **`par_map` — multi-core, deterministic.** `xs.par_map(f)` spreads elements
  across cores: **5.9× on 8 cores**, byte-identical output. Safety comes from
  the effect system — `f` must be effect-free and the compiler proves it
  ([T-PAR-MAP-PURE]) — and results are returned in input order regardless of
  core count ([E-PAR-MAP-ORDER]). `parallel`/`spawn` stays single-core by
  design; its tasks share scope and would race.

### Fixed

- `exit(n)` called `std::process::exit` from inside the interpreter, killing any
  embedder — the test harness died with status 3 instead of reporting a failure.
- The native map scanned its sorted entries linearly, making every map operation
  O(n) and whole programs quadratic. `wordfreq` was slower natively than in the
  interpreter (1430ms vs 460ms); binary search took it to 183ms.
- Boxing a `bool` or small `i64` allocated, so a sieve allocated once per flag
  write. Those values are now interned. `sieve`: 538ms → 84ms.
- `bench` with no name hung the parser: declaration recovery broke on the same
  token `parse_decl` had rejected. Recovery now always consumes something.
- `pad_start` / `pad_end` silently used only a multi-character fill's first
  character, and substituted a space for an empty fill.
- The lockfile reader collapsed `[[package]]` into a single table, so
  verification compared one package and ignored the rest.
- A task body could reference a binding declared inside its `parallel` block —
  a loop variable, say. The checker accepted it and the interpreter panicked at
  run time with "unknown name", because tasks run after the block's scope is
  gone. It is now a compile error ([T-TASK-CAPTURE]).

- Element access in a hot loop went through the runtime on every read and
  write. A list a loop body only ever indexes is now pinned for the loop and
  reached through its data pointer. The first round left a refcount round trip
  on each read — an increment and a matching decrement around a value the load
  never used, four indirect calls per iteration of `matmul`'s inner loop.
  `matmul` 99ms → 61ms → **30ms**, against C's 25ms.
- Maps scanned a sorted vector; they are hash tables now, and iteration sorts,
  so `[E-MAP-ORDER]` is paid once per iteration rather than on every lookup.
  A lookup also no longer copies its key onto the heap to look at it.
- `RtPayload::Variant` held its names as `String`, so every `Some(x)` — every
  map lookup builds one — allocated a private copy of the word "Some". Names
  are static data and are borrowed now.
- Scalar list iteration returned a boxed trait object, so summing a list paid
  a dynamic dispatch per element. Now 0.1ns/element.
- Two directories claiming the same package name resolved to whichever the
  walk reached first, silently, and the other dependent linked something it
  never asked for. It is an error naming both directories, both versions, and
  who required each.
- **The parallel-purity proof only checked closures written at the call site.**
  `xs.par_map(announce)` where `announce` prints compiled and ran across
  threads — including with `/ {io}` declared on it. The check walked the
  argument as an expression, and naming a value performs nothing; what counts
  is the row of the function about to run on several cores. Named functions,
  named closures, and effects reached transitively are all caught now.
- **`grasm deps` exited 0 for a package it could not analyze**, omitting it
  from the capability table and writing the lockfile. A dependency that cannot
  be checked has not passed; it is an error and no lockfile is written.
- Tuples printed as `[1, one, true]` natively and `(1, one, true)` under the
  interpreter: the runtime had no tuple, so the backend built one as a list.
  Found by writing [L-DISPLAY], which specifies what `print` produces for
  every type.
- A failed import named one of the two places it looked, and named the one it
  did not want. It lists both now.
- The native backend's static type inference — used where no annotation
  exists, most sharply for a list literal's element type — knew four builtin
  methods. Every other one failed there, so `[xs.min() ?? 0]` ran under the
  interpreter and would not compile natively while `xs.min() ?? 0` alone
  compiled fine. Found by `scripts/fuzz_differential.py`, which generates
  well-typed programs and compares both engines; the 130-program differential
  gate had missed it because none of those puts a reduction inside a list
  literal.
- `scripts/crosstest.sh` counted a link failure as "unsupported", so a runtime
  archive older than its own source read as a backend limitation and cost
  seven programs of coverage without a word. It now refuses a stale archive up
  front and names every skip with the step that gave up.

### Changed

- `scripts/difftest.sh` covers `spec/conformance/` and `benchmarks/` as well as
  `examples/` and `projects/` — 19 programs to 128. It compares stdout and exit
  codes strictly; stderr is compared with the interpreter-only panic trace block
  excluded, a gap recorded in the README rather than hidden.
