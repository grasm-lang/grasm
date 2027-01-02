# Known issues

Every defect that is known and not fixed, with its severity from
`docs/release-scope.md`, the clause it touches, and a reproducer small enough
to paste. S1 and S2 block a release; S3 and S4 do not, and this file is what
makes shipping them honest rather than quiet.

Counted two ways since S9 part three (docs/self-hosting.md §6.34, the
coordinator's decision (F1)): **the Grasm toolchain** is what a stage-2
release ships -- the stage-2 `grasm`, its `rt.o` and `grasm-link`, and the
programs they build -- and a defect that is in both commands counts here;
**the Rust command only** are the defects that reproduce with the Rust
toolchain alone, which go with the crates at part six unless their fix is
shared.

**The Grasm toolchain.** **Open S1: three, a recursion through a function in a
struct's field that ends in a crash, natively; a file's name cut at a NUL in
it; and a failed name lookup worded as `ENOENT`, not as the system describes
it.** **Open S2: none.**
Open S3: twenty-six -- in both checkers, a function that reaches a `ref` by a
longer way let through to `par_map`, where it runs in one thread, a `match` on a
constant of a type known later, a function kept outside the `with` that handles
its effect, and five right uses of a type known later refused; a value bound over by a second `let` held to the end of the
block by a native build; an actor's field not lent `inout` in its own
methods, by both checkers; a map literal's keys checked before its values, a linear value
whose name is bound again dropped without a word, and a generic function over `ref`s that
runs `par_map` accepted as a value and refused as a call, each by both checkers; a text appended to what a closure returned, and a
failing closure inside a range, each refused by both checkers; a closure let through for a
program's own function named `each`, by both checkers; a string builder left behind each time an interpolation
is left part-way, in both commands; one in `compiler/wasm32`, which no
release ships yet, run by an engine without JS promise integration, a module refusing a recursion at
2,493 to 7,486 calls, by shape, below the 10,000 [E-RECURSION-DEPTH]
guarantees; one in the Grasm playground, which no release ships yet -- with
no stack switched (an engine without JS promise integration) a recursion
refused at 334 to 1,774 calls; one in `compiler/vcode`, a frame of more
than 4,095 slots refused by the Grasm backend; a printed string of 2^31 + 1
bytes holding three times its size in the Grasm runtime; four in `grasm lsp`, `grasm dap` and the
journal -- a replay leaving records unread in silence, a breakpoint by
another path's spelling never stopping, positions as bytes, a diagnostic at
the end of the buffer dropped; a block whose value is a map literal refused
by both parsers; and four in the manifest reader (`grasm_pkg::toml`,
and the Grasm toolchain's `packages/toml` with it): a string cut at an
escaped quote, escapes not undone, a multi-line string read with its
quotes, and text after a string taken into it. Open S4: twenty-two -- `bigio`
with no run on arm64 macOS, for memory; `(b.f)(5)` calling the function `f`
where the field `b.f` may be meant, in both commands; five in
`grasm lsp` and `grasm dap` -- a panic's message not said by the adapter, a surrogate pair read as two U+FFFD, an
unparsable `Content-Length` after a good one, `terminate` not stopping the
program, registry packages not resolved by the adapter -- two in the
manifest readers, non-TOML accepted and quoted and spaced names taken
literally; a backslash at the end of a
file, a space `grasm fmt` drops before a brace, what a task runs not counted by
`grasm test --coverage`, `grasm bench`'s name column
padded by bytes, `grasm doc` and the doc-example runner taking a fence or a
hidden line behind any whitespace; six in `grasm check`'s diagnostics:
carets placed by bytes, "did you mean" in hash order, a type shown as `_`,
a contract's row breach reported twice, a ceiling refusal without its
reason, and a `match`'s names unbound after an error; and one in
`tools/pack`, the stage-2 release's archive writer, its archives a fifth
larger than `gzip -9`'s; and one in the package gates, the Rust families of
`b54diff`, `b56diff`, `b60diff` and `b61diff` asked the same seeded cases
every run. Two differences [E-RECURSION-DEPTH] allows between
the Grasm command and the Rust one (§6.23): a recursion between the Rust
interpreter's stack and 100,000 calls runs under the Grasm command, and one
inside a task past 10,999 calls is refused by it. Latent: four, both
runtimes reporting a fiber's stack that cannot be mapped as "(message needs
formatting)", which no program here could be made to reach natively; two in
`compiler/link` that no program here links: a universal dylib's
arm64e slice taken where ld takes arm64, and a weak definition from a dylib
bound to its library where ld binds it by weak lookup; and on macOS a child
some other code starts between a runtime's `pipe` and its `fcntl`
inheriting that pipe, S1 were a program to reach it.

**The Rust command only.** **Open S1: none.** **Open S2: none.** Open S3: fourteen -- a constant's function refused where it is called by the constant's name;
a method on what a later-settled `None` holds, refused natively;
a field of a constant that is a struct, refused; `+=` on a text in a struct, refused; a function named `get` or `set` refused
where it is given a text built just before;
`par_map` refused with a function read from a field or a list;
`map` and the like refused with a call that gives the function;
a generic function used at a type only inside a closure, which does not link;
four uses of a closure or a handler's name it refuses; a function named `fill` refused where it is
called as a method of a place; allocations left behind when a method's argument,
the index of a temporary, a later argument of a call into another module, or
a `fold`, `all` or `find` closure leaves the function, and a map key's builder left behind by `continue`, output right in
each; two in the Rust-built playground module, a
recursion of 174 calls trapping and an `eprint`'s text lost (it is none of the
three engines docs/release-scope.md names, and in no release archive); and a statement `if` whose branches' values differ, refused by the
Cranelift build. Open S4: two -- the Rust-built playground module reading
a line's `\r` where `grasm run` drops it, and the Rust loader reading a dependency's path a second way.
Latent: one, the Rust runtime's region sweep, which no compiled program
reaches. Excluded from an oracle, not copied: one, Ruby 2.6's `Date` giving
one day two dates in the reform's gap.

**Closed on 2027-01-02 for 1.1.2**, in packages and so with both commands, all S1
and in 1.1.0 and 1.1.1: `pycookies` wrote a line break into a header;
`pyurlparse` accepted text beside a bracketed host; `zstd`, `bzip2`, `xzfile`,
`lzmaalone`, `lz4`, `lz4frame.block_decode` and `apng` read a damaged file as a
good one; `gif` and `flacdec` stopped on one; `bzip2` lost every stream but the
first; and `xzfile` refused good files; and sixty-one more, below, which a sweep with
damaged files, the gate made of it and two readings found. Changed in the same step, no
clause being broken: `http`, `http_client` and eleven more write a line break in a
header or a command as a space. **And on 2026-12-18**, found again when this page was
read for 1.1.2: `tlsverify` accepted a certificate that nobody in its store had
signed, in 1.1.0 and 1.1.1 (below, first).

**S1 in a package: none is known to be open, and that is no proof that there is
none.** What was asked, on 2027-01-02: 603 of the 621 packages that read and can
refuse were given a small good file cut at every length, with stray bytes after it and
with its bytes changed, and 1,280 functions of 426 packages that take bytes are
asked so by a gate. That finds a program that ends, stops or takes all the memory. It
does not find a wrong answer from a good file, unless the package has a gate that
compares it with another program, and it uses one or two small files for each.
Two readings then went through what had been changed, packages for networks,
cryptography, compression, media, fonts and files, and found more in them than the
sweep had: some were faults of the mends, others as old as the package. Most of the
packages have not been read so. Open S3: readers without a limit for nesting, or slow on
it, functions that cannot refuse, ten that accept a file that is not whole, and
what the two readings left, all below.

**Closed on 2026-12-23 in the Grasm toolchain** (docs/self-hosting.md §6.42),
all S1, all `inout` arguments: one lost when a later argument leaves the
function, in its native build, `run`, bundles, `test` and playground; one
freed, or a write to it lost, when a later argument writes its variable,
natively; and the first of two inside one inner struct or element not written
back, natively. The first two were the Rust command's too, closed there
2026-12-25.

**Closed on 2026-12-23** (docs/self-hosting.md §6.38, *The fix was
incomplete*), in the Rust command's native builds, for 1.1.2, both S1 and in every published binary: a right side of `s = s + ...`
or `s += ...` left part-way keeping what came before the way out, or
releasing another holder's string; and a loop that only appends to a string
or pushes to a list losing all of it when left from a loop inside it, an
interpolation, an index or an `unsafe` block.

**Closed on 2026-12-25 for 1.1.2, in the Rust command**, all S1, each right
in the Grasm toolchain already: an `inout` argument lost when a later
argument leaves the function, natively and under `grasm run`; one freed, or a
write to it lost, when a later argument writes its variable, natively; an
`inout` place's index evaluated twice, natively; the failure of a `par_map`
or `par_filter` closure that uses `try` ending the program, natively; a NaN's
sign lost where two negated floats are multiplied, natively; and every
command aborting on a `\u{...}` escape that has no `}` and whose sixth byte
falls inside a character; and two found by the way, an index that changes the
list it indexes reading the list it left, natively, and two equal ranges held
unequal by `contains` and `assert_eq`, natively; and eight found by reading
what the native build keeps by a variable's name (below): reads and writes
outside a buffer, a freed element read, and six kinds of wrong value; and ten
found by asking of every table, there and in the checker, whether two things
can meet in it, three of them the Grasm toolchain's too; and two tasks of a
`parallel` block writing one `ref` from two threads, natively, and the wrong
one of two tasks, or of two `par_map` elements, ending the program, natively;
and a `par_map`, `par_filter` or `net_workers` whose function reaches a `ref`
from outside by a way its type does not show, on several threads, natively;
and a panic that names a part of a map's key only, natively. An S2 with them, in
both checkers: a map literal's key of a type that is no key. What an `inout` argument is when a later one writes
its variable is in the specification now ([E-INOUT-WRITEBACK]).

**Closed on 2026-12-26 for 1.1.2, in the Rust command**, found by a second
review and all in the published 1.1.0: eleven S1, below. Natively: a struct
taken over another sharing its texts and lists with it; two tasks lending one
variable `inout`; a bound kept over a variable an actor's method writes; a
recursion through a function kept in a value ending in a crash; and a struct
in a constant's list taken for one the runtime can compare. Under `grasm run`:
what an actor's method writes to an `inout` argument lost, and what a function
writes to its `inout` parameter lost where it is called as a value, now
refused by both checkers. In both: a constant read with its reader's
variables, the receiver of `x.f(a)` read before the call it is lent to and its
index run twice, and an index below zero. And in both checkers, a write that
nothing keeps accepted: a variable from outside a task lent `inout` in it, S1,
and S2 a constant changed in place, and a function or a variant lent `inout`.
And one S3, a closure in a loop or in a generic function that no native build
took.

**Closed on 2026-12-27 for 1.1.2**, in both checkers: a value used before its type
is known not checked, S1 and in every published version, and with it a failure
lost where its type is known later, S2; and in the Rust command a stack overflow
of `grasm check`, S1, in 1.1.0 too. Two more that only 1.1.2's own tree had: a
variant's name in a `match` taken for a new one, S1, natively, and a closure
checked with another's names, S2.

**Closed on 2026-12-19** (docs/self-hosting.md §6.38), in the Rust
command's native builds, for 1.1.2: an interpolation
appended onto the string one of its pieces reads -- a wrong string, or a
read of a freed box -- in every published binary, 1.0.0's macOS ones, 1.1.0
and 1.1.1; and `s = s + f(s)` appending to what `f` wrote through `inout`,
which the Grasm toolchain's native build had too (`compiler/mir`), closed
there by the same rule on 2026-12-20.

**Closed on 2026-12-03** (docs/self-hosting.md §6.35): a child killed
inside `fork`, its status -1, in both runtimes.

**Closed by S9 part three** (2026-12-01): the `^` chain aborting `grasm
check`, and with it the stage-2 `lint` and `build --native` failing on it;
the `IoFailed` wording; every read and write of 2 GiB or more on macOS, in
both runtimes, of which `front tir`'s 4 GB was one; and the refusals under
load, investigated since 2026-10-26, closed as not the toolchain's.

**A capability the stage-2 command does not have: one, objects for targets
other than the four release triples (CI's `cross-emit` writes riscv64 and
s390x Linux objects with the Rust command), lost at the cutover unless it is
ported -- the owner's to decide.**

**A task cannot use a socket opened outside it -- *closed 2026-12-26 for
1.1.2, was S1, `grasm run` of the Rust command*.** Each `go` task's
interpreter had a socket table of its own, empty at first:

```
fn main() / {io, net, async} {
    let b = tcp_listen(0) ?? -1
    concurrent {
        go {
            print((net_port(b) ?? -1) > 0)
        }
    }
}
```

printed `false`, and a `tcp_write` there was `IoFailed(socket 0 is not open)`;
a native build prints `true` and writes. A socket the task opened itself had
the number of one of `main`'s, and was closed with the task: sent back on a
channel, its handle named `main`'s other socket. The one table goes from
interpreter to interpreter at every switch now, as the `ref`s' does.

**`grasm test --coverage` does not count what a task runs -- *open, S4, both
commands*.** Lines that run only inside a `go` task, in the task or in a
function it calls, are listed as uncovered.

## Found on 2027-01-02 by comparing the packages with later releases of what they follow

**The TLS client accepted a forged certificate for any host -- *closed 2026-12-18
for 1.1.2, was S1, both commands*.** In 1.1.0 and 1.1.1; 1.0.0 has neither the
client nor what checks a chain. `tlsverify.verify` put the server's certificates together with
`certchain.build_path`, by the name of each issuer, and asked for the dates, the
host and the server's own signature, and never whether an issuer had signed a
certificate. `tlsclient.connect` calls it, and `https_client` and `http2client`
connect with that. On 2027-01-02 a root, a certificate for `localhost` that it signed
and one that another key signed under the root's name were given to OpenSSL's server,
and the packages of both releases connected to it on the published 1.1.0 of macOS:

```
                        openssl verify    tlsclient, https_client, http2client
                                          native     bundle     grasm run
signed by the root      OK                connects   connects   connects
signed by another key   refused           connects   connects   connects
```

With 1.1.2's packages the second is refused by all nine: "the signature on localhost
does not check under its issuer's key". Name constraints, by which
a CA may issue for some hosts only, were passed over too, and a certificate that
carried the host name `10.0.0.1` was good for that address; neither is so now.
`certchain.ends_at_root` took a certificate
with a root's name for that root, so `certchain.verify_chain` held one valid that the
forger had signed himself with the root's name as its own, run likewise. What is checked now is in
docs/self-hosting.md §6.37, and `tlschaindiff`, `tlscontrols` and `tlsdiff` hold it.
**With 1.1.0 or 1.1.1:** nothing in these packages helps; do not send anything secret
with them, whichever way the program is run or built. If one has, over a network
you do not trust, change the passwords and keys it sent. The new errors are new
variants of `TlsError` and `ChainError`, and `CertFacts` has four new fields, so a
`match` without `_` and a program that builds a `CertFacts` stop compiling. The
four packages bring others with them, whose names and types a program cannot have
as its own; the changelog lists them.

**pycookies wrote a line break into the header it makes -- *closed 2027-01-02
for 1.1.2, was S1, both commands*.** In 1.1.0, shown with its published binary,
and in 1.1.1 by its source; the package was not in 1.0.0. It followed CPython
3.13.1's `http.cookies`, which did not refuse a control character yet. With
1.1.0

```
import http
import pycookies

fn main() {
    var c = pycookies.new_cookie()
    match pycookies.load(c, "sid=1; Path=\"/\\015\\012Set-Cookie: admin=1\"") {
        Ok(_) -> {
            var r = http.text("ok")
            for m in c.morsels {
                r = http.with_header(r, "Set-Cookie", pycookies.morsel_string(m))
            }
            print(http.render(r))
        }
        Err(_e) -> print("refused")
    }
}
```

prints a response with a second cookie in it, one the program did not set:

```
HTTP/1.1 200 OK
Content-Type: text/plain; charset=utf-8
Content-Length: 2
Set-Cookie: sid=1; Path=/
Set-Cookie: admin=1
Connection: close
```

The header that was read holds no control character: `\015\012` is eight
ordinary characters, which `load` turned into CR and LF. An attribute given to
`set_attribute` was written as it was, but for `Comment`, and so was a quoted
value that `load` had read with a CR or LF in it. A value given to `set` was
escaped, and safe. So a program was open to this if it wrote out cookies read
from someone else, or put text from outside into an attribute.

It is refused now with CPython's message, "Control characters are not allowed in
cookies", in `set`, `set_attribute` and `load`. In a cookie put together by hand,
`morsel_string` and `output` write one escaped, `\015` for a CR, and the new
`output_checked` fails there, as CPython's `output` does. CPython's NEWS lists
the changes under Security, in 3.13.12 (gh-143919), 3.13.13 (gh-145599,
CVE-2026-3644) and 3.13.14 (gh-90309); the package follows 3.13.17 here.
CPython's `OutputString` writes such a cookie as it is; `morsel_string` does not.

**With 1.1.0 or 1.1.1:** look at what would be written before writing it, and at
a text before it becomes an attribute:

```
fn plain(s: str) -> bool {
    return s.codes().all(|c| c >= 32 and c != 127)
}

fn writable(c: SimpleCookie) -> bool {
    return c.morsels.all(|m| plain(pycookies.morsel_string(m)))
}
```

Checking the received header is not enough there, because the octal form passes.

**pyurlparse accepted text beside a bracketed host -- *closed 2027-01-02 for
1.1.2, was S1, both commands*.** In 1.1.0 and, by its source, in 1.1.1; not in
1.0.0. It followed CPython 3.13.1's `urllib.parse`, which did not refuse these
yet:

```
http://[::1]evil.example/               hostname ::1
http://evil.example[::1]/               hostname ::1
http://user@[::1].evil.example:8080/x   hostname ::1, port 8080
http://[::1]:80@evil.example/           hostname evil.example
```

None of the first three is a URL by RFC 3986. A program that asks this package
for the host, to decide whether an address is allowed, and then gives the whole
text to something else that reads the host differently, decides about another
host than the one that is asked. The last one was read rightly, `[::1]:80` being
the user part; CPython refuses it as well. All four are refused now, as by
CPython since 3.13.2; its NEWS lists the change under Security (gh-105704), and
the issue names CVE-2025-0938. The package follows 3.13.17 here.

**With 1.1.0 or 1.1.1:** refuse a netloc whose host part has a bracket anywhere
but around the whole of it:

```
fn brackets_ok(netloc: str) -> bool {
    if not netloc.contains("[") {
        return true
    }
    let parts = netloc.split("@")
    let host = parts[parts.len() - 1]
    if not host.starts_with("[") {
        return false
    }
    let close = host.index_of("]") ?? 0
    let rest = host.substr(close + 1, host.len() - close - 1)
    return rest == "" or rest.starts_with(":")
}
```

**zstd read a damaged file as a good one -- *closed 2027-01-02 for 1.1.2, was
S1, both commands*.** In 1.1.0, shown with its published binary, and in 1.1.1 by
its source; not in 1.0.0. `decode` stopped asking when fewer than four bytes
were left, and stepped over a skippable frame by the length it gives, past the
end of the file:

```
28 bytes, a good file and three more     decoded, where zstd refuses it
3 bytes, the start of a good file        decoded to nothing
10 bytes, a skippable frame said to hold 100 bytes, with 2 there    decoded to nothing
```

The rest of a file that is cut anywhere else was refused before too. `debfile`
reads `control.tar.zst` and `data.tar.zst` with it. The gate compared good
files, and one with a wrong checksum. It cuts them at every length now and puts
stray bytes after them, and holds each to the real `zstd -d`. An empty file is
refused as well, as `zstd -d` does; `ZSTD_decompress` of the library takes one
for nothing at all. **With 1.1.0 or 1.1.1:** nothing in the package tells;
compare the length of what comes out with what the file should hold.

**Seven more readers took a damaged file for a good one, stopped on it, or
refused a good one -- *closed 2027-01-02 for 1.1.2, were S1, both commands*.**
Each was shown in 1.1.0 with its published binary, and holds in 1.1.1, where
these eight packages are the same; none is in 1.0.0. They were found by cutting good files at
every length, changing single bytes and putting stray ones after them, which the
gates had not done.

```
bzip2       `cat a.bz2 b.bz2`                          a's content only
            a good stream and the start of another     a's content only
gif         cut off inside an extension                panic
            a code size of 31, where 12 is the most    no answer in 8 s
flacdec     cut off inside the metadata                panic
            metadata and no frame                      no samples
xzfile      what `xz` writes for bytes that do not
            compress between bytes that do             refused: a good file
            an empty file; padding not in fours        accepted
            a second stream with a wrong first byte    accepted
lzmaalone   a stream and the start of another          accepted
lz4         a block cut off after a match              what came before it
lz4frame    the same, in `block_decode`                what came before it
apng        cut off between two frames                 the frames before it
```

`debfile` reads `control.tar.xz` and `data.tar.xz` with `xzfile`, so a good
package could be refused. Each is held to the real program now: `compressdiff`
compares about 7,000 damaged files with what `xz`, `bzip2`, Python's `lzma`,
`lz4`, `ffmpeg` and Pillow make of them. Where `ffmpeg` and Pillow read on past
damage, `flacdec`, `apng` and `gif` may refuse. What is left on purpose: `gif` fills
in the pixels of a picture whose data is cut off; `bzip2` passes over what
starts no stream, as `bzip2 -d` does; and `lzmaalone` passes over what starts no
header, as Python does.

**With 1.1.0 or 1.1.1:** `gif` and `flacdec` cannot be kept from a panic by what
calls them; give them only files from a source you trust. For the others compare
the length of what comes out with what it should be.

**packages/http wrote a header's name and value as they were given -- *changed
2027-01-02 for 1.1.2, no clause was broken*.** `with_header(r, name, value)`
keeps what it is given and `render` wrote it, so a CR or LF in a value ended the
header there, and what followed was a header of its own. So it is in every
published version, and for `content_type` and `http_client`'s `request` too. Each
CR or LF is written as a space now, as Go's `net/http` does, in names, values and
the content type, and in the method, the path and the host of a request. No
signature changed and no program stops compiling; one that put two headers in
one value on purpose, or folded a long one, writes one line. **With an earlier
version:** ask for the control characters in any value that comes from outside.

**Sixty-one more packages stopped on what they read, never came back, took all
the memory, or gave a wrong answer without a word -- *closed 2027-01-02 for 1.1.2,
were S1, both commands*.** Each was shown in 1.1.0 with its published binary, and
holds in 1.1.1, where they are the same but for `codesig`, whose change there left
the lines at fault as they were. (The libraries that differ between the two are
`codesig`, `jqformat`, `lsm`, `perljsonpp`, `perltextwrap`, `sqlitejournal` and
`toml`.) Of them 1.0.0 has `postgres`,
`wasmvm` and `x25519`. Each has a test that fails on the code before.

They were found by a sweep: of the 621 packages with a function that reads and can
refuse, 603 were given a small good file whole, cut at every length, with stray
bytes after it, with each of its first 64 bytes as 0, 1, 127, 128 and 255, and with
one byte changed in 400 places. What was not reached, for want of a good
file: of those that read bytes `blowfish`, `cast5`, `ed448`, `gvar`, `idea`,
`modarith`, `tlsverify` and `x25519`, which the gate reaches; of those that read text `audiodsp`, `awssig`,
`bitmapindex`, `casefold`, `htmlentities`, `lca`, `log`, `maildir`, `taptest` and
`uuidnamed`. The gate `damaged` goes over 1,280 functions of 426 packages that take bytes, with
fewer variations, and names the 288 others with a reason. Neither says that an
answer is right, only
that one comes; a wrong one was seen where a cut file was accepted or two
programs were compared. The gate found three that the sweep had passed, `codesig`,
`keymap` and `machofat`. What two readings of the changed packages found after that is in
the table too.

With 1.1.0 or 1.1.1 the caller cannot catch a panic, so it has to ask before, or
not read what comes from a source it does not trust:

| Package | What it was given | What came | What to do with 1.1.0 or 1.1.1 |
| --- | --- | --- | --- |
| `formdata`, `grpcwire` | a character above U+00FF, written out | a panic; below it, a wrong name | refuse a part or a header that has one |
| `formdata` | `filename` before `name` | the file's name as the part's | none |
| `tlshandshake`, `tlsverify` (`tlsclient`) | a key share or a signature of a wrong size | a panic; a signature that OpenSSL refuses could hold | connect only to servers you trust |
| `x25519` | a key that is not 32 bytes long | a panic | ask for the length |
| `amqpframe`, `postgres` | a frame, a table or a row that is cut | a panic | connect only to servers you trust |
| `amqpframe` | a 64-bit integer | refused, or written wrong | send 32-bit ones |
| `amqpframe.split_body` | a largest frame of 8 bytes or less | no end | refuse such a server |
| `multipart` | `filename` before `name`, a name with `\"` in it, an empty field | a wrong name; the field left out | none |
| `https_client`, `http2client`, `websocket`, `netdiscovery`, `gopher`, `whois`, `respserver`, `sse`, `mime`, `contentline`, `mboxfile`, `formdata.build` | a line break in a text of the program's | a header, a command or an event of its own | ask for control characters first |
| `tlsverify` (`tlsclient`) | a P-256 key that a CA with an RSA or a P-384 key signed | refused: a good server | none |
| `keymap` | a character that a read cut in two | a panic | give it whole characters |
| `jpeg` | red, green and blue; filling before a marker | wrong colours; refused | none |
| `xzfile`, `debfile` | many blocks, and a limit | more than the limit | none |
| `isobmff`, `plist`, `apng`, `gif`, `wasmvm`, `cmap`, `cff`, `ion`, `dyldinfo`, `chainedfixups`, `machofat` | 11 bytes to 50 KB that ask for the same thing many times over | no end, or all the memory | read only files you trust |
| `icmpv6`, `pflog` | less than its fixed part | a panic | ask for the length |
| `dnssec` | a name beyond ASCII | a panic, or packed wrong | give the name as punycode |
| `sshcert` | a signature with an integer of 33 bytes, without its zero, or with bytes left over | held valid, for the text that was signed | check the certificate with OpenSSH as well |
| `gitindex` | a split index | a part of it | refuse one with `link` among its `extensions` |
| `tiff` | more than 64 strips | black below them | write it with fewer |
| `gpx` | `<wpt lat="1" lon="2"/>`, or single quotes | a neighbour's name, or 0 and 0 | none |
| `bencode` | text beyond ASCII | a length in characters | none |
| `codepage` | `iso-8859-9` | the letters of 8859-15 | do not ask for it |
| `tzrule` | `EST5EDT`, a rule without dates | always summer time | add `,M3.2.0,M11.1.0` |
| `properties` | a character beyond U+FFFF as two escapes | a panic | write the character itself |
| `plist`, `flatbuffers`, `ion` | a 32-bit float that is minus infinity, minus zero or very small | another number | keep it in 64 bits |
| `dwarfaddr` | a name beyond Latin-1 | a panic | none |
| `caffile`, `aiff`, `aufile`, `midi`, `flacmeta`, `jpeg`, `uuencode`, `gpx`, `wasmvm` | a file that is cut | what is left, as if it were all | compare the length with what it should be |
| `bmpread`, `tiff`, `rpmfile`, `wavmeta`, `isobmff`, `jpeg`, `dyldinfo`, `dwarfaddr`, `gpx` | a size or a count that the file does not hold | no end, or all the memory | read only files you trust |
| `bencode`, `pytokenize` | thousands of lists or f-strings in one another | all the memory | count the brackets before |
| `matroska`, `jpegmeta`, `symtab`, `chainedfixups`, `elfread`, `ranlibindex`, `debugnames`, `dwarfline`, `codesig`, `cff`, `cmap`, `glyf`, `basetable`, `varstore`, `csreq`, `jks`, `midx`, `xar`, `zipcrypto`, `terminfo`, `tzfile`, `wkt` | a file that is cut, or a place outside it | a panic | read only files you trust |

**gpx does not read the time of a point -- *open, S3, both commands*.** `time` of
a `GpxPoint` is -1 always. Names with a prefix (`gpx:wpt`) are not read either. **formdata** does not put together a name that is sent in pieces,
`filename*0*`; it is as if there were none (S3). **tzrule** takes the year of an
instant in UTC, so a rule by which summer time lasts all year is an hour out in
the last or first hours of a year (S3).

**Nesting: how deep each reader goes -- *open, S3, both commands*.** These read by
calling themselves, and past some depth the program ends with "stack overflow:
recursion too deep", which is clean and which the caller cannot catch. Measured
on 2027-01-02 at 1,000, 10,000 and 100,000 levels, under `grasm run` and in native
builds, with the Rust command and the one Grasm builds of itself; all of them
read 1,000. No run ended by a signal.

| Reader | 10,000 levels | 100,000 levels |
| --- | --- | --- |
| `json`, `jsjson`, `jqformat`, `pyjson`, `goprintf`, `msgpack`, `bson`, `asn1`, `netstring`, `nginxconf`, `perlpack`, `pyemailutils`, `pymarshal`, `redis`, `ron`, `rubymarshal`, `unitparse`, `wkb`, `bencode` | read by all four | too deep |
| `perlstorable`, `spdx`, `v8serial`, `xml`, `csreq.compile` | too deep natively with the Rust command; read by the others | too deep |
| `avro` | too deep under `run` of the Rust command; read by the others | too deep |
| `gettextmo`, `javaserial`, `regex`, `gotemplate` | too deep with the Rust command; read by the other | too deep |
| `lexgen`, `xmlrpcwire` | too deep but for `run` of the Grasm command | too deep |
| `cssparse`, `yaml`, `toml` | read natively (`cssparse` too deep with the Rust command); slow, below | not ended in 25 s |
| `protoschema` | read by all four | too deep; over 3 GB under `run` of the Grasm command, below |

A limit of their own, far below that, have `rubyjson`, `npminstallchecks`,
`perljsonpp`, `cbor`, `ubjson`, `ion`, `exporttrie`, `gobuildconstraint`,
`graphqlparse`, `plist`, `pyliteral`, `sexpr`, `thriftcompact`, `htmlparse`, `amqpframe`
and `pytokenize`; and `gojson`, `gonetmail`, `npmini`, `yamlish`, `lispreadnumber` and
`csreq.decompile` read 100,000 natively. **Until the others have one:** count the opening
brackets of what comes from outside before you read it. `json`, `xml`, `msgpack`,
`redis` and `yaml` are the ones that most often read what another machine sends.

**Time and memory that grow with the square of the input -- *open, S3, both
commands*.** Native, with the command Grasm builds of itself, on an M1 Pro:
`cssparse` on blocks in one another, 2.1 s for 4,000, 8.3 s for 8,000 and 34 s for
16,000; `yaml` on flow lists in one another, 1.3 s for 8,000, 4.9 s for 16,000
and 21 s for 32,000; `toml` on arrays in one another, 0.14 s for 1,000 and 2.3 s for 4,000. `csreq.compile` built by
the Rust command, 3.2 s for 10,000 brackets and 12 s for 20,000. `lispreadnumber`
under `grasm run`, 10 s for a number of 4,000 digits and 39 s for 8,000; natively
0.07 s. `protoschema` gives every message its full name, `A.A.A`, so messages in
one another need 125 MB at 8,000 deep and 1 GB at 32,000.

**What someone else says may cost time or memory -- *open, S3, both commands*.**

- `encpkcs8` derives its key as many times over as the file says, and `postgres`
  as often as the server says in SCRAM. Four thousand million is a number they may
  say, and the program works through them all. `asn1.parse` shows the count in a
  file before; a server has to be one you trust, and PostgreSQL's own says 4,096.
- `symtab` and `elfread` keep each symbol's name as it stands, and the names of a file
  made for it may all lead into one long text: 94 MB and 1.7 s, and 84 MB and 3.2 s,
  for a file of 80 KB, four times that for twice the size.
- `chainedfixups` keeps each import's name as it stands, in the same way: a small file
  whose imports all lead into one long name takes the two multiplied.
- `apng.decode` gives every frame as the whole picture, four bytes a pixel, and takes
  up to 1,073,741,824 pixels and 1,024 for each byte of the file: 4 GiB, and 4 KiB a
  byte. A file of 20 KB can ask for all of it, as a recording in which little moves
  does for 1.4 GB. Its size and the number of its frames stand in `IHDR` and `acTL`.
- `isobmff.tracks` takes up to 2,097,152 samples of one size and 32 for each byte of the
  file, at about 190 bytes each: 400 MB for a small file, and 6 KB a byte. An hour
  of ADPCM sound in a QuickTime file is 158,760,000.
- `gif.parse` and `gif.render` give every frame as a list of numbers, 24 bytes a
  pixel. The largest file found here, 1.9 MB with 684 frames of 1126 by 671, would need 12 GB.

**Functions that cannot refuse -- *open, S3, both commands*.** All but the one
of `codesig` have no error in their type, which cannot change before 2.0, and they end
the program where their argument is too short or of a wrong size. Ask for the length first. No peer's input
reaches one of these unasked through a package here that speaks a protocol; that
was followed through `noise`, `tlsclient`, `tlsverify`, `sshkdf` and the JWT
packages, and where it was not so it is mended above.

- Too short an input: `mpls.decode_entry`, `ospf.lsa_header` and `lsa_checksum`,
  `goquote.decode_rune`, `rustescape.debug_char`, `sdlevent` (`u32_at`, `i32_at`,
  `kind_of`, `decode`), `crc64.from_bytes`, `xzfile.check_kind`, `pcframe`
  (`from_rgb`, `from_gray`), `suffixarray.lcp_array`, `cbor.is_canonical`,
  `crc32.from_bytes`, `proxyproto.render_ip`, `termios.raw_of`, `krb5kdf.nfold`;
  and `crc32`, `crc64` and `oggpage.crc` where the table they are given is short.
- An image whose space for the signature lies past its end:
  `codesig.linker_sign_limit`. `linker_sign` refuses it.
- A key, a nonce or a block of a wrong size: `aes`, `age.public_of`, `aria`,
  `camellia`, `chacha20`, `chachapoly`, `ed25519`, `noise.initiate`, `nonce`,
  `numtheory.crt`, `p256`, `poly1305`, `rc2`, `rfc6979.start`, and of `x25519` all
  but `shared_secret`.

**Ten that accept a file the real program refuses -- *open, S3, both commands*.**
S3 and no higher, because what they give is the content that is there, the same as
from the whole file where nothing but padding or free space is missing. But they do
not say that the file is not whole.

- `cpio`: an archive that lacks the last byte of padding after its `TRAILER!!!`
  is read; `cpio -it` and `bsdtar` refuse it. Every entry is there.
- `lzw.decode_compress`: a `.Z` file has no end mark, so a cut one is read by
  everything. `uncompress` and `gzip` give one to six bytes more at 56 of 586
  lengths, where the last code is not whole; at four of them those bytes are
  wrong, and at three they refuse what this reads. What this gives is always the
  start of the right content.
- `lz4frame`: a skippable frame that is cut off is passed over, as by lz4 1.10.0,
  which the package follows; 1.11.1 refuses it.
- `webp`, `sgiimage` and `gettextmo` read a file without its last byte, and
  `pkgbom` one without its last 52. Each gives what the whole file gives, on the files
  tried.
- `pcapng` reads an empty file, and one cut between two blocks; `pnm` passes over stray
  bytes after a plain bitmap; `base32` takes a last group of a length that no encoder writes.

**What the two readings of 2027-01-02 left -- *open, S3, both commands*.** Each is
rare, or refuses or accepts a little too much; none ends the program.

- `jpeg`: a picture whose quantization table is not in the file is decoded with
  zeros, where djpeg refuses it. Colour that is halved from top to bottom alone
  (1x2) is repeated and not smoothed as libjpeg does: 3.5 of 255 off on
  average and 91 at most, on the picture tried. Halved across, or both ways, it is as
  libjpeg's.
- `flacdec` reads a file that is cut exactly between two frames, and gives the samples
  that are there, as ffmpeg does; compare their number with what `flacmeta` reads in the file's head.
- `jpeg` refuses a picture of four components (CMYK), whose fourth was lost before.
- `bmpread` refuses a run-length picture whose rows end early if it has more
  than 4,194,304 pixels and 512 for each byte of the file.
- `tiff` refuses a file without `StripByteCounts`, which libtiff reads by guessing.
  1.1.0 gave wrong pixels for it.
- `midi` refuses a file whose header counts more tracks than are there.
- `tzrule` takes `EST5:` and `/2:` for `EST5` and `/2`, and an offset of eighteen
  digits, which it computes wrong; no zone has one.
- `tlsverify` takes the first root of its store whose name fits and no other, so where a
  store holds two roots of one name and different keys it can refuse a good server. It
  does not ask whether a certificate was revoked, and nor does `tlsclient`.
- `tlsverify` and `certchain` read the name constraints on host names and addresses. One
  on another form, a directory name, a mail address or a URI, says nothing of a host: it is
  passed over, and where the extension is critical the chain is refused.
- `tlsverify` takes a server's certificate that is itself a CA whose key may only sign
  certificates, and a handshake signed with RSA PKCS#1 v1.5, which TLS 1.3 forbids there.
  It refuses a certificate whose key is for key agreement alone. OpenSSL decides each of
  the three the other way.
- `codesig.problems` finds none in a signature that lists no page of the file, and
  so covers nothing: look at the number of `code` slots too.
- `formdata` reads a charset that it does not know as Latin-1, and a name that ends
  in a backslash as Python's `email` does, with the quote taken in.
- Texts that a program gives and that are written as they are, a line break or a
  separator in them included: the fields and the message of `syslog`, the command of
  `stomp`, `robots.render`, `knownhosts.render`, `gitobj.write_commit` (an
  author with a line break writes a header), `linkheader.render` (a `"` in a title, a
  `>` in an address), `csp.build` (a `;`), the address and `cnonce` of `digestauth`, a
  component's name in `icalendar` and `vcard`, and `log.render_text`. Ask for them
  in what comes from outside. `cors`, `cloudevents`, `oauth2` and `cookiejar` give
  headers as they were given too, and `http` and its clients clean them.

**The packages that follow another program follow one release of it -- *by
design*.** "As CPython 3.13 runs it" in a package's header means 3.13.1, the
release its gate names; `pycookies`, and `pyurlparse` for a bracketed host,
follow 3.13.17, and say so there. A later patch release can answer differently,
and the gates run against one say so. What was found against CPython 3.13.17,
Go 1.26.12, SBCL 2.6.11, lz4 1.11.1, pip 26.2.2 and the calendars of Node
25.2.1, on the gates' own inputs:

*CPython 3.13.1; compared with 3.13.17:*

- `pyhttpheaders`: `join_header_words` quotes more values. A line break in a
  value is written as it is by both. (3.13.4, gh-130631.)

- `pyrobotparser`: rules are matched after RFC 9309, and `Disallow: *` is kept
  where ours writes `%2A`. (3.13.8, gh-88375; 3.13.14, gh-138907; others.)

- `pytextwrap`: a blank is not left at the end of a line after a broken word.
  (3.13.10, gh-139065.)

- `pyfractions`: format `=+z#8,.0f` of 0 gives `+00,000.`, ours `+000000.`.
  (3.13.6, gh-130664.)

- `pydatetime`: `fromisoformat` keeps the fraction of an offset's second,
  `+00:00:00.5`; ours drops it. (3.13.15, gh-152079 and gh-152157; 3.13.16,
  gh-152204.)

- `pyipaddress`: `exploded` and `reverse_pointer` of an address with a scope,
  `fe80::1%eth0`, answer; ours raise `AddressValueError`. (3.13.16, bpo-44012.)

- `pyipaddress`: an address that is too long is refused with "At most 45
  characters expected"; ours refuses it in other words. (3.13.4 or 3.13.10;
  which was not settled.)

- `pystrptime`: `%O` directives, a stray `%`, and the text for a bad directive;
  an hour padded with a blank, `%H` of ` 7`, which ours refuses. (no entry
  found.)

- `pystatistics`: `stdev` and `pstdev` of data with an infinity or a NaN say
  "inf or nan encountered in data"; ours say `'float' object has no attribute
  'numerator'`. (no entry found.)

- `pyreprlib`: an integer of more than 4,300 digits is described; ours raises
  `ValueError`. (gh-135487 by the package's own comment; release not found.)

- `pyjson`: a text cut off after `\ud800` is an "Unterminated string"; ours says
  "Invalid \uXXXX escape". (no entry found.)

- `hangul`: `lookup` takes a Hangul syllable's name in lower case; ours does
  not. 3.14.0 does not either. (no entry found.)

*Go 1.25 (1.25.5); compared with 1.26.12:*

- `gourl`: `JoinPath` gives the error for `%zz`; ours gives the base. (in
  1.26.0.)

- `gourl`: `s3://]x[e:f/` is an "invalid IP-literal"; ours calls it an invalid
  port. (after 1.26.0, by 1.26.3.)

- `gohttpcookie`: an empty value in quotes, `a=""`, keeps its quotes. (in
  1.26.0.)

- `gopath`: `Rel` gives `../..`, ours `../../.`. (in 1.26.0.)

- `gonetmail`: a comment after an encoded name is refused; ours accepts it.
  (after 1.26.0, by 1.26.3.)

- `gomime`: an encoded word after a broken one is decoded; ours leaves it.
  (after 1.26.3, by 1.26.12.)

*SBCL 2.6.8; compared with 2.6.11:*

- lispprint, lispformat: the smallest single float prints as `1.0e-45`; ours
  `1.4012985e-45`. (2.6.10: how subnormal numbers print.)

*lz4 1.10.0; compared with 1.11.1:*

- `lz4`: a skippable frame that is cut off is an error, and a legacy frame
  followed by four zero bytes is accepted; ours has it the other way round. (no
  entry found up to 1.12.1.)

*packaging 24.1; compared with pip 26.2.2:*

- `pytags`: `cp313t` also gives the `abi3t` tags. (between packaging 25.0 and
  26.2.)

*pip 24.3; compared with pip 26.2.2:*

- `pyreqfile`: pip no longer has `--global-option` (gone by 25.3) and has a new
  `--no-require-hashes` (there by 26.2.2, not in 25.3). A file that names the
  first is an error there and read here, and the list in an "ambiguous option"
  message is longer there.

- `pyreqfile`: `--use-feature` has more choices there, a missing constraints
  file is called one, and `pkg -e ./src` counts as editable. (releases not
  looked up.)

*ICU 78.1; compared with ICU 77.1, in Node 25.2.1's own build:*

- the calendar packages: an *older* one: eras are named `ERA0` and `ERA1`, and
  some Hebrew days near a new year are one day early. (ours agree with 78.1 and
  78.3.)

SQLite's `printf`, `sqliteprintf`, follows 3.51.1. An *older* one differs:
3.50.4 prints `-0.0` for `printf('%#.1f', -1.2343e-05)`, where 3.51.1 and this
package print `0.0`.

*SQLite 3.51.1; compared with 3.54.1:*

- `sqliteprintf`: a number written as a text has up to 17 digits there, `1.0/3`
  as `0.33333333333333332`, and 15 here; a format that names no known conversion
  first, `%.1S`, gives an empty text there and NULL here; `%!.2f` of
  1234567890123456789 ends in `770.0` there and in `768.0` here; and some last
  digits are rounded otherwise. (releases not looked up.)

- `sqlitedatetime`: a time in the hour 24, `24:59`, is NULL there and is read
  here, and `24:00` is `00:00:00` there. (release not looked up.)

Where no entry was found, the difference is shown by running the two releases
and not explained by a note. For CPython, 3.13.1 itself was not run again: the
packages were checked against it when they were written, and the differing
answers were compared with 3.12.12 and 3.9.6. For Go they were compared with
1.25.5, and ours differs from it in none of them.

## Found on 2026-12-27 by asking what is checked of a type not known yet

**A value used before its type is known is not checked -- *closed 2026-12-27 for
1.1.2, was S1, both commands*.**

```
fn main() {
    var xs = []
    for i in 0..2 {
        if xs.len() > 0 {
            let e = xs[0]
            let n: i64 = e.to_upper()
            print("{n * 2}")
        }
        xs.push("abc")
    }
}
```

was accepted; `grasm run` stopped with "invalid operands `ABC` and `2`" and a
native build printed a number that is nowhere in the program. In 1.0.0 and 1.1.0
by their published binaries, and in 1.1.1 by its source. A type known only from a
later line is open until then ([T-INFER-LOCAL]), and a method call on an open type
was answered with a new open type and never looked at again: not the method, nor
its arguments, nor what the result was used as. A field read of what a closure
gives, `let n: i64 = f(2).c`, was looked at later and its mismatch thrown away.
The same through a `None`, a `map()`, a generic function's result and a channel.

A body in which that happened is checked again now, with what the literal has
turned out to hold given to it, until nothing is learnt; so it is accepted or
refused as the program with the type written there, in the same words. It is
checked a hundred times at most, and refused past that by name. None of the
repository's programs needed a second time. Where a call's type is known in the
end and the body could not be checked with it, the call is refused: "cannot tell
what `f` is called on here".

What was asked of a type only where it stood, and passed when it was open, is
asked again at the body's end: whether `sort`, `max` and `<` can order it
([T-COMPARE], S2), what a region gives and uses ([T-REGION-ESCAPE], S2), whether a
parallel operation, a task or a channel gets at a `ref` ([T-REF-CAPTURE],
[E-CONCURRENT]; in 1.1.0 S1, natively: such a function ran on several threads),
and what a linear value is still owed ([T-LINEAR]).

**A failure whose type is known later is lost -- *closed 2026-12-27 for 1.1.2, was
S2, both commands*.** `let f = |k| risky(k)`, then `let x = f(1)`: accepted, and
the failure gone without a word, where `let x = risky(1)` is refused
([G-TYPE-FALLIBLE], [T-FALLIBLE-UNHANDLED]). `print`, `eprint` and a text's
`{f(1)}` took it too. In 1.0.0 and 1.1.0 by their published binaries. All are
refused now in the words the plain call has.

**A variant's bare name in a `match` is taken for a new name -- *closed 2026-12-27
for 1.1.2, was S1, in native builds of the Rust command and in the Grasm
toolchain; in no published version*.** `match xs[0] { Star -> true  _ -> false }`,
where `xs` is a list whose type a later `push(Star)` says, was `true` for every
value: a name that is no variant of the value's type binds it ([G-PAT-BIND]), and
the type was not known. 1.1.0 asked again when it built. Since f3cf9346, which
gives every variable a name of its own before the backend reads the program, that
answer is the checker's, given too early. It waits for the type now, as a method
does. Nothing else that commit takes from the checker depends on a type.

**A closure settled inside another sees that one's names -- *closed 2026-12-27 for
1.1.2, was S2, the Rust command; in no published version*.** `print(a(b(1)))`, with
`a` and `b` closures that wait for their first call: `a`'s body is checked while
`b`'s call is, and was given the names of `b`'s line, not of its own, wherever a
name is bound twice. A right program was refused and a wrong one accepted. Since
79ad0006, in 1.1.2's own tree.

**`grasm check` ends in a stack overflow -- *closed 2026-12-27 for 1.1.2, was S1,
the Rust command*.** `var r = ref(None)`, then `r.value = Some(r)`; and `var xs =
[]`, then `xs.push(ref(B{ v: xs }))` for `type B[T] = { v: T }`. Before a type is
given to an open one it is searched for that one, which would make it hold itself,
and `ref` was not searched. In 1.1.0 by its published binary. The types are
written out there now, each of them, so that a new one cannot be left out.

**A type parameter's bound is not asked of a call in a test -- *closed 2026-12-27
for 1.1.2, was S3, both commands*.** `say(3)` in a `test` or a `bench`, for `fn
say[T: Show](x: T)` and an `i64` that has no `impl Show`, was accepted where no
function came after it: the bounds of a body were settled at the end of the next
function's ([T-INTERFACE-UNSATISFIED]). They are settled at the end of their own.
In 1.1.0 too.

**A function that reaches a `ref` by a longer way passes `par_map` -- *open, S3,
both commands*.** [T-REF-CAPTURE] refuses `xs.par_map(|k| bump(r, k))` for an `r`
from outside, and not the same function

- through a parameter, `fn go(f: fn(i64) -> i64)` with `par_map(f)` in it, or in a
  closure around it, `par_map(|k| f(k))`;
- under a second name, `let g = f`, or picked by an `if`;
- from a struct's field or a list, which a native build refuses to compile;
- called by a closure inside the closure.

Every one runs right, in one thread, since [T-REF-CAPTURE]'s native half asks what
the function holds (below, 2026-12-25). 1.1.0 ran them on several.

**The Grasm toolchain's language server reports a constant whose type a later
function settles -- *closed 2026-12-28, was S3, in no published version: 1.1.0's
language server is the Rust one, and so is 1.1.2's*.** `let nothing = []` and,
below it or in another module, `fn all() -> [i64] { nothing }`: `grasm check`
accepts it, and `grasm lsp` said "this empty literal's element type is not
determined by anything", or "leaves a type parameter undetermined" for a `None`.
Its engine checks each module from the declarations alone, where the type is still
open. It checks such a program whole now (docs/self-hosting.md §6.98).

**The Grasm toolchain's debugger shows a constant's block under the reader's
names -- *closed 2026-12-29, was S4, in no published version: 1.1.0's `grasm dap`
is the Rust one, and so is 1.1.2's*.** `let TOTAL = { let half = 4 ... }`, read for
the first time in a `main` whose own first variable is `x`: stopped inside the
block, the toolchain's variables pane said `x` = 4, and nothing of `half`. A
constant's variables are numbered from 0, as a function's are, and were looked up in
the reader's names; those of a closure made in the block had none. What the program
does was right, stepped or not. The block has names and scopes of its own now
(docs/self-hosting.md §6.99). 1.1.0's `grasm dap` shows the block's variables with
their names, and the reader's beside them; 1.1.2's, like the toolchain's now, shows the
block's alone, as a constant's initializer sees nothing of who reads it ([E-CONST]).

**A `match` on a constant whose type a later function settles is not checked --
*open, S3, both commands*.** `let NONE = None`, a function that matches it and calls
a method on what `Some(v)` holds, and below it one that returns it as an
`Option[i64]`. The method may be one an `i64` has not. Such a constant holds no
value of that type, so the arm never runs.

**A function that performs a handled effect can be kept outside its `with` --
*open, S3, both commands*.** `fs.push(asks)` inside `with Ask handled_by ..` is
refused where `fs` is a `[fn(i64) -> i64 / {Ask}]`, and accepted where it is a
`var fs = []` of the line above. A call of `fs[0]` outside the block is refused as
an unhandled effect all the same ([T-EFFECT-DISCHARGE]).

**A method on what a later-settled `None` holds is not built -- *open, S3, the Rust
command*.** `var best = None`, a `match best` with a method called on `Some(v)`'s `v`,
and `best = Some("a")` below it: `grasm run` is right and a native build stops with
"a call of `to_upper` that this backend cannot resolve the way the checker did". In
1.1.0 too. The Grasm toolchain builds it.

**Some uses of a type known later are refused though they are right -- *open, S3,
both commands*.** `xs[0][1]`, `for c in xs[0]`, `xs[0] ?? 0`, `xs[0](1)` and a pattern
with fields, `Some(v)`, above the line that says what `xs` holds: "cannot index
into `_`" and the like. Write the type at the literal.

## Found on 2026-12-26 by holding this page to the release's bar

**A name with a NUL in it is cut there -- *closed 2026-12-26 for 1.1.2, was
S1, in the Rust command's native builds; open, S1, in the Grasm toolchain*.**
A program that checks a name's ending and opens it can be led to another file:

```
fn main() / {io} {
    let name = "private.key\u{0}.txt"
    if name.ends_with(".txt") {
        print(read_file(name) ?? "refused")
    }
}
```

`grasm run` answers `IoFailed(file name contained an unexpected NUL byte)`. A
native build handed the text to the system, which reads a name up to its first
NUL, and printed what is in `private.key`. So did every built-in that takes a
path, creating, changing or removing the file of the shorter name; a host's
name; `env`, which found the shorter variable; and `proc_run` and
`proc_pipeline`, which ran the shorter program with the shorter arguments. In
every version that has them. The Rust runtime makes a C string in one place
now, and it refuses a NUL in `grasm run`'s words. A `str` handed to an `extern
fn` was refused already ([T-EXTERN-POINTER]), and a NUL in what is read,
written or sent is data, as it was.

The Grasm runtime (`compiler/rt`) cuts names the same, under the Grasm
command's `grasm run` too. Queued for the cutover, and with it the corpus
program that would be red there until then: under [L-LIB-IO], every built-in
that takes a name given one with a NUL, and `env`, `file_exists`, `proc_run`
and `proc_pipeline`. The Rust command is held to it by
`a_name_with_a_nul_is_refused_and_never_cut` (`crates/grasm/tests/cli_tests.rs`),
under `grasm run` and built.

The gate `fuzz_rtsys` holds the two runtimes to each other, and holds this one
difference exactly, in a program of its own (`compiler/rtsys/nulname.gr`): the
Rust runtime refuses to write, to make a directory and to rename under such a
name, and makes nothing; `compiler/rt` makes the file and the directory of the
shorter names. It fails if the Rust side cuts a name again, and it fails when
`compiler/rt` is mended, until the name is one of `sysfuzz.gr`'s again, whose
answers must be equal. **The cutover may not happen while this check still
expects a difference.**

**A value bound over by a second `let` is held to the end of its block --
*open, S3 (2026-12-26), the Grasm toolchain's native builds; not the Rust
command's, which 1.1.2 ships*.** The first `xs` here cannot be named after the
second:

```
fn big(n: i64) -> [i64] {
    var out: [i64] = []
    for i in 0..n { out.push(i) }
    out
}

fn go(d: i64) -> i64 {
    if d == 0 { return 0 }
    let xs = big(200000)
    let xs = [xs.len()]
    xs[0] + go(d - 1)
}

fn main() { print("{go(200)}") }
```

Every command prints 40000000. The Rust command's native build gives the first
list back at the second `let` and needs 4.4 MB, as 1.1.0's does; `compiler/mir` holds
every one until its call returns, and needs 309 MB. `grasm run` holds them as well,
533 MB in the Rust command, so no engine promises the moment and no clause is
broken: nothing leaks and no answer is wrong. But a program that fits in memory
built by 1.1.x may not when the Grasm toolchain builds it, so it blocks the cutover,
and not 1.1.2.

The gate `leakcheck` holds the two native builds to exactly this: the Rust
command's to 48 MB, and the Grasm command's to the right answer in more than 48 MB
and at most 400, so that it fails if the hold grows and on the day it is mended.
**The cutover may not happen while this check still expects a difference.**

## Found on 2026-12-26 by asking what a caller performs

**What a method performs, its caller does not -- *closed 2026-12-26 for 1.1.2,
was S2, both commands*.**

```
effect Ask {
    fn ask() -> i64
}

actor Tally(n: i64) {
    var held: i64 = n

    fn told(self) -> i64 {
        self.held + Ask.ask()
    }
}

fn main() {
    let t = Tally(1)
    print("{t.told()}")
}
```

was accepted and stopped with "unhandled effect `Ask.ask`", under `grasm run` and
built; [T-EFFECT-DISCHARGE] refuses it. In 1.1.0 and 1.1.1 too, the first by its
published binary, the second by its source. A call of an actor's method was
charged nothing, and nor was one of an `impl`'s method on a value of a concrete
type, `Coin{ v: 1 }.save()`, whose interface declares a row; a call through a type
parameter was right. So a function that declares `/ {}` could print, and an actor's
method could perform `async` through another method of its own. The caller is
charged the method's own row now, less what a `with` around the call handles.

The same fault let a package past its limit, which README.md promises holds: `lib`
with `capabilities = []` took a value from another package, one that permits `io`,
and called a method of the value's type, or of the actor it was, that reads a
file. The published 1.1.0 checks, runs and builds such a program, and its
`grasm deps` prints `lib performs [] permits []`. A method of the package's own
types was counted there, and so was a call through a struct's field. `lib` is
refused now, whether or not the program reaches the file that makes the call,
and `grasm deps` prints `performs [io]`. `latetest` keeps both (effect-06 and
effect-07).

**A function that prints runs on several threads -- *closed 2026-12-26 for 1.1.2,
was S1, both commands*.**

```
type Box = { f: fn(i64) -> i64 / {io}, k: i64 }

fn loud(x: i64) -> i64 {
    print("n {x}")
    x
}

fn field(b: Box) -> i64 {
    b.f(b.k)
}

fn main() {
    var bs: [Box] = []
    for i in 0..400 { bs.push(Box{ f: loud, k: i }) }
    print(bs.par_map(field).len())
}
```

A native build printed the lines in another order each time, where `grasm run` has
one; [T-PAR-MAP-PURE] refuses it. 1.1.0 and 1.1.1 as above. What a function performs is
part of its type, and the types were made before the calls were understood that
only a type explains: through a field, of a value taken out of one, of a
parameter, of a method. `field` had the type of a function that performs nothing, so
it also passed for a parameter, a field, a list or a name that says so. And two
`spawn` tasks of a `parallel` block that call a function which prints by an actor's or an
`impl`'s method ran at once, natively, and printed in any order: 9 runs of 10 were
not `grasm run`'s, and 10 of 10 built by the published 1.1.0.

Both checkers now compare what each function and each closure performs with what
its type was made to say, and where a type says too little they check the program
again with the right one, until none grows (docs/self-hosting.md §6.95). Of 2,297
programs of the repository 90 are checked twice, and none is refused that was
accepted. The gate `rowtable` holds 28 ways for a function to perform something to
17 uses of a function value.

The types that said too little refused some sound programs as well: `[field, loud]` was "this
expects a function that performs nothing", over-strict, S3. It is accepted now.

A doc example that calls a method, a field or a value is counted in its
package's ceiling by what the example's own program performs; it was read without
types, and counted for nothing.

**`check` is slow where many packages have a ceiling -- *open, S4, both commands,
1.1.0 too*.** To hold a package to its `capabilities`, each of its source files is
loaded and checked as a program of its own, with all it imports, and one whose
functions perform more than their types say is checked twice there as well. `grasm check` of
`compiler/grasm` takes 2.65 million million instructions, 166 s when it was timed under load, most of
it so. Every answer is right.

**An actor's method that declares a row cannot read the actor's fields --
*closed 2026-12-26 for 1.1.2, was S3, both commands*.** `fn told(self) -> i64 / {io} {
self.held }` was refused with "`Tally` has no field `held`", and so was a method with a
row in the type of a parameter or of its answer: the row's `}` was taken for the
body's end. In 1.1.0 too, by its source.

**A `ref` in a handler that is a value crashes a program built by the Rust command
and run on the Grasm runtime -- *closed 2026-12-26; no release ships that pair*.**
Since the walk for a `ref` before a `par_map` (above), the Rust command says of each
word a handler's operation captured whether it is a box and, with a second bit,
whether it may reach a `ref`. `compiler/rt` took any flag for a box, and let go of a
`ref`'s number as if it were an address. The gate `rtswap` found it in log-demo,
metrics-demo and trace-demo, whose sinks collect into a `ref`. It reads the one bit
now; [T-REF-CAPTURE] has the program, and `rtcontrols` the fault, `env-ref`.

## Found on 2026-12-26 by a second review

**A copied struct shares its text or its list with the one it was copied from
-- *closed 2026-12-26 for 1.1.2, was S1, the Rust command's native builds*.**

```
type Node = { name: str, v: i64 }

fn main() {
    let p = Node{ name: "node name long enough {1}", v: 1 }
    var q = Node{ name: "other name long enough {2}", v: 2 }
    q = p
    print("{q.name} {p.name}")
}
```

prints the first name twice. The published 1.1.0 built it to do that and then
stop with exit 134, or to print another text where either was read later; and so
`rows[0] = rows[2]` in a list of such structs. A native build keeps a struct as
its words where it can, and a `str`, `[i64]`, `[f64]` or `[bool]` field that
the program only reads -- prints, compares, indexes, asks the length of --
inside it. Such a field is duplicated when the struct is copied. The two
assignments, to a variable and to an element, duplicated it where the source
is and wrote the new words there, so that the target had the source's old ones
and the two shared them. They copy first now, as an argument, a `let` and
a `push` did. 1.1.1 and 1.0.0 were not run for it. `grasm run` was right, and
so is the Grasm toolchain. [E-VALUE-SEMANTICS] holds it.

**Two tasks lend one variable `inout` at once -- *closed 2026-12-26 for 1.1.2,
was S1, the Rust command's native builds*.**

```
fn next(inout n: i64) -> i64 {
    n = n + 1
    n
}

fn main() {
    var n = 0
    var a = 0
    var b = 0
    parallel {
        spawn { a = next(n) }
        spawn { b = next(n) }
    }
    print("{a} {b} {n}")
}
```

prints `1 2 2`; the published 1.1.0 built it to print `1 1 0`, and with a list
in place of the number what one task or all of them had pushed was lost. The
tasks were proved independent ([E-NOT-PARALLEL]): `next` performs nothing, and
that it writes what it is lent was not asked. A call to a function with an
`inout` parameter, even of the task's own target, proves nothing now, and such
tasks run in order. No program is refused. `grasm run` was right, and the Grasm
toolchain runs every task in order. 1.1.1 was not run for it; 1.0.0 runs all tasks in order.
[E-NOT-PARALLEL] holds a number, a list and a target.

**What an actor's method writes to an `inout` argument is lost -- *closed
2026-12-26 for 1.1.2, was S1, the Rust command's `grasm run`*.**

```
actor A(k: i64) {
    var n: i64 = k
    fn add(inout self, inout b: [i64]) -> i64 {
        b.push(9)
        self.n = self.n + 1
        self.n
    }
}

fn main() {
    let a = A(0)
    var v = [1]
    let r = a.add(v)
    print("{r} {v}")
}
```

prints `1 [1, 9]`, as a native build does; `grasm run` of the published 1.1.0
printed `1 [1]`. The interpreter called a function by its name, a function of
another module and a method in three ways, and the third did not write back.
There is one way now. The Grasm toolchain is right. `panictest` holds it, with
two programs whose method moves a loop's index and cuts its buffer.

**A loop misses its "index out of bounds" after an actor's method has moved the
index -- *closed 2026-12-26 for 1.1.2, was S1, the Rust command's native
builds*.** In a
`while` over `b.at(i)`, a call `a.far(i)` of an actor's method that takes `i`
`inout` and adds a million to it has to end in "index out of bounds", as under
`grasm run`; the published 1.1.0 built a program that printed a number and left
with 0, and so where the method replaces `b`. The compiler asks which of a
call's arguments may be written, and knew an actor's method by the name it
gives the function, `far@A`, not by the one the call says, so it took the call
for a built-in's, which writes none. Both names are known now, and an `impl`'s
with them; there the checker lets no parameter be `inout`. 1.1.1 and 1.0.0 were
not run for it. The Grasm toolchain is right. `panictest` holds both programs.

**A method call reads its receiver too early, and runs its index twice --
*closed 2026-12-26 for 1.1.2, was S1, the Rust command, natively and under
`grasm run`*.**

```
fn next(inout n: i64) -> i64 {
    n = n + 1
    n
}

fn zap(inout xs: [i64], k: i64) -> i64 {
    xs.push(k)
    xs.len()
}

fn main() {
    var n = 0
    var g = [[1], [2], [3], [4]]
    print("{g[next(n)].zap(next(n))} {n} {g}")
    var h = [3, 1, 2]
    print("{h.zap(h.zap(3))} {h}")
}
```

prints `2 2 [[1], [2, 2], [3], [4]]` and `5 [3, 1, 2, 3, 4]`. `x.f(a)` is
`f(x, a)` ([L-UFCS]), and `zap(g[next(n)], next(n))` was right; the method form
read its receiver first, as it must for a built-in's, and then looked for the
place again. So `next` ran three times, `grasm run` of the published 1.1.0
pushing to the fourth list, and the inner `zap`'s push was lost under
`grasm run`. A call of a function that takes its first parameter `inout` is now
that function's call in both. And in a native build the index
of `g[next(n)] = v`, `+=` or `g[next(n)].push(v)` ran again wherever `v` runs an
assignment: a block that has one, `{ m = 1  5 }`, was enough, and so was a call
of a small function whose body the build puts in place, `sum([4, 5])`. The
write then went to another element, or read one and wrote the next. And the
index of an element that is a struct kept as its
words ran after the value ([E-ORDER-LTR]). 1.1.1 and 1.0.0 were not run for
it. The Grasm toolchain is right. [E-ORDER-LTR] holds them.

**A recursion through a function kept in a value ends in a crash -- *closed
2026-12-26 for 1.1.2, was S1, the Rust command's native builds*.**

```
type B = { f: fn(B, i64) -> i64 }

fn go(b: B, n: i64) -> i64 {
    if n == 0 { 0 } else { 1 + (b.f)(b, n - 1) }
}

fn main() {
    print("{go(B{ f: go }, 100000000)}")
}
```

has to stop with "stack overflow: recursion too deep" ([E-RECURSION-DEPTH]);
the published 1.1.0 built it to end in exit 139 with no message. So with the
function in a constant's list, a tuple, an option or a map, or handed to
`sort_by`. Only a function that can reach itself checks its stack, and what it
calls was read from the names in it; a call of what a value holds was passed
over in the function that makes it. It counts as a call of any function now, as
do one of an effect's operation, of a C function, and of a built-in that is
given a function from a variable; and the names are read by the walk that has
no form left out. The Grasm command's own builds still end so where the
function is in a field: open, S1, the next entry. 1.1.1 and 1.0.0 were not run for
it. `depthtest` holds four of the kinds.

**A recursion through a function in a struct's field ends in a crash -- *open,
S1, the Grasm toolchain's native builds only*.** The program above, built by
the Grasm command, ends in exit 139 with no message where [E-RECURSION-DEPTH]
promises a panic; and so with `b.f(b, n - 1)`, with the function in an option
in the field, and where a method of an interface calls the field. The Rust
command did so too, until the entry above. A constant's list, a tuple, a map
and `sort_by` are right there. It does not hold 1.1.2, whose command is the
Rust one; it blocks the release in which the Grasm toolchain takes its place.

**A closure in a loop, or in a generic function used at two types, stops the
native build -- *closed 2026-12-26 for 1.1.2, was S3, the Rust command*.** A
`while` over `b.at(i)` is compiled twice, once without the bound's check, and a
generic function once for each type; a closure in either was compiled under one
name each time: "internal compiler error -- the generated code did not verify",
"Duplicate definition". 1.1.0 built the loop where an inner block has another
variable of the index's name, not seeing that it might need the check. Each
copy has its own name now. `scripts/fuzz_held.py` builds all of its cells, and
[E-CLOSURE-CAPTURE] holds the three shapes.

**`net_workers` never starts where its function holds a deeply shared value --
*closed 2026-12-26, never published, S1, both of the Rust command's engines*.**
The question whether a function reaches a `ref`, asked since the mend of
2026-12-26 below, followed a value as often as there are ways to it: with
`q = Two(q, q)` sixty times, 2^60. A box with more than one holder is
followed once now. `par_map` gave up after four million and ran in order; it
gets its answer. The Grasm toolchain had the same walk and the same mend
(docs/self-hosting.md §6.78). scripts/fixtures/par/ref holds it.

**A constant is read with its reader's variables -- *closed 2026-12-26 for
1.1.2, was S1, the Rust command, under `grasm run` and natively*.**

```
let A = 3
let B = A + 1

fn main() {
    let A = 10
    print("{B} {A}")
}
```

prints `4 10`; the published 1.1.0 printed `11 10`, under `grasm run` and built
natively. The interpreter computed a constant where it was first read, with the
variables of that function in reach, and kept what came of it for the whole
run. No closure is needed; one in a constant,
`let F: fn(i64) -> i64 = |x| x + A`, kept the variable. It is computed among its
own module's names alone now. The native build was mended the day before, with
the names below. 1.1.1 and 1.0.0 were not run for it. The Grasm toolchain is
right. [E-CONST] holds it for numbers, lists, a struct and closures.

**A constant's use of a struct is not looked at -- *closed 2026-12-26 for
1.1.2, was S1, the Rust command's native builds*.**

```
type P = { name: str, v: i64 }

fn mk(i: i64) -> P {
    P{ name: "a long enough name {i}", v: i }
}

let SAME = [mk(1), mk(2)].contains(mk(1))

fn main() {
    print("{mk(3).name} {SAME}")
}
```

prints "a long enough name 3 true"; the published 1.1.0 built it to stop with
"expected a list", and a constant with a `map` and a `filter` over such structs
to stop with exit 133. Whether a struct may be kept as its words is asked of
every use the program makes of it, and the uses in a constant's value were
passed over, as were those in the types of an effect's operations and of an
interface's methods. They are looked at now. The same omission made the
compiler stop on `let A = "{mk(8)}"` and on a struct handed to a generic
function in a constant, and refuse a constant whose block names a handler by a
`let`; those build now. 1.1.1 and 1.0.0 were not run for it. `grasm run` was
right, and so is the Grasm toolchain. [E-CONST] holds it.

**A field of a constant that is a struct is refused natively -- *open, S3, the
Rust command*.**

```
type P = { name: str, v: i64 }

let ORIGIN = P{ name: "origin", v: 0 }

fn main() {
    print("{ORIGIN.name}")
}
```

prints "origin" under `grasm run`, and the native build says it "does not yet
support field access on non-structs", in 1.1.0 and now; not where the program
keeps `P` in a box for another reason. `let o = ORIGIN` and `o.name` build. The
Grasm toolchain builds both.

**`+=` on a text in a struct is refused natively -- *open, S3, the
Rust command*.**

```
type H = { s: str, k: i64 }

fn main() {
    var h = H{ s: "a", k: 1 }
    h.s += "{h.k}"
    print(h.s)
}
```

prints "a1" under `grasm run`, and the native build says it does not yet support
"a compound assignment to a boxed field of a value", in 1.1.0 and now, where it
keeps the struct as its words. `h.s = h.s + "{h.k}"` builds. Found on
2026-12-26 by fuzz_writes. The Grasm toolchain builds it.

**A method named `get` or `set` is refused with a text built just before --
*open, S3, the Rust command*.**

```
type Box = { t: str }

fn get(b: Box, k: str) -> str {
    b.t + k
}

fn main() {
    let b = Box{ t: "-" }
    for i in 0..2 {
        let k = "key {i}"
        print(b.get(k))
    }
}
```

prints "-key 0" and "-key 1" under `grasm run`, and the native build says it does
not yet support "the name `k`", in 1.1.0 and now. A text that is only ever a
map's key is looked up piece by piece and never made, and which calls take a
key is told by the method's name alone. Written `get(b, k)`, or with another
name, it builds. The Grasm toolchain builds it.

**`(b.f)(5)` is a call of the function `f`, not of the field -- *open, S4, both
toolchains*.**

```
type B = { f: fn(i64) -> i64, k: i64 }

fn f(b: B, n: i64) -> i64 {
    b.k + n
}

fn main() {
    let b = B{ f: |n| n * 100, k: 1 }
    print("{(b.f)(5)} {b.f(5)}")
    let g = b.f
    print("{g(5)}")
}
```

prints `6 6` and `500`, under `grasm run` and natively, in 1.1.0 too. It is what
[T-FIELD-CALL] says, a function of the name wins, and `let g = b.f` is the way to
the field. Whether brackets should mean the field is a question for the
language: another answer would change what programs do that run today.

**An index below zero counts from the end -- *closed 2026-12-26 for 1.1.2 in
the Rust command and its runtime, was S1, natively and under `grasm run`*.**

```
fn below(k: i64) -> i64 {
    k - 3
}

fn main() {
    var v = [[1], [2]]
    v[below(2)].push(5)
    print("{v}")
}
```

has to stop with "index -1 out of bounds (len 2)", as a native build does;
`grasm run` of the published 1.1.0 prints `[[1], [2, 5]]`, and so with every
method that changes its receiver. In a native build an element lent `inout` at
-1 was the last one: the function ran on it, and the program stopped only when
the element was written back, or never, if the function had called `exit`.
Every other write under `grasm run` stopped with other words, "negative index
-1", and before the value on the right had run, so that what it prints was
lost. An index has one meaning and one message now, read or written, and is
looked up when the write or the call is made. The same walk had three more
faults, under `grasm run` alone and all shown in 1.1.0. A method on a place
behind a `ref` in a list, `rs[0].g[next(n)].push(next(n))`, ran its index and
its argument twice; so did a function of the program with the name of such a
method, `us[next(n)].set(next(n))`; and `put(v[far()], 5)` ran `far` twice where
the index it gives is outside the list.
1.1.1 and 1.0.0 were not run for it. The Grasm toolchain had the words, the
order and the element lent natively, and is mended with it. `panictest` holds
eleven ways to write, at -1, -3 and past the end.

**What a function writes to its `inout` parameter is lost where the function is
called as a value -- *closed 2026-12-26 for 1.1.2, was S1, `grasm run` of both
toolchains*.**

```
fn cut(inout b: bytes) -> i64 {
    b = "z".to_bytes()
    1
}

fn main() {
    var b = "abcdef".to_bytes()
    let g = cut
    print("{g(b)} {b.len()}")
}
```

printed `1 6` under `grasm run`, in the published 1.1.0 too, where `cut(b)` gives
`1 1`; no native build took it. The type of `g` is `fn(bytes) -> i64`, which has
no way to say `inout`, so nobody lent `cut` the variable. Both checkers refuse
such a function wherever it is named and not called ([T-FN-VALUE-INOUT]): in a
`let`, a field, a list, an argument such as `xs.map(cut)`, a branch, a result, a
constant, a handler, and by `lib.cut`. 1.1.1 and 1.0.0 were not run for it. No
program of this repository and none of its packages did it.

**A task that lends a variable from outside it `inout` loses the write --
*closed 2026-12-26 for 1.1.2, was S1, both checkers*.**

```
fn add(inout n: i64, k: i64) {
    n += k
}

fn main() {
    var x = 1
    concurrent {
        go { add(x, 5) }
    }
    print(x)
}
```

printed 1 under `grasm run` and built, in the published 1.1.0 too. A task has
its surroundings by value and may not write a binding outside it
([E-CONCURRENT]); `x += 5` and `xs.push(5)` there were refused, and a call that
writes was not: `add(x, 5)`, `x.add(5)`, an actor's method with an `inout`
parameter, and the same with `x[0]` or `x.f`. They are refused in the same
words. A `var` of the task's own may be lent, and so may one from outside a
`parallel` block. `scripts/writetable.py` holds 53 kinds of name to 48 ways of
writing, by the refusal and by what the program then prints; it found this.

**A constant changed in place, and a function lent `inout`, are accepted --
*closed 2026-12-26 for 1.1.2, was S2, both checkers*.**

```
let C = [1]

fn main() {
    C.push(4)
    print(C)
}
```

passed `grasm check`, in the published 1.1.0 too. `grasm run` then stopped
with "no method `push` on `[1]`", while the Grasm command's `run` printed
`[1]`, the write lost; a native build refused it under both. So with every
method that changes its receiver, with an element or a field of a constant,
with `lib.C`, and with `add(C, 3)` where `add` takes its parameter `inout`;
only `C[0] = 4` was refused. [T-LET-IMMUTABLE] and [T-INOUT-MUTABLE] rule all
of them out, and both checkers refuse them in the words the assignment has:
"cannot mutate `C` -- it is a constant". The same way in, a name looked up
among the variables and not found, let `grow(same)` through, a declared
function given to an `inout` parameter, and a variant given to one: a panic
under the Rust command's `run`, a lost write under the other's. They are
refused too. 1.1.1 and 1.0.0 were not run for it. No program of this
repository and none of its packages did it.

## Found on 2026-12-24 and 2026-12-25 in what a native build keeps by a name

The Rust command's native build keeps things about a variable, by the
variable's name: over a loop, that an index stays inside a buffer, where a
list's elements are, the open buffer of a list or a string being filled; over
a block, a list's element read in place, a map's key left in the buffer it was
written into; over the program, the handler a name stands for. Each was
decided by a scan of its own, and what the scan did not know -- a kind of
syntax, a header, an `inout` argument, an inner variable of the same name -- it
passed over in silence. The first was found by the review that found
`v[f(v)]`; the others by reading every such scan, and by `scripts/fuzz_held.py`,
which is a gate now. All eight are the Rust command's native builds only: `grasm
run` keeps nothing, and the Grasm toolchain had each right. Each program
below was run with the published 1.1.0 arm64 macOS binary, which has all
eight. 1.1.1 is Linux only and was not run; its scans are the same text. 1.0.0
was not run natively. By its source it checks every index, compiles no function
into its caller and reads no element in place, so the first, fourth, fifth and
eighth are not in it; it has the seventh, and a scan like the second's that
also skips a tuple `let`. How it is mended is in docs/self-hosting.md §6.42.

**A loop reads and writes outside a buffer -- *closed 2026-12-25 for 1.1.2,
was S1, the Rust command's native builds only*.**

```
fn grow(inout n: i64) {
    n = 64
}

fn main() {
    let b = "abcd".to_bytes()
    var n = 4
    var i = 0
    var sum = 0
    while i < n {
        sum += b.at(i)
        if i == 0 {
            grow(n)
        }
        i += 1
    }
    print("{i} {sum}")
}
```

must stop with "index 4 out of bounds (len 4)", and printed `64` and a sum of
the 60 bytes after the buffer. The bound of a loop over `bytes` is checked once,
before it, when the loop only steps its index; `grow(n)` was not seen to change
the bound. Nor was a change of the index or the buffer by an `inout` argument,
in a guard, in the loop's own condition, or a read after the step:
`i = i + 1` ahead of `b.at(i)` reads one byte past the end. A `for` over a
list had the same through an inner variable of the loop variable's name, and
wrote there too:

```
fn main() {
    var v = [1, 2, 3, 4]
    for i in 0..4 {
        let i = i + 4
        v[i] = 77
    }
    print("{v}")
}
```

wrote `77` four times past the end of the list, printed `[1, 2, 3, 4]` and
exited 0. [E-INDEX-OOB]'s panic is there again; `panictest` holds five of these
programs.

**What holds a list sees a loop's later writes to it -- *closed 2026-12-25 for
1.1.2, was S1, the Rust command's native builds only*.**

```
fn main() {
    var v = [1, 2, 3]
    var kept: Map[str, [i64]] = {}
    for i in 0..3 {
        kept = {"a": v}
        v[i] = 9
    }
    print("{kept} {v}")
}
```

prints `{a: [9, 9, 3]} [9, 9, 9]`, and printed `{a: [9, 9, 9]}` first. A
loop that only indexes a list keeps the address of its elements; the map
literal was not seen. The same with a closure, a struct literal, a tuple `let`,
a guard, a range or an `unsafe` block that names the list, and with an inner
variable of its name; and where what was not seen replaced the list,
`let (a, b) = (swap(v), 1)` with `swap` taking `v` `inout`, the loop went on
writing to the freed one and crashed. A list of structs held by another variable went without
any of them: `let was = v` and then `v[i] = P{ .. }` in a loop changed `was`.
[E-VALUE-SEMANTICS] holds them.

**A list or a string being filled is read as it was before the loop --
*closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds only*.**

```
fn main() {
    var v = [5]
    var seen = 0
    for i in 0..3 {
        v.push(i)
        seen = seen * 10 + (0..v.len()).len()
    }
    print("{seen}")
}
```

prints `234`, and printed `111`. The same for a string that a loop appends to,
and for a read in a guard, an `unsafe` block or the loop's own condition; and a
small function put in its caller's place whose own `s` is the name of the
string the caller's loop appends to changed that one.

**A function answers with its caller's variable for a constant -- *closed
2026-12-25 for 1.1.2, was S1, the Rust command's native builds only*.**

```
let limit = 1

fn f(x: i64) -> i64 {
    x + limit
}

fn main() {
    let limit = 100
    print("{f(1)} {limit}")
}
```

prints `2 100`, and printed `101 100`: a small function's body is compiled where
it is called, and `limit` there was the caller's. [E-CONST] holds it.

**An element read in place is read after its list is freed -- *closed
2026-12-25 for 1.1.2, was S1, the Rust command's native builds only*.**

```
type Item = { name: str, n: i64 }

fn gone(items: [Item]) -> i64 {
    items.len()
}

fn named(k: i64) -> [Item] {
    [Item{ name: "item number {k}", n: k }]
}

fn last(k: i64) -> [i64] {
    let items = named(k)
    let e = items[0]
    [gone(items), e.n, e.name.len()]
}

fn main() {
    print("{last(3)}")
}
```

prints `[1, 3, 13]`, and printed `[1, 0, 0]` or whatever the freed memory held.
`last` is compiled into its caller, which hands `items` on for good to `gone`,
while `e` was still a pointer into it. An element is read in place now only from a
list that the function never binds again and that nothing takes.

**In a generic function, a value has the type of an outer variable of its
name -- *closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds
only*.**

```
fn told[T](x: T, k: i64) -> str {
    let n = k
    var s = "a"
    for i in 0..2 {
        let n = x
        s = s + "{n},"
    }
    s + "{n}"
}

fn main() {
    print("{told("q", 1)}")
}
```

prints `aq,q,1`, and printed `a1`. The checker leaves no types in a generic
body, and the native build asks for a value's type itself, there before the
inner `n` is bound. A list literal around a block or a `match` that binds such a name got
elements of the wrong type, and printed bits or stopped. [T-GENERIC-FN] holds
it.

**A name bound to a handler stands for another function's -- *closed
2026-12-25 for 1.1.2, was S1, the Rust command's native builds only*.**

```
effect Cfg {
    fn value() -> i64
}

fn ask(h: CfgHandler) -> i64 {
    var got = 0
    with Cfg handled_by h {
        got = Cfg.value()
    }
    got
}

fn first() -> i64 {
    let h = CfgHandler{ value: || 1 }
    ask(h)
}

fn second() -> i64 {
    let h = CfgHandler{ value: || 2 }
    ask(h)
}

fn main() {
    print("{first()} {second()}")
}
```

prints `1 2`, and printed `2 2`: a handler literal bound by `let` was found by
that name over the whole program, so the last one written answered for all, in other
modules too, and for a parameter or an inner variable of the name; some such
programs crashed. A name that the handler captured was looked up again where the handler
was used, and found an inner variable, or a closure's parameter.
[E-HANDLER-SCOPE] holds it.

**A map's key is another variable of its name -- *closed 2026-12-25 for
1.1.2, was S1, the Rust command's native builds only*.**

```
fn main() {
    let m = {"a0": 1, "a1": 2, "q": 500}
    for i in 0..2 {
        let w = "a{i}"
        let x = m.get(w) ?? 0
        let y = match Some("q") {
            Some(w) -> m.get(w) ?? 0
            None -> 0
        }
        print("{x} {y}")
    }
}
```

prints `1 500` and `2 500`, and printed `1 1` and `2 2`: a text that is only a
map's key stays in the buffer it was written into, and was found there by its
name, for a pattern's `w`, a closure's, or that of a function compiled in its
caller's place. A `set` changed the wrong entry. [G-PAT-BIND] holds it.

**Ten more, found on 2026-12-25 by asking of every table whether two things
can meet in it.** The mend of the eight above left the question where else a
word stands for a thing. So every table of `crates/grasm_native` whose key is
a word was read, and what the checker decides late was read with it. Now each
variable of a program has a name of its own before that build reads it
(docs/self-hosting.md §6.42). All were S1, and all are in the published 1.1.0,
where each program was run. Where an entry says so, the Grasm toolchain had
it too.

**A closure whose body waits means a later variable of a name it uses --
*closed 2026-12-25, for 1.1.2 and in the Grasm toolchain, was S1*.**

```
type A = { n: i64, s: str }
type B = { s: str, n: i64 }

fn main() {
    let v = A{ n: 3, s: "p" }
    let f = |k| "{v.n} {v.s} {k}"
    let v = B{ s: "q", n: 4 }
    print("{f(1)} {v.n}")
}
```

prints `3 p 1 4`, and printed `4 p 1 4`. A closure bound to a name with no types of
its own is checked when a call has given them, and it was checked with the
names of that moment: `v.n` was looked up in the second `v`'s type, and read at
its place in the first. The Grasm toolchain's `grasm run` printed `p 3 1 4` and
its native build crashed. The body now sees what was bound where it is
written; whether a name had been given away with `own` goes by that place too,
and so does being inside an `unsafe` block, which a body written outside one
could pass. [E-CLOSURE-CAPTURE] holds it.

**A closure handed to a parallel operation by its name is taken for another
closure of that name -- *closed 2026-12-25, for 1.1.2 and in the Grasm
toolchain, was S1*.** A parallel operation handed a bare name looks up the closure
that a `let` bound to it, to see that it reaches no `ref` from outside
([T-PAR-MAP-PURE]). The table was keyed by the name alone, and never emptied
between blocks, functions or modules. So the answer could be another
closure's:

```
type N = { v: i64 }

fn main() {
    let r = ref(N{ v: 0 })
    var xs: [i64] = []
    for i in 0..200000 {
        xs.push(1)
    }
    let f = |x| {
        r.v = r.v + x
        x
    }
    if true {
        let f = |x| x + 1
        print(f(1))
    }
    print(xs.par_map(f).len())
    print(r.v)
}
```

is refused now, "`f` reaches a `ref` from outside itself, so it cannot run in
parallel". It was accepted, by the inner `f`'s leave, and built natively two
threads wrote one struct without a lock: the published 1.1.0 stopped with
"internal error: entered unreachable code", or crashed, and the Grasm
toolchain's build printed a sum that was short, or stopped. The other way
round a valid program was refused: a parameter `g` handed to `par_map` in a
function declared after one that binds such a `g`. Both checkers now keep the
closure with the variable. It stood below as an S3,
*Found on 2026-11-26*. [T-PAR-MAP-PURE] is the rule.

**The last arms of a `match` to be checked do not see their pattern --
*closed 2026-12-25, for 1.1.2 and in the Grasm toolchain, was S1*.**

```
fn main() {
    let k = "outer"
    let o: Option[i64] = Some(4)
    let q = match o {
        Some(k) -> {k: 1}
        None -> {"none": 7}
    }
    print(q)
    print(q.get("outer") ?? 0)
    for (a, b) in q.entries() {
        print("{a.len()} {b}")
    }
}
```

is refused now, "expected `i64`, found `str`" at `"none"`. It was accepted, and
then printed `{4: 1}` and panicked; the Grasm toolchain's build crashed. An arm that is a literal, a
map's among them, waits until the others have given a type, and a map's key can
be any expression: it was checked when the pattern's names were gone. With no
outer `k` a right program was refused, "unknown name `k`"; and a value that
such an arm gave away with `own` could be used after the `match`. The arm is
checked at the same moment as before, with its pattern's names and its moves.
[G-PAT-BIND] holds it.

**A type with `_` in its name is laid out wrong -- *closed 2026-12-25 for
1.1.2, was S1, the Rust command's native builds*.**

```
type My_point = { x: i64 }

fn main() {
    let of = {"k": My_point{ x: 5 }}
    print("{of}")
}
```

prints `{k: My_point{x: 5}}`, and crashed. The checker writes a type it does
not know as `_`, and asked whether one is known by looking for that letter in
its text, so a list, a map or a tuple of a `My_point` was unknown to the
backend, which kept the struct as a value where a pointer belongs. Both checkers also refused
right programs for it, `Some(My_point{ x: 6 })` as "leaves a type parameter
undetermined". [T-GENERIC-TYPE] holds it.

**A handler written in a generic function has the types of another call --
*closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds
only*.**

```
effect Say {
    fn say() -> str
}

fn told[T](x: T) -> str {
    var got = ""
    with Say handled_by SayHandler{ say: || "{x}" } {
        got = Say.say()
    }
    got
}

fn main() {
    print("{told(7)} {told("s")}")
}
```

prints `7 s`, and printed `7 4308394384`: the handler's operations were compiled
once, for the types of one use. [T-GENERIC-FN] holds it.

**In a generic function, a type of the program called `T` is the parameter --
*closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds
only*.** Where `fn show[T](x: T)` uses a closure with a `let y: T = x` and the
program has a `type T`, a right program stopped with a panic; through an alias, a constant
or a small function it was refused. [T-GENERIC-FN] holds it.

**A range's `map` inside another's fills the outer list -- *closed 2026-12-25
for 1.1.2, was S1, the Rust command's native builds only*.**

```
fn main() {
    print("{(0..4).map(|x| x + (0..3).map(|y| y + x).len())}")
}
```

prints `[3, 4, 5, 6]`, and printed sixteen numbers: the list that the build
makes for itself had one name for all. [L-LIB-RANGE-OPS] holds it.

**A generic function named `e` or `pi` answers with the constant -- *closed
2026-12-25 for 1.1.2, was S1, the Rust command's native builds only*.**

```
fn e[T](x: T) -> str {
    "own {x}"
}

fn main() {
    print("{e(1)}")
}
```

prints `own 1`, and printed `2.718281828459045`. [T-GENERIC-FN] holds it.

And two in the Rust command's native builds that are not about a name:

**A recursion by method runs off the stack -- *closed 2026-12-25 for 1.1.2,
was S1, the Rust command's native builds only*.**

```
fn down(n: i64) -> i64 {
    if n == 0 { 0 } else { 1 + (n - 1).down() }
}

fn main() {
    print("{down(100000000)}")
}
```

stops with "stack overflow: recursion too deep" ([E-RECURSION-DEPTH]), and
ended in SIGSEGV with no message. Only a function that can reach itself checks
the stack, and a call by method, through an interface, or of another module
that calls back through a bound was not seen as a call. `depthtest` has nine kinds.

**An emptied list of lists stops at the next `push` -- *closed 2026-12-25 for
1.1.2, was S1, the Rust command's native builds only*.**

```
fn main() {
    var rows = [[1, 2]]
    rows = []
    rows.push([3])
    print("{rows}")
}
```

prints `[[3]]`, and panicked "scalar list element of the wrong type": the empty
list was made for numbers. [T-EMPTY-LIT] holds it.

**Refused by the Rust command's native build, and right now** (S3): a generic
function used at two sets of types that its symbol wrote alike, `((1, "p"),
(2.5, true, 7), 8)` and `((1, "p", (2.5, true)), 7, 8)`; the functions `c` of
module `a_b` and `b_c` of module `a` in one program; a list of structs written
as an argument of a generic function; a struct handed to a function whose name
is generic in another module; the program's own `words(inout ..)` called on a field; a type
called `T0`; and `x.f()` for a generic `f` of the program.

**A map literal's keys are checked before its values -- *open, S3, both
checkers*.** They run in the order they are written, a key and its value and then the next:

```
linear type Tx = { id: i64 }

fn open(id: i64) -> Tx {
    Tx{ id: id }
}

fn look(t: Tx) -> i64 {
    t.id
}

fn commit(own t: Tx) -> i64 {
    print("committed {t.id}")
    t.id
}

fn main() {
    let t = open(1)
    print({1: commit(t), look(t): 3})
}
```

is accepted, and reads `t` after it was given away. Nothing can be given away twice: `{1: commit(t), commit(t) +
5: 3}` is refused; and no program was found in which it reads freed memory.
`scripts/fuzz_names.py` does not write a map literal with an `own` argument in
a key or a value for this reason.

**Refused, not wrong, and still open** (S3, found by the same programs):

- both checkers refuse `let h = |x| "{x}"`, `var out = h("q")`,
  `out = out + h("r")`: "this closure produces `str` but `i64` is expected
  here". `var out: str = h("q")` is accepted;
- both checkers refuse a closure that fails inside a range,
  `(0..xs.map(|x| try half(x)).sum()).len()`: "`try` used in a function that
  declares no error type", in a function that declares one. Bound by a `let`
  ahead of the range it is accepted;
- the Rust command's native build refuses a call by a constant's name,
  `F(1)` with `let F: fn(i64) -> i64 = |x| x + 1`: "native backend does not yet
  support the function `F` here". 1.1.0 refuses it in the same words. Held in a
  list, a map or a struct of the constant it is accepted, `FS[0](1)`;
- the Rust command's native build refuses a closure with parameters called
  where it is written, in a generic function, with an argument of that
  function's type parameter, `(|z| "<{z}>")(zz)`; a `var` bound to a handler
  literal and assigned; and a handler that captured a variable, used by its
  name inside a closure, which could answer with another variable before;
- the Rust command's native build refuses, in a generic function, a closure
  called with a variable that an inner block binds to a value of the type
  parameter: "a closure with parameters whose types nothing here fixes".
  1.1.0 refuses it in the same words. `x(zz)` in that block is accepted, and so
  are the `let` and the call outside it. `scripts/fuzz_names.py` expects this
  refusal, by its words and by the number of its programs.

```
fn g[T](zz: T) -> i64 {
    let x = |z| "<{z}>"
    var acc = 0
    if acc == 0 {
        let k = zz
        acc = x(k).len()
    }
    acc
}

fn main() {
    print("{g([8])}")
}
```

## Found on 2026-12-26 by asking what a map's key can be

**A map takes a key of a type that is no key -- *closed 2026-12-26 for 1.1.2,
was S2 (this page said S3, and only a struct inside a tuple), both checkers*.**

```
fn main() {
    let m = {2.5: 1}
    print(m.len())
}
```

is refused now, "map keys must be an integer type, `str`, `bool` or a tuple of
those, not `f64`". The published 1.1.0 accepted it, and it stopped with
"invalid map key `2.5`". [T-MAP-KEY] is a stable clause and makes such a key a
compile error. The checkers asked it of a written `Map[K, V]`, of `set` and
`get`, and of what a generic function's signature says at a call. They did not
ask it of a map literal, for a list, a struct, a sum, an option or a `ref` as
much as a float, alone or in a tuple; of `has` and `delete`; of a literal in a
generic function's body ([T-MAP-KEY-GENERIC]); or of a generic function used
as a value, `[1.5].map(tally)`. And a type not known yet where a key stands
was taken for a key, and never looked at again when it was.

All of these ask now, and a key whose type is not known in full is asked again
once every body is checked, before a generic function's demands go to its
callers. In `P[f64]`, for a `type P[K] = { m: Map[K, i64] }`, the type itself is
still accepted; nothing can be put into its map or looked up in it. A key of
such a type stopped every program that got to it, so none that worked is
refused, but one that never got there is: a literal in a branch not taken.

**A generic function used as a value passes [T-PAR-MAP-PURE]'s question for
its elements -- *open, S3 (the clause is `experimental`), both checkers*.**
`[[r]].map(all)`, where `all` runs `par_map` over a list of `ref`s, is accepted,
and `all([r])` is refused. It is safe since 2026-12-26: the Grasm toolchain's
build runs such a `par_map` in order on one thread (below), and the Rust
command's native build takes no generic function as a value at all ("does not
yet support the name").

**A native build names a part of a map's key only -- *closed 2026-12-26 for
1.1.2, was S1, the Rust runtime, 1.1.1 by its source; 1.1.0 is right*.** For
the key `(1, 2.5)`, which is none, a native build stopped with "invalid map key
`2.5`" where `grasm run` says "invalid map key `(1, 2.5)`", against
[E-PANIC-TRACE]. It says the whole key now. With the entry above mended no
program is known that reaches the message.

## Found on 2026-12-25 by asking what two tasks can share

**Two tasks write one `ref` from two threads -- *closed 2026-12-26 for 1.1.2,
was S1, the Rust command's native builds*.**

```
type N = { v: i64 }

fn many(r: ref N) -> i64 {
    for i in 0..100000 {
        r.v = r.v + 1
    }
    1
}

fn main() {
    let r = ref(N{ v: 0 })
    var a = 0
    var b = 0
    parallel {
        spawn { a = many(r) }
        spawn { b = many(r) }
    }
    print("{a + b} {r.v}")
}
```

prints `2 200000`. The published 1.1.0 built it to print `2 120117`, `2 137188`
and the like, another number each run, or to stop with "internal error:
entered unreachable code"; 1.1.1 has the same lines and was not run, and 1.0.0
runs all tasks in order. A build runs a `parallel` block's tasks on several
cores where the checker proves that nothing could tell ([E-NOT-PARALLEL]):
each task is `v = e`, and `e` calls only functions whose effect row is empty.
A write through a `ref` is no effect, so the row of `many` does not say that it
makes one. The tasks are now proved independent only if the type of every
name they read is known, reaches no `ref`, holds no function -- what a
function captured is not in its type -- and has no type parameter in it. All
others run in order, as every `parallel` block whose tasks are not proved
does. No program is refused. No other memory is within reach of two tasks:
what a function with an empty row can call was gone through, and files, the
clock, the environment, the network, C functions, raw memory, `thread_local`
cells and sending on, receiving from and closing a channel each perform an
effect, a constant cannot hold a `ref`, and an actor's handle reaches one.
`grasm run` was right, and so were the Grasm
toolchain's builds, which run every task in order; its checker made the same
wrong finding. [E-NOT-PARALLEL] holds a parameter, a struct, a function value
and a type parameter.

**The program ended by the wrong task or element -- *closed 2026-12-26 for
1.1.2 in the Rust runtime and in the Grasm one, was S1, native builds: tasks of
a `parallel` block with the Rust command, `par_map` and `par_filter` with
both*.** `panic` and
`exit` perform no effect, so elements and tasks that may call them run on
several cores, and the one that got there first ended the program:

```
fn work(k: i64) -> i64 {
    var s = 0
    for i in 0..k * 1000000 {
        s = (s * 31 + i) % 1000003
    }
    if k == 40 { exit(3) }
    if k == 1 { exit(4) }
    s
}

fn main() {
    print([20, 40, 1, 20, 1, 20, 1, 20].par_map(|k| work(k)).len())
}
```

exits 3 by `grasm run`, where 40 comes before 1, and exited 4 built, by 1.1.0
and by the Grasm toolchain, three times of three each. With `panic` in the
place of `exit` the later element's message was printed. Two tasks
`a = slow()` and `b = quick()` did the same with the Rust command's build,
against [E-TASK-PANIC]: tasks after a panicking one do not run. And where a
later element never returned, a program that ends in order could hang, since
the work was handed out from the last element to the first.

A worker that is about to end the program, by `panic`, by `exit` or by an
error of the runtime's own, waits now until everything before it is done, and
only then writes anything: if something earlier ends the program meanwhile,
that is its ending. Work is handed out from the first element to the last, so
the earliest one not done is always with a worker that waits for nobody, or
free for one that does not wait. A call that ends normally pays for one flag
in each piece of the work, and `parmap` and `parwords` run as before.
`net_workers` is left out: its first worker may serve until the program ends,
and a later one's panic would never be seen; [L-LIB-NET-WORKERS] leaves the
order of its workers open. `scripts/fixtures/par/end` holds sixteen programs,
of which fourteen ended otherwise before, and [E-TASK-PANIC] is one more.

**A `par_map` whose function reaches a `ref` from outside runs on several
cores -- *closed 2026-12-26 for 1.1.2 in the Rust command and its runtime, was
S1, native builds with both commands*.**

```
type N = { v: i64 }

fn on_each(f: fn(i64) -> i64) -> i64 {
    var xs: [i64] = []
    for i in 0..300 {
        xs.push(i)
    }
    xs.par_map(f).sum()
}

fn main() {
    let r = ref(N{ v: 0 })
    let f = |x| {
        for i in 0..1000 {
            r.v = r.v + 1
        }
        x
    }
    let g = |x| f(x)
    print(on_each(g))
    print(r.v)
}
```

prints `44850` and `300000`. The published 1.1.0 built it to print another
second number each run, or to stop with an internal error. The checker refuses
a function that reaches a `ref` where it can see that one does
([T-PAR-MAP-PURE]), but a function value's type does not say what the function
captured. Through a parameter, a closure captured by a closure, a struct's
field, a list, a tuple, an option, a map, a handler or a type parameter it let
the call through, and `par_filter` and `net_workers` took such a function too.
1.1.1 and 1.0.0 were not run.

A closure in a native build now carries which of what it captured may reach a
`ref`, by type, and before a `par_map` or `par_filter` the program looks
through those: if one is there, the call runs in order on the calling thread,
as `grasm run` runs it. Values whose type rules a `ref` out are not looked at,
nor is a list or a map past its first element where that rules it out for all,
so what looking costs does not grow with them. It does grow with options,
tuples, maps and variants of a type that may hold a function: after 4,194,304
of them the program stops looking and runs the call in order. `net_workers`
with more than one worker panics instead, under `grasm run` too, since its
first worker may serve until the program ends; there the looking has no limit.
`scripts/fixtures/par/ref` holds the programs, and says of each whether it may
start a thread. [T-PAR-MAP-PURE] and [L-LIB-NET-WORKERS] have the rule. In the
Grasm toolchain: mended in `compiler/mir` and `compiler/rt`
(docs/self-hosting.md §6.75).

**`par_map` with a function read from a field or a list is refused -- *open,
S3, the Rust command's native builds only*.** `xs.par_map(h.f)` and
`xs.par_map(fs[0])` stop the build with "native backend does not yet support
par_map with a closure bound to a name", in the published 1.1.0 and now.
`grasm run` and the Grasm toolchain's build take both. `let f = h.f` before
the call, and `xs.par_map(f)`, builds.

**`map` and the like with a call that gives the function are refused -- *open, S3, the
Rust command's native builds only; closed at the cutover*.** `xs.map(give())`, with `fn
give() -> fn(i64) -> i64`, stops the build with "native backend does not yet support map/filter with a
non-literal closure", in the published 1.1.0 and now; so do `filter`, `fold`,
`par_map` and `par_filter`, each in its own words. `grasm run` and the Grasm toolchain's build
take all five. `let g = give()` before the call, and `xs.map(g)`, builds. The gate
`rowtable` holds the Rust command to this refusal for `map`, and the Grasm one to building it.

**A generic function used at a type only inside a closure does not link --
*open, S3, the Rust command's native builds only*.**

```
fn worked[T](x: T) -> i64 {
    "{x}".len()
}

fn main() {
    print([1, 2].par_map(|k| k + worked("abc")))
}
```

stops with "Undefined symbols" for `worked` at `str`, and so does a plain
`let f = |k| k + worked("abc")`, in the published 1.1.0 and now. `grasm run`
and the Grasm toolchain's build print `[4, 5]`. The backend empties its list
of the generic functions still to be compiled before it compiles the closures,
which add to it. A call of `worked` at the same type outside any closure makes
it link.

## Found on 2026-12-25 by fuzz_borrows' grid

**A native build's `contains` and `assert_eq` hold two equal ranges unequal --
*closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds
only*.**

```
fn main() {
    let rs = [0..1, 0..3]
    print("{rs.contains(0..3)} {(0..3) == (0..3)}")
}
```

prints `true true` by `grasm run` and by the Grasm toolchain's native build, and
printed `false true` by the Rust command's: `==` compares two ranges by their
bounds and `contains`, in the Rust runtime, did not. The same comparison
(`val_eq` in `crates/grasm_rt/src/lib.rs`, which had no arm for a range, where
the `==` a program writes goes through `val_eq_step`, which has one) is
`assert_eq`'s, so `assert_eq(0..3, 0..3)` stopped a native program with
"assertion failed: `0..3` != `0..3`". It was reached inside another value too:
with a range in an option, a tuple, a record, a variant, a map's value or a
list of lists, `contains` said `false` and `assert_eq` panicked, each tried
with the published 1.1.0 macOS arm64 binary (2026-12-25). `val_eq` has the arm
now, and [E-EQ-STRUCTURAL] holds each of these; `difftest` fails on it with the
arm taken out.

## Found on 2026-12-24 by fuzz_front on CI

**The lexer panics on an unfinished `\u{...}` whose sixth byte falls inside a
character -- *closed 2026-12-25 for 1.1.2, was S1, the Rust command
only*.** `"\u{12ok皐"` aborts `grasm
check`, `grasm tokens` and every other command with `panicked at
crates/grasm_syntax/src/lexer.rs:718:37: start byte index 36 is not a char
boundary` (exit 134), in every published release from 1.0.0 as well, whose
lexer reads the same. `lex_string` reads the escape for at most six bytes,
which can end inside a character of two bytes or more; the error token ends
there, and the next one starts on a continuation byte that `lex_operator`
slices as the start of a character. It is the sibling of `"\é"` (closed
2026-10-27). The Grasm lexer stops at the same byte, works on bytes, and
gives the error meant: "unterminated `\u{...}` escape". Both lexers now take
the rest of that character, so that they still name the same place.
`fuzz_front`'s program 34 of its fixed seed is one on b6cdf72f and was not on
c08d3cf6: the files added between them moved its choices. The gate's list of
known panics is empty again.

## Found on 2026-12-24 by an independent review

**An index that replaces the list it indexes reads the list it replaced --
*closed 2026-12-25 for 1.1.2, was S1, the Rust command's native builds
only*.**

```
fn zap(inout b: [i64], k: i64) -> i64 {
    b = [k, 77, 78]
    1
}

fn f() -> i64 {
    var v = [6, 7]
    v[zap(v, 4)]
}

fn main() {
    print("{f()}")
}
```

`grasm run` of both commands and the Grasm toolchain's native build print 7:
subexpressions evaluate left to right ([E-ORDER-LTR]), so `v` is read before
the index changes it. The Rust command's native build printed 2 here, five
runs of five, and 3 in the reviewer's. A block that assigns `v`, as the index, and a list of
lists do the same. Where such a read is in a loop, and
in the reviewer's second program,

```
    let x = v[zap(v, 4)]
    let y = v[(v.get([4, zap(v, 9)].len()) ?? 4) % v.len()]
```

the answer changes from run to run (`y` is 4; it printed 4643 four times and
8526004639989379674 once). So it most likely reads memory already freed. That
is an inference, from the runs and the source below, not from a trace.

In 1.0.0, 1.1.0 and 1.1.1 too, by their tagged source, which has the same
lines; the published 1.1.0 macOS arm64 binary was run and prints 2. The place is the `Expr::Index` arm of
`eval_expr` in `crates/grasm_native/src/lib.rs`: indexing a plain local
borrows it, taking the variable's pointer with no reference of its own, and
then computes the index. An index that assigned the variable released the list
there, and the read went on with the old pointer; one that wrote an element
wrote it into the list about to be read. Of a string or a record it printed
freed memory or crashed (the published 1.1.0, 2026-12-25). Nothing else probed
had it: a field's list, `get` and `contains` on a variable, a list something
else holds too, an assignment or `+=` to such an element, and an index that
only pushes were right.

The list is now read with a reference of its own where the index may change
it, and held across the index as a binary operator's left side is
(`hold_operand`), so that an index that leaves the function releases it. Where
it may not (`keeps_list`: every part of the index that names the list is a
plain read or its own `len()`) it is borrowed as before, and `v[k]` and
`v[v.len() - 1 - k]` compile to the same instructions as they did. An index
that hands the list to a function which only reads it, `v[at(v, k)]`, does pay
for the reference: about 6.5 ns a read on an M1 Pro, 0.76 s before and 2.07 s
now for 200 million. [E-ORDER-LTR] holds four such reads; `difftest` fails on
it with the fix taken out.

## Found on 2026-12-23 by fuzz_s3 against the Rust reference kit

**A native build loses the sign of a NaN where two negated floats are
multiplied -- *closed 2026-12-25 for 1.1.2, was S1 by release-scope.md's
definition, the Rust command's native builds only*.** Cranelift's optimiser rewrites `(-x) * (-y)` to
`x * y` (`opts/arithmetic.isle`, in the 0.116.1 this tree locks), which is
the same number for every number but not the same NaN: the product of a
negative NaN is a negative NaN, and after the rewrite a positive one.

```
fn finf() -> f64 { "inf".parse_float() ?? 1.0 }

fn main() {
    let n = -(finf() - finf())
    var xs = [5.0, n * n, 1.0]
    xs.sort()
    print("{(n * n).to_bits()} {xs}")
}
```

`grasm run` and the stage-2 command's native build print
`-2251799813685248 [NaN, 1.0, 5.0]`; the Rust command's native build prints
`9221120237041090560 [1.0, 5.0, NaN]`. IEEE-754 leaves the sign of a
product's NaN open ([E-ARITH-FLOAT] says no more), so neither answer is
wrong alone; the two engines disagreeing is, since `to_bits`, `cmp` and
`sort` show the sign ([L-LIB-SORT-NAN] puts `-NaN` first and `NaN` last).
Only a NaN is affected, and only where both factors are negations in one
function; every other product is the same bits.

Found by running fuzz_s3 with the kit's `grasm` as `GRASM` and the stage-2
`s3` as `S3=`: 198 of 200 programs alike, and both others are this. In the
stage-2 way fuzz_s3's reference is the command under test's own native
build, which is why the gate had not seen it. The published 1.1.0 macOS arm64
binary prints the same. A float is now negated by turning over its sign bit
as an integer, which the rewrite does not match; a loop of dependent
negations went from 5.1 to 10.1 cycles a turn on an arm64 Mac.

## Found on 2026-12-23 by writing the exits out

**An `inout` argument is lost when a later argument leaves the function --
*closed, was S1: in the Grasm toolchain 2026-12-23, where only the debugger
had it right, and in the Rust command 2026-12-25, for 1.1.2*.** (docs/self-hosting.md §6.42) The value is moved out of where
it lives before the later arguments are computed, and written back after the
call. An argument that leaves -- `return`, `fail`, `try` -- skips the call
and the write-back, and the stand-in for the value stays. Ordinary code does
it:

```
fn may(n: i64) -> i64 ! str {
    if n > 0 {
        fail("no")
    }
    2
}

fn put(inout xs: [i64], k: i64) -> i64 {
    xs.push(k)
    k
}

fn f(inout xs: [i64], n: i64) -> i64 ! str {
    put(xs, try may(n))
}

fn main() {
    var xs = [1, 2]
    let r: i64 ! str = f(xs, 1)
    print("{xs} {r ?? 0 - 1}")
}
```

`put` is never called, so `xs` is `[1, 2]` and the answer `[1, 2] -1`
([E-INOUT-FAIL]: a failing function's `inout` writes are the ones it made).
`grasm run` prints `() -1`: the caller's list is gone, with no error. Where
the exit is and which engine runs it decide who is wrong:

| engine | a plain variable, `put(xs, ..)` | a place, `put(p.xs, ..)`, `put(xss[0], ..)`, `ps[0].bang(..)` |
|---|---|---|
| the Rust interpreter: `run`, a bundle, `test`, the debugger, the playground | wrong for `try f(n)`; right for an exit inside an `if` | the same |
| the Grasm interpreter: `run`, a bundle, `test`, the playground | wrong for every exit | wrong for every exit |
| the Rust command's native build | right | wrong for every exit, `false` for the value, and it leaks |
| the Grasm toolchain's native build | right | the same as the Rust one |

The native half, with a place:

```
type Pt = {
    a: i64,
    b: str,
}

fn bang(inout p: Pt, k: i64) -> i64 {
    p.b = p.b + "!"
    k
}

fn elem(inout ps: [Pt], n: i64) -> i64 {
    bang(ps[0], if n > 0 { return 9 } else { 2 })
}

fn main() {
    var ps = [Pt{ a: 3, b: "q".repeat(3) }]
    let a = elem(ps, 1)
    print("{ps} {a}")
}
```

The answer is `[Pt{a: 3, b: qqq}] 9`; both native builds print `[false] 9`.
An assignment (`ps[0] = f(ps[0], ..)`), `push` and a map's `set` are right
everywhere, and so is a number or a boolean natively, which is not moved.

Verified: the published 1.1.0 macOS arm64 binary, `run`, a bundle, `test` and
the native build; the Rust reference kit and the stage-2 command, the same
four; the debugger of the last two, where the first program is wrong under
the Rust adapter and **right under the Grasm one**; and the playground, both
modules, the committed Rust one included. No memory fault was shown from it.
Both native backends refuse the move when a later argument *reads* the
variable (`later_reads`, in `crates/grasm_native/src/lib.rs` and
`compiler/mir/src/lower.gr`), not when one can leave. Because `grasm run` is
wrong too, no gate that compares engines can be trusted to see this one:
what holds it has to state the answer.

**A later argument that writes an `inout` argument's variable -- *closed, was
S1: in the Grasm toolchain's native build 2026-12-23, and in the Rust
command's 2026-12-25, for 1.1.2*.**
(docs/self-hosting.md §6.42) The variable's value is put in the call's
slot when its turn comes, and a later argument that assigns the variable
releases it there:

```
fn put(inout xs: [i64], k: i64) -> i64 {
    xs.push(k)
    k
}

fn main() {
    var e = [1, 2, 3]
    e.push(4)
    let r = put(e, { e = [9, 9]
        7 })
    print("{e} {r}")
}
```

`grasm run` prints `[9, 9, 7] 7`. The Rust command's native build, the
published 1.1.0 macOS arm64 one among them, aborts (SIGABRT) with no output,
and the stage-2 command's stops at "list op on non-list": the callee is
handed a list already freed. Where the later argument writes a *place*
instead (`put(d.xs, put(d.xs, 6))`) nothing is freed, but its write is lost:
`[1, 6]` natively, `[1, 6, 6]` under `grasm run`. The specification said that
arguments evaluate left to right before the call ([E-ORDER-LTR]) and not
whether an `inout` one is what its variable held at its turn or what it holds
at the call. The interpreters took the second, both native builds follow
them, and [E-INOUT-WRITEBACK] says so since 2026-12-25. Found while the entry
above was probed.

**Of two `inout` arguments inside one inner struct, the first is not written
back -- *closed 2026-12-23, was S1, the Grasm toolchain's native build
only*.** (docs/self-hosting.md §6.42) No argument had to leave:

```
type Box = {
    xs: [i64],
    s: str,
}

type Pair = {
    b: Box,
    n: i64,
}

fn put_two(inout xs: [i64], inout s: str, k: i64) -> i64 {
    xs.push(k)
    s = s + "!"
    k
}

fn main() {
    var two = Pair{ b: Box{ xs: [1], s: "s".repeat(2) }, n: 5 }
    let r = put_two(two.b.xs, two.b.s, 2)
    print("{two} {r}")
}
```

`grasm run` and the Rust command's native build print `Pair{b: Box{xs: [1,
2], s: ss!}, n: 5} 2`; the stage-2 command's native build printed `xs: [1]`.
Two places inside one element (`put_two(bs[0].xs, bs[0].s, 2)`) did the same;
two fields of the variable itself (`put_two(one.xs, one.s, 2)`) were right.
Each place kept the containers above it from before the call and wrote them
back whole (`compiler/mir/src/lower.gr`), so the second write-back restored
the first's old value. Found by
the grid being written for the entry above.

**The failure of a `par_map` or `par_filter` closure that uses `try` ends the
program -- *closed 2026-12-25 for 1.1.2, was S1, the Rust command's native
builds only*.**
[E-PAR-FAIL] makes it the failure of the function around the call:

```
fn may(n: i64) -> i64 ! str {
    if n == 2 {
        fail("no {n}")
    }
    n
}

fn all(xs: [i64]) -> [i64] ! str {
    xs.par_map(|x| try may(x))
}

fn main() {
    print("{all([1, 2]) ?? []}")
}
```

`grasm run` and the stage-2 command's native build print `[]`; the Rust
command's native build, the published 1.1.0's too, stopped with `error:
unhandled error from main: no 2`, exit 1. `fail` written in the closure itself is right: `body_can_fail`, which
keeps such a closure off the parallel workers, looks for `fail` and not for
`try`. `map` and `filter` are right. (This entry first named an `each`
beside `par_map`; there is no such method. The next one is what that was.)

**A closure whose failure leaves the function around it is let through for a
program's own `each` -- *open, S3, both checkers*.** The checkers know the
built-in methods that may take such a closure by name, `each` among them,
which is no method of anything. With `fn each(xs: [i64], f: fn(i64) -> i64)`
in the program, `xs.each(|x| try may(x))` is accepted, where the same function
named `total`, or `each(xs, ..)`, is refused ("`try` used in a function that
declares no error type"). `grasm run` then fails the function around the
call; the Rust command's native build ends the program, "unhandled error from
main"; the stage-2 command's refuses it by name. Refusing it in both checkers
is the fix; `crates/grasm_sema/src/check.rs` and
`compiler/front/src/sema.gr` each hold the list.

**An `inout` place's index is evaluated twice -- *closed 2026-12-25 for
1.1.2, was S1, the Rust command's native builds only*.** Once for the read before the call and again
for the write-back after it:

```
fn say(n: i64) -> i64 {
    print("say {n}")
    n
}

fn put(inout xs: [i64], k: i64) -> i64 {
    xs.push(k)
    k
}

fn main() {
    var xs = [[1], [2]]
    var t = 0
    t += put(xs[say(1)], 3)
    print("{xs} {t}")
}
```

`grasm run` and the stage-2 command's native build print `say 1` once; the
Rust command's native build, the published 1.1.0's too, prints it twice. An
index that changes something
reads one element and writes another. A
mutating method's receiver (`xs[say(1)].push(3)`) is right.

**The rule a right side that leaves part-way broke -- *closed, was S1, the
Rust command's native builds only*.** `s = s + "a{if c { return 1 } else { 2
}}b"` left `a` on `s` where `grasm run` leaves `s` as it was; with a second
holder of the string its box was released twice, SIGTRAP or a string reused;
from a literal, a leak. `break`, `continue`, `try` and `fail` the same, in
`+=` and in chains (`s = s + f() + g()`), whether or not the part left is an
interpolation. And a loop whose body only appends to a string, or only
pushes to a list of numbers or booleans, lost all of it when left from a loop
inside it, or from inside an interpolation, a literal, an index, a guard or
an `unsafe` block:

```
fn f(inout xs: [i64]) -> i64 {
    for i in 0..5 {
        xs.push(i)
        for j in 0..3 {
            if i + j == 3 {
                return j
            }
        }
    }
    9
}

fn main() {
    var xs = [7]
    let r = f(xs)
    print("{xs} {r}")
}
```

`grasm run` prints `[7, 0, 1] 2`; the Cranelift build printed `[7] 2`. Both
came on 2026-09-18 (228142c8 and 30fb6258), so every published binary has
them by the code; the 1.1.0 macOS arm64 binary was run and shows both, the
SIGTRAP included, and no other was run. `grasm run`, the bundle and the
stage-2 command's native build were right. The 2026-12-19 fix, below, asked
whether the right side reads the string, not whether it finishes.
[E-STR-CONCAT], [E-INOUT-FAIL] and `fuzz_fusions`' exit grid hold every
engine to it now.

**A function named as a built-in method is refused through a place --
*open, S3, the Rust command's native builds only*.** `v[0].fill(2)` with
`fn fill(inout b: Box, k: i64)` in the program is "native backend does not yet
support this mutating method on this place"; `grasm run` and the stage-2
command's native build run it. `fill` is `bytes`' own method, and the place is
looked at for that before the program's function is.

**Allocations left behind by an exit -- *open, S3*.** The output is right in
each, and the memory is not given back until the process ends.

- Both commands: an interpolation of two pieces or more, not appended to a
  name, left part-way (`let s = "k{i}{if c { continue } else { i }}"`), leaves
  its string builder behind: 4,000,000 trips round a loop that leaves every
  other one ended at 227 MB. The leak check does not count builders.
- The Rust command: a method's receiver when an argument leaves
  (`xs.contains(if c { return 1 } else { 2 })`, `"a{n}".repeat(try f())`), a
  temporary list whose index leaves (`[5, 6, 7][try f()]`), an argument of a
  call into another module when a later one leaves, and what `fold`, `all` and
  `find` hold when their closure fails: one or two allocations an exit, which
  the leak check does count.
- The Rust command: a `let` used only as a map's key, in a block a `continue`
  leaves (`built_key_lets`): its builder, 162 MB over the same loop.

## Found on 2026-12-19 on the Rust reference kit

**An interpolation appended onto the string one of its pieces reads --
*closed, was S1, the Rust command's native builds only*.** `s = s + "..."`
and `s += "..."` are compiled as an append, and an interpolation on the
right was appended a piece at a time onto `s` itself, in place when nothing
else held it. A piece that read `s` -- its length, its text, a slice, a call
taking it, a nested interpolation, a closure -- saw the pieces before it
already written:

```
fn main() {
    var w = ""
    for i in 0..3 {
        w = w + "x"
    }
    w = w + "-{w.len()}"
    print(w)
    var v = "a".repeat(3)
    v = v + "-{v}"
    print(v)
}
```

`grasm run` prints `xxx-3` and `aaa-aaa`; the Cranelift build printed
`xxx-4` and `aaa-aaa-`. When an earlier piece read `s` too
(`s = s + "{s}|{s}"`), the append copied, the copy released the box `s`
still named, and the later piece read freed memory: another string's text,
or SIGSEGV or SIGTRAP. Only a string made at run time and held once; a
literal is immortal and always copied, which is why [E-STR-CONCAT]'s cases,
all literals, never showed it. `grasm run`, the bundle and the stage-2
command's native build were right. It came with 228142c8 (2026-09-18), so
the v0.9.0 and v1.0.0 tags' sources do not have it, but every published
binary does: 1.0.0's macOS binaries, uploaded on 2026-10-15 from a later
tree (they call `grasm_str_append_text`, which 1.0.0's runtime does not
have), 1.1.0 and 1.1.1. Shown with the published 1.0.0 arm64 binary and the
2026-10-15 tree's runtime, and with 1.1.0's arm64 archive; 1.1.1 is Linux
only and has the same code. Fixed for the next patch release: an
interpolation that mentions the name it is appended to is never appended a
piece at a time; [E-STR-CONCAT] and `fuzz_fusions` hold every engine to it.

**`s = s + f(s)` built natively appended to what `f` wrote through `inout`
-- *closed, was S1, in both commands' native builds*.** [E-ORDER-LTR] reads
the left `s` before the call, so the sum is the string as it was and what
the call wrote is overwritten; both native backends read `s` after the
right side, for the append:

```
fn tick(inout s: str) -> str {
    s = s + "!"
    "<{s.len()}>"
}

fn main() {
    var b = "abc"
    b = b + tick(b)
    print(b)
}
```

`grasm run` and the bundle, of either command, print `abc<4>`; both native
builds printed `abc!<4>`. A literal shows it too, and so does a block on the
right that assigns `s` (`s = s + { s = "zz"; "q" }`). `s += f(s)` is not
affected: `grasm run` runs the right side first there, as the native builds
do. The Rust command had it in every release (1.0.0's tag source appends
after evaluating the right side); its fix is the same rule as above -- a
right side of `s = s + ...` that mentions `s` is not appended to `s` but
built left to right. The Grasm toolchain's is the same rule in
`lower_assign` (`compiler/mir/src/lower.gr`): a right side that names `s`
anywhere -- reads it, passes it `inout`, assigns it -- takes the ordinary
path, which reads `s` first (docs/self-hosting.md §6.38). It was the only
such path in `compiler/mir`; a field's or an element's assignment, and every
other operator, already read the left side first. [E-STR-CONCAT] and
`fuzz_fusions`' self-append grid now hold both commands to the shape.

## Found on 2026-12-05 by S9 part four (the gates off the Rust tree)

**The Rust families of four package gates lose their per-run variety -- *open,
S4, the coordinator's decision (Q6)*.** `b54diff` (`rustnum`), `b56diff`
(`rustpath`, `rustescape`), `b60diff` (`rustfmt`) and `b61diff`
(`rustduration`, `rustipaddr`) held ports of Rust's standard library to Rust
itself, built by rustc at run time over cases drawn from a seed each run
chose. The gates no longer call rustc: the answers are recorded
(`scripts/lib/oracle-answers/`, replayed by `scripts/lib/recorded.py`), and
recorded answers answer only the recorded cases, so those six families are
asked cases made from a fixed seed each -- the same 8,000 to 10,000 lines
every run, where each run used to draw new ones. Every other family keeps
the run's own seed. `scripts/oracle_record.sh --check`, in `ci.yml`'s Rust
job, remakes the record with the pinned rustc and fails on any difference.
Closing it would take the oracle back on every run, which is what (Q6)
chose against.

## Found on 2026-12-03 by the flaky child status on the Intel runner

`grasm_sys`'s test `a_child_reports_its_status_and_its_stderr` failed twice
on CI's Intel macOS runner with a status of -1 and passed on the rerun.
The cause, and the same defect in the Grasm runtime, are in
docs/self-hosting.md §6.35; one is closed and one is left, latent.

**A child killed inside `fork`, its status -1, in both runtimes -- *closed,
was S1*.** `proc_run` and `proc_pipeline` started a child by `fork` and
`exec`. In a process with another thread, `fork` runs libSystem's fork
handlers in the child; `_notify_fork_child` waits on libnotify's one-time
initialisation, and when another thread was part way through it -- its
first `getaddrinfo` -- libplatform killed the child ("os_once_t is
corrupt"): SIGILL on x86-64, SIGKILL on arm64, and a status of -1 for a
program that never ran. Reproduced with the test binary (143 of 500 runs of
the process and resolver tests under Rosetta) and with a Grasm program
whose thread resolves `localhost` while it runs `sh -c "exit 3"` (22 of
2,000 runs on arm64, built by master's stage-2 command):

```
extern fn pthread_create(out: addr, attr: addr, entry: addr, arg: addr) -> i32
extern fn getaddrinfo(host: addr, service: addr, hint: addr, out: addr) -> i32

export fn resolve(host: addr) -> addr {
    unsafe {
        let _ = getaddrinfo(host, mem_addr(0), mem_addr(0), mem_alloc(8, 8))
        mem_addr(0)
    }
}

fn main() / {io, proc, unsafe, mem} {
    unsafe {
        let name = [108, 111, 99, 97, 108, 104, 111, 115, 116]
        let host = mem_alloc(16, 1)
        var i = 0
        while i < name.len() {
            host.offset(i).store_u8(name[i].as_u8())
            i += 1
        }
        let _ = pthread_create(mem_alloc(8, 8), mem_addr(0), mem_fn_addr(resolve), host)
    }
    match proc_run("sh", ["-c", "exit 3"]) {
        Ok(r) -> print("{r.0}")
        Err(e) -> print("{e}")
    }
}
```

Fixed by starting every child with `posix_spawnp`, which runs no handler in
it; `spawntest` holds both runtimes to it on every host, its control
planting `fork` back.

**On macOS a child some other code starts in the moment between `pipe` and
`fcntl` inherits the runtime's pipe -- *latent; S1 were a program to reach
it (the coordinator's rating, 2026-12-03)*.**
A pipe's ends are made close-on-exec after `pipe` on macOS, which has no
`pipe2`. Every child the runtimes start keeps only what it is handed
(`POSIX_SPAWN_CLOEXEC_DEFAULT`), and on Linux the pipe is close-on-exec from
the start (`pipe2`), but a C library that forks or spawns a child without
that flag on another thread in that moment gives it the pipe; while that
child lives, the reader sees no end of file and `proc_run` waits for it.
Both runtimes, macOS only. No program here starts a child but through the
runtime, so none reaches it; it cannot be planted on purpose (`spawntest`'s
`inherit` plants what the moment leaves, a descriptor without the flag, and
shows the runtime's own children do not inherit it).

## Found on 2026-12-01 by S9 part three (the open S1s and S2)

S9 part three reproduced every open S1 and S2 with both commands
(docs/self-hosting.md §6.34). It found that the `^` chain still broke the
Grasm toolchain's `lint` and `build --native`, and that the 4 GB TIR was a
defect of both runtimes in every read and write of 2 GiB or more (both
below, with the entries they came from); and the one below, which is not
fixed by it.

**A function whose frame needs more than 4,095 slots is refused by the Grasm
backend -- *open, S3, in `compiler/vcode`*.** A spill slot, an `inout` slot
or a local's slot is reached by one load or store whose offset is a 12-bit
immediate scaled by 8, so `regalloc.gr`'s `rewrite` refuses a frame of more
than 4,095 eight-byte slots on arm64 ("more than one load can reach"); the Rust
command's Cranelift build reaches any frame. Five thousand values alive at
once are enough:

```
fn main() {
    let k = args().len()
    let a0 = k + 0
    let a1 = k + 1
    ...
    let a4999 = k + 4999
    var t = 0
    t += a4999
    ...
    t += a0
    print(t)
}
```

`grasm run` of either command and the Rust command's native build print
`12497500`; the stage-2 command's `build --native` says "s3:
_g_main_main (main::main): _g_main_main: the frame needs 4976 slots, more
than one load can reach" and exits 1 (3,000 values: built, the same
answer). A well-typed program refused with a message: S3. Before the `^`
chain was charged to the nesting cap, a chain of 5,000 terms reached it
too. The limit is each target's `max_frame`, measured here on arm64. An
address taken of a slot, as an `inout` argument's is, reaches less, since its
offset is not scaled: 512 `inout` calls in one function are refused with
"frame slot 512 is out of reach of an immediate" (met 2026-12-23 by a
generated program, `compiler/aarch64/src/isel.gr`). The fix
-- a frame address built in a scratch register past one load's reach -- is
a change to how every frame access is rewritten, not made in part three.

**The Grasm engines word a failed name lookup as `ENOENT` -- *open, S1
(the coordinator's, 2026-12-26; S3 until then), in `compiler/rt`*.** [L-LIB-IO] says an
`IoFailed`'s text is the system's description of the failure. For a name
that does not resolve, that is `getaddrinfo`'s code in `gai_strerror`'s
words; `compiler/rt`'s `net.gr` turns any `getaddrinfo` failure into
`ENOENT`, so the Grasm `grasm run`, its bundle and its native build all
print `IoFailed(No such file or directory)`. They agree, so `difftest`
cannot see it; the Rust `grasm run` prints `IoFailed(failed to lookup
address information: nodename nor servname provided, or not known)`, which
`clidiff`'s journal section holds apart (one record, `L-LIB-NET`'s
`tcp_connect`).

```
fn main() / {io, net} {
    match tcp_connect("no.such.host.invalid", 80) {
        Ok(_) -> print("connected")
        Err(e) -> print("{e}")
    }
}
```

The fix -- the runtime carrying `gai_strerror`'s text -- is queued after
part three (the coordinator's decision); it does not block part three's
exit. Since 2026-12-26 it is for the cutover, and with it a corpus program
under [L-LIB-NET]: the words are the system's for every built-in that
resolves a name, an empty host is a failed lookup, and `localhost` is tried
at each of its addresses. The Rust command is held to it by
`a_failed_lookup_is_worded_alike_in_every_engine`
(`crates/grasm/tests/cli_tests.rs`).

**A string of 2^31 + 1 bytes printed holds three times its size --
*open, S3 (the coordinator's, 2026-12-02), in `compiler/rt`*.** `bigio`'s
`print` and `eprint` of `"x".repeat(2147483649)` peak at 6,149 MiB of
memory footprint under the Grasm `grasm run` and 6,148 natively, against
4,099 MiB for the Rust native build; at 2^31 - 1 and 2^31 bytes all three
hold about 4 GiB (docs/self-hosting.md §6.34, measured on arm64 macOS). Two
of the copies are `grt_str_repeat`'s (`strings.gr`): the buffer it fills and
the string it copies that into, each the payload's size, in every engine;
the third, which appears only past 2^31 bytes in the Grasm runtime, was not
traced. Queued with part five's performance work, not fixed here.

**`bigio` has no run on arm64 macOS -- *open, S4 (the coordinator's,
2026-12-02), CI and local*.** The gate needs 6,800 MiB free (its worst run
measured at 6,149 MiB, and a tenth); CI's `macos-latest` runner (7 GB) had
3,432 MiB, and the owner's Mac about 4 GB. On that host alone CI accepts its
NOT RUN for memory and says so -- "covered by Darwin x86_64 (same system
calls) and Linux aarch64 (same code generator)" -- and requires a pass on
the other three hosts (`scripts/bigio_ci.sh`, with a control); a runner with
the memory runs it and must pass. A larger runner costs money and is the
owner's to choose.

## Found on 2026-12-01 by S9 part two (the release machinery)

S9 part two made the stage-2 release (docs/self-hosting.md §6.33): built
twice in two directories to the same bytes, and rebuilt by `ddc`. It found
the one below, and one capability to decide.

**A stage-2 archive is a fifth larger than `gzip -9` makes it -- *open, S4,
in `packages/deflate`*.** The archives are written by `tools/pack`, a Grasm
program over `packages/tar` and `packages/gzip` (decision (R2)), so that
nothing of the host reaches their bytes. `packages/deflate` writes stored
and fixed-Huffman blocks only, as its header says, so the archive is
larger than the host's `gzip -9` would make it from the same files:
measured on the arm64 macOS archive's nine files, 2,624,096 bytes against
2,188,579 (19.9% more). Every `gzip` and `tar` reads it (`verify_release.sh`
unpacks it with the system's own, on all four hosts). The fix is dynamic
Huffman blocks in `packages/deflate`, a separate item, not S9's.

**The stage-2 command writes objects for four targets only -- *a capability,
not a defect; the owner's to decide*.** `grasm build --native --target T`
with the Rust command emits an object for every target Cranelift knows; CI's
`cross-emit` job writes `examples/hello.gr` for `riscv64gc-unknown-linux-gnu`
and `s390x-unknown-linux-gnu` among them. The stage-2 command's `target_of`
(`compiler/grasm/src/build.gr`) takes x86-64 and arm64 macOS and Linux
(glibc) and refuses the rest by name: "unsupported target". `ci.yml` is not
changed before the cutover (decision (11) of §6.31), so the job runs on the
Rust command until part six; then it goes, and the capability with it,
unless a backend for those targets is written first.

## Found on 2026-11-29 by the text-stub part (docs/self-hosting.md §6.29)

**`compiler/link` takes a universal dylib's slice by CPU type alone -- *latent:
no library a program here links is universal*.** `read_macho`
(`compiler/link/src/dylib.gr`) walks a fat file's architectures and keeps
the last whose CPU type is arm64's, `0x0100000c`, without looking at the
CPU subtype. So of a dylib with an arm64 and an arm64e slice, in that order,
it reads the arm64e one; ld reads the arm64 one. Every Mach-O library the
corpus links is Homebrew's SDL2, which is thin arm64
(`lipo -info /opt/homebrew/lib/libSDL2.dylib`), and the SDK has no `.dylib`
under `usr/lib` at all, only text stubs, so no gate reaches it. The two
slices of a system library export the same names, so what would differ is
the library read, and with it the exports, only where they differ between
slices. A fix takes the slice whose subtype is `CPU_SUBTYPE_ARM64_ALL` (0)
when there is one, and arm64e's (2, with its capability bits masked off)
only when there is not, as ld falls back for text stubs (§6.29) -- to be
measured against ld first, with a universal dylib built by `lipo` of two
`cc -dynamiclib` slices that export different names, and held by a
`linkdiff` fixture.

**A weak definition from a dylib is bound to its library, where ld binds it
by weak lookup -- *latent: no program here references one*.** A program
that calls a symbol a stub exports under `weak-symbols` gets, from ld, a
bind to `<weak-def-coalesce>` (the special ordinal for weak lookup) and
`MH_BINDS_TO_WEAK` in its header; from `compiler/link`, a bind to the
library's ordinal and no such flag (`dyld_info -fixups`, `otool -hv`;
measured 2026-11-29 with a one-symbol stub and a C `main`, before and after
§6.29, which does not change it). The only weak export in this SDK's
`libSystem` is `__os_debug_log_redirect_func`, which nothing here calls,
so `linkdiff` cannot see it, and the text-stub fixture leaves weak symbols
out for this reason. A fix follows ld64's rule for when a bind goes
through weak lookup, and sets the header flag, held by a weak export in the
text-stub fixture.

## Found on 2026-11-26 by S8 part ten (the language server on a query engine)

**A closure's body checked late meant other names than the ones it was
written with -- *S1 (the coordinator's, 2026-12-25): mended in
`compiler/front` (docs/self-hosting.md §6.70), and in the Rust checker for
1.1.2 ("Ten more", above)*.** A closure whose parameter types nothing says where it
is written (`let f = |k| ...`) has its body checked later, and the body's
names were looked up among the bindings of that later moment. So a `let` of
the same name written after the closure, or in a block opened since, gave
the body its type: the compiled program read an integer as a pointer or a
pointer as an integer, and printed a wrong answer or crashed. A name bound
only afterwards was accepted and failed when run; a list given away before
the closure was written could be read again. Whether `unsafe` was open, and
whether a value was discarded, were the later moment's too. The body now
sees what stood where it is written ([E-CLOSURE-CAPTURE]).

**A match arm that is a map literal was checked outside its arm -- *S1 (S9
part five, 2026-12-25), read in the sources of every release, v0.9.0 to
v1.1.1: mended in `compiler/front` (docs/self-hosting.md §6.71), and in the
Rust checker for 1.1.2, as the one before*.** An arm that is an integer, or a list, tuple, map, `Some`, `Ok` or
`Err` of integers, is checked after the other arms, whose types say what
its integers are. Of a map only the values were asked to be integers, so
its keys could be any expression, and by then the names the pattern bound
were gone. `Some(k) -> {k: 1}` was refused as naming an unknown `k`; with a
`k` outside the match it was accepted with that one's type, and compiled it
printed an address as an integer or crashed. What such an arm gave away
with `own` was forgotten after the match.

**A type with `_` in its name was taken for one nothing determines -- *S3
(S9 part five, 2026-12-25): mended in `compiler/front` (docs/self-hosting.md
§6.72), and in the Rust checker for 1.1.2, where native builds made it an S1*.** With `type My_T`,
`let xs: [My_T] = []` and `let o: Option[My_T] = None` were refused, "this
empty literal's element type is not determined by anything" and "leaves a
type parameter undetermined": the check looked for a `_`, which is how an
unknown part is shown, in the type's printed words.

**Tasks of a `parallel` block handed the same `ref` were run at once -- *S1
(S9 part five, 2026-12-25), v1.1.0 and v1.1.1 as read in their sources and
run on v1.1.0: mended in `compiler/front` (docs/self-hosting.md §6.73), and in the
Rust checker by its own commit (*Found on 2026-12-25 by asking what two tasks
can share*)*.** With `many(r: ref N)` writing
through `r`, `parallel { spawn { a = many(r) } spawn { b = many(r) } }` was
taken for two independent tasks, since `many` performs no effect, and the
Rust compiler runs those on threads. The built program lost writes, so its
answer changed from run to run, or it stopped with an internal error;
`grasm run` was right. An actor, and a closure that captured a `ref`, did
the same. Such tasks run in order now, as they did before v1.1.0.

**Of several elements of a `par_map` that end the program, any could win --
*S1 (S9 part five, 2026-12-26), both runtimes: mended in `compiler/rt`
(docs/self-hosting.md §6.74), and in the Rust one (above)*.** A slow second element that calls `exit(3)` and a quick third that
calls `exit(4)`: `grasm run` exits 3, the built program exited 4. With two
panics the later one's message was printed. `par_filter`, and a `parallel`
block's tasks run on threads, did the same. The earliest one's ending is the
program's now, as it is run in order ([E-NOT-PARALLEL]).

**A linear value whose name is bound again is dropped without a word --
*open, S3 (S9 part five, 2026-12-25), both checkers*.** `let t = Tx{ id: 1 }`
and then `let t = 5` in the same block passes the check, though the first
`t` is never consumed ([T-LINEAR]). In an inner block it is reported. What
is owed is counted when a scope closes, over the names still live in it.

**A closure bound by `let` in one function was taken for another function's
parameter of the same name -- *S1 (raised from S3 on 2026-12-25: with the
closures the other way round, one that writes through a `ref` ran on several
cores, and its total differed from run to run); mended in `compiler/front`
with the entry above, which has the Rust checker's too*.** A parallel
operation handed a bare name looked it up in a table of closures bound by `let`
([T-PAR-MAP-PURE]'s check that the closure reaches no `ref` from outside),
and that table was keyed by the name alone and never emptied between
functions or modules (`let_closure_span`, `crates/grasm_sema/src/check.rs`;
`let_closure` in `compiler/front/src/sema.gr`, which copies it). So a
parameter `g` handed to `par_map` is judged by a closure named `g` that an
earlier function bound:

```
type Acc = { n: i64 }

fn f() -> i64 {
    let acc = ref(Acc{ n: 0 })
    let g = |x| {
        acc.n = acc.n + x
        x
    }
    g(1)
}

fn h(g: fn(i64) -> i64) -> [i64] {
    [1, 2, 3].par_map(g)
}

fn twice(x: i64) -> i64 {
    x * 2
}

fn main() {
    print(f())
    print(h(twice))
}
```

`grasm check` reports "`g` reaches a `ref` from outside itself, so it cannot
run in parallel" at `par_map(g)`; the same program with `h` declared before
`f` has no errors, and `grasm run` of it prints `1` and `[2, 4, 6]`
(checked 2026-11-26, the Rust command and the Grasm command's stage 1 alike).
Which closure a name is, is now kept with its binding, and the table by name
is gone.

## Found on 2026-11-23 by S8 part eight (the playground in Grasm)

**With no stack switched, the Grasm playground refuses a recursion below
10,000 calls -- *open, S3 (the coordinator's), in `tools/playground`, which
no release ships yet*.** The playground's module (docs/self-hosting.md
§6.25) switches stacks through JS promise integration, which the
coordinator's decision (2) takes as the standard (phase 4, April 2025;
Chrome and Edge 137, Firefox 153, Safari 27): there the interpreter hops to
a fresh engine stack when the running one is nearly spent and a recursion
runs to the reference's count, 99,999 calls, as under `grasm run`. On an
engine without it (`'Suspending' in WebAssembly` false, which `run.mjs`
stands in for with `GRASM_WASM_STACKS=0`) nothing can be switched: the
interpreter runs on the one engine stack, node's or a browser's default of
984 KB, until the runtime's floor, and each call of the program is many of
the interpreter's. The deepest call that ran, by shape, measured on the
module of this part: `1 + depth(n - 1)` 1,314; `d(n - 1)` as a statement
1,774; through a function value 537; through `[n - 1].map(down)` 334. Past
each, the clause's panic, "stack overflow: recursion too deep", and exit
101 -- never a trap, which is why it is S3 and not S2 -- where the Rust
module traps at 174 calls. `concurrent` is refused there in the Rust
module's words, as that module refuses it everywhere. Held by `playtest`
(the four shapes at 10,000 with no stack switched, each the panic).

```
fn depth(n: i64) -> i64 {
    if n == 0 {
        return 0
    }
    1 + depth(n - 1)
}

fn main() {
    print("{depth(10000)}")
}
```

**The Rust playground module reads a line ending `\r\n` with its `\r` --
*open, S4 (the agent's)*.** `grasm_run_with_stdin` splits the text it is
handed on `\n` alone, so `input()` answers `"a\r"` for the line `a\r\n`,
where `grasm run` and a native build answer `"a"`. The Grasm playground
reads standard input through the runtime, as `grasm run` does, and answers
`"a"`: not copied (§6.25). `playtest` holds the Grasm module to `grasm run`
on that input and counts it apart from the cases it holds to the Rust
module.

```
fn main() {
    let line = input()
    print("[{line}] of {line.len()}")
}
```

with standard input `a\r\n`: the Rust module prints `[a\r] of 2`,
`grasm run` and the Grasm playground `[a] of 1`.

**A fiber's stack that cannot be mapped is reported as "(message needs
formatting)" -- *latent, both runtimes*.** `compiler/rt/src/fiber.gr`'s
`take_stack` copies the Rust runtime (`grasm_fiber`'s `assert!` with a
formatted message, which `grasm_rt_abi`'s panic handler cannot format) and
panics "(message needs formatting)" when `mmap` refuses a task's stack. It
was met in the Grasm playground, 99,998 calls deep with a hop every 100
calls, before the C library there learned to end in "memory allocation of
N bytes failed" first (§6.25). Natively it was not reproduced: macOS does
not let `ulimit -v` be set, and 200,000 tasks waiting at once, each with
its 6.5 MiB stack, were all mapped (1.1 GB resident). The wording is the
runtime's to change, at S9 or when a Linux build can be held to a memory
limit; `compiler/rt` is not changed here.

## Found on 2026-11-22 by S8 part seven (the wasm32 backend)

**Run by an engine without JS promise integration, a program compiled to
wasm refuses a recursion below 10,000 calls -- *open, S3 (the
coordinator's), in `compiler/wasm32`, which no release ships yet*.**
[E-RECURSION-DEPTH] guarantees at least 10,000 nested calls; this is an open
defect below that guarantee, not a difference the clause allows. A module
the Grasm backend writes (`s3 --target wasm32`, docs/self-hosting.md §6.24
and §6.26) runs on the engine's own stack, which a page cannot enlarge (V8's
984 KB under node and in a browser), and a recursion deeper than one engine
stack holds hops to a fresh one, which the embedder makes with
`WebAssembly.promising` -- JS promise integration (JSPI), which §6.25
records as shipping in Chrome and Edge 137, Firefox 153 and Safari 27; only
node v25.2.1's V8 was measured here. An engine without it cannot make a
second stack, so the recursion ends at the first stack's end, in the
clause's panic, "stack overflow: recursion too deep", and exit 101 -- never
a trap, which is why it is S3 and not S2. The deepest each shape of
`scripts/fixtures/wasmstack/` reaches there, measured by `wasmsubset` with
`GRASM_WASM_STACKS=0` standing in for such an engine: `closure` (through a
function value and `map`) 2,493, `locals` 4,158, `tree` 5,104, `doubles`
5,910, `parmap` (inside `par_map`) 7,011, `spawn` (inside `spawn`) and
`plain` (`1 + depth(n - 1)`) 7,018, `mutual` 7,486 (2026-12-28), and
`wasmsubset` holds each to that less 1%. Without JSPI no shape reaches
10,000.

**That is about a fifth less than before 2026-12-28** (3,117, 5,104, 6,239,
7,487, 8,632, 8,638, 8,639 and 9,359), and it concerns only programs that
the Grasm toolchain compiles to wasm, which no release ships yet. The wasm
module of the releases, the playground's, is the Rust one and did not
change. A longer panic path in the runtime (docs/self-hosting.md §6.74) had
made V8's TurboFan inline other calls into a recursive function, and with
`--no-liftoff` the frame of `closure` outgrew the shadow frame: a recursion
past any depth ended in the engine's `RangeError` and not in the clause's
panic. The shadow frames are 1.33 times the engine frame's estimate since,
and were 1.08 times.

Before hops existed `mutual` reached 10,089 and the others 3,390 to 9,368; they
had lost about 7% (12% on `tree`) when the shadow frames were made 1.08 times
the engine frame's estimate rather than 1.0, so that no tier of V8 traps:
with V8's TurboFan compiling from the start (`--no-liftoff`) a level of
`mutual` took 2% more of the engine's stack than its estimate, so at 1.0 it
would have overflowed the engine's stack -- a trap -- before the floor's
panic (docs/self-hosting.md §6.26; the coordinator's decision, a trap being
worse than a shallower panic). That margin, at least 5% for every shape
under V8's default tiering, `--liftoff-only` and `--no-liftoff`, was
measured on node v25.2.1's V8 14.1 alone: other engines' frame sizes and
inlining are not measured, no other engine being at hand, and nothing is
claimed for them. What would close it, recorded for a later part (the
coordinator's decision): a worker per engine stack over a shared memory
(measured in §6.26: about 20 µs a hop and 7 MB a worker, a page cross-origin
isolated and the module in a worker), or core stack switching once an
engine ships it with no flag. The Rust playground's module, which traps
rather than panics, reaches 173 on `plain` (below).

```
fn depth(n: i64) -> i64 {
    if n == 0 {
        return 0
    }
    1 + depth(n - 1)
}

fn main() {
    print("{depth(10000)}")
}
```

**A program compiled to wasm refuses a recursion below 10,000 calls --
*closed for an engine with JS promise integration, 2026-11-26*.** Found by
S8 part seven (§6.24): one engine stack held 3,390 to 10,089 calls by shape,
in the clause's panic. S8 part nine (§6.26) made a recursion deeper than one
engine stack hop to a fresh one, synchronously, through
`WebAssembly.promising`: the shadow stack models the engine's one to one
and the runtime's own floor, 6 MiB below where a recursion first asks, is
the bound, as a native build's 6 MiB of the machine's stack is. The deepest
each shape reaches under node's default stack and no flag, measured by
`wasmsubset`: `closure` 17,471, `locals` 29,122, `tree` 35,740, `doubles`
41,385, `parmap` 49,137, `plain` 49,144, `spawn` 49,144, `mutual` 52,420
(2026-12-28; about a fifth less than before, for the reason in the open entry above);
past each the panic and 101, never a trap, under V8's default tiering and,
in `wasmsubset`'s check of the tiers, under `--liftoff-only` and
`--no-liftoff` too (the margin above, measured on this V8 alone). Held by
the final run of S8 part nine on `d2baac06`; the three corpus programs the
Rust module cannot run for their depth now run compiled, `scheme-demo`
hopping 22 times. One risk, the coordinator's to
know: that a `promising` call started from a synchronous import runs to its
end before the import returns -- what JSPI specifies until a stack suspends,
and what a compiled module relies on (it never suspends: the switch's
imports are refused when it is built) -- was checked on V8 alone; no other
engine was at hand. The hop's module checks that the deeper stack finished,
so an engine that ran it otherwise would end the run in a trap, never in a
wrong answer. Without JSPI it is the open entry above.

**A write that nothing keeps was accepted -- *S1 and S2 (S9 part five,
2026-12-26), both commands: mended in `compiler/front` (docs/self-hosting.md
§6.83); the Rust checker has entries of its own*.** S1, run and built: a
task that lends a name from outside it, `concurrent { go { add(x, 5) } }`, left
`x` as it was, in the published 1.1.0 too. S2, `grasm run` only, no native build
taking the program: a constant written by a method or lent `inout`, `C.push(4)`,
`add(C, 3)`, and a declared function or a variant lent `inout`.
`scripts/writetable.py` holds every kind of name to every way of writing.

**An actor's field cannot be lent -- *open, S3, both checkers* (2026-12-26).**
Inside its own method `add(self.xs, 1)` and `self.xs.add(1)`, with `add`'s first
parameter `inout`, are refused: "cannot pass `self` as `inout` -- it is reached
through a `ref`" ([T-INOUT-REF], [E-ACTOR]). The rule is for a `ref` that
another name can write through during the call; an actor's method runs to its end
before another task runs, so here nothing can. The way round is as safe: `var t
= self.xs`, `add(t, 1)`, `self.xs = t` (200 tasks at one actor, run and built,
lose nothing).

**The playground module traps on a recursion of 174 calls -- *open, S3
(the agent's)*.** `grasm_wasm.wasm`, the Rust interpreter built by rustc for
`wasm32-unknown-unknown`, keeps its stack in linear memory (rustc's default
for that target, 1 MiB), and the interpreter's frames fill it at the 174th
call of `1 + depth(n - 1)`: `RuntimeError: memory access out of bounds`,
no output, and `scripts/wasm/run.mjs` exits 1 (the page says "The engine
trapped"). [E-RECURSION-DEPTH] guarantees 10,000 calls and a panic past the
bound, never a trap; `wasmtest` sets aside the three corpus programs that
recurse deep. Not copied by the wasm backend in Grasm, which checks the
floor on its own shadow stack (docs/self-hosting.md §6.24, decision (5)).
Severity is the agent's: `docs/release-scope.md` names the three engines,
not the playground. The Grasm playground (§6.25) runs the program below to
99,999 calls under JS promise integration, as `grasm run` does, and without
it ends in the clause's panic (above), never a trap.

```
fn depth(n: i64) -> i64 {
    if n == 0 {
        return 0
    }
    1 + depth(n - 1)
}

fn main() {
    print("{depth(174)}")
}
```

**The playground module loses what a program writes to standard error --
*open, S3 (the agent's)*.** On `wasm32-unknown-unknown` Rust's standard
error writes nowhere, and the module's answer has room for standard output
and one diagnostic text only, so an `eprint`'s line never reaches the page;
a panic's text arrives as its first line, without the stack trace `grasm
run` prints. `wasmtest` compares standard output and the status, so it does
not see either. The Grasm playground (`tools/playground`, docs/self-hosting.md
§6.25 decision (4), the coordinator's) fixes it and the Rust module still
loses it: the Grasm module's answer carries everything the program wrote to
standard error, in the order written, in the frame's existing text field --
`eprint`'s lines, then a panic's line -- with no change to the layout, and
`playtest` holds that text to `grasm run`'s standard error, the stack trace
stripped as `clidiff` strips it (`scripts/lib/trace.sh`).

```
fn main() {
    print("out one")
    eprint("err one")
}
```

## Found on 2026-11-19 by S8 part six (the scheduler and the stack in Grasm)

**A channel made inside a task could not be used by its siblings under the
Grasm command -- *closed, 2026-11-19*.** Each task of a `concurrent` block
ran on a copy of the TIR interpreter's context, and with it a copy of the
list of the program's channels, so a channel a task made and handed to
another named nothing there: `panic: not a channel`, exit 101, where the
Rust command runs the program. Found while measuring for S8 part six;
fixed by it (docs/self-hosting.md §6.23): the channels are one table the
tasks hand on with their turns, as the reference's are.
`scripts/fixtures/sched/handoff.gr` is the reproducer, in `clidiff`'s
`schedules` section.

**The Rust interpreter aborts comparing a value nested 3,000,000 deep --
*closed 2026-12-26 for 1.1.2, was S1 (marked S3 until then)*.** `==` walked a
value on the interpreter thread's
own stack, past the recursion budget it keeps for calls, and a list nested
3,000,000 deep overflowed it: "thread '<unknown>' has overflowed its stack",
"fatal runtime error: stack overflow, aborting", SIGABRT, exit 134
(1,000,000 deep compared and printed). An abort is what [E-RECURSION-DEPTH]
says a program never meets; the Grasm command walks values with
a stack of its own and answers (§6.23). So did a value's text, at the same
depth, and at 1,000,000 where the value is a struct with a list of itself in
it. Both keep what is still to be done on a list now, `==` past 256 levels.
Freeing such a value had it too, where a deep recursion had left it little
stack: 4,500,000 deep, 1.4 GB, freed below 36,000 calls. What a struct, a
variant or a closure holds is freed off a list past 256 levels now. A native build
answers `==` at any depth and stops with the clause's panic where the text of
a value nests past its stack.

```
type L = | Nil | Cons(h: i64, t: L)

fn main() {
    var l = Nil
    for i in 0..3000000 {
        l = Cons(i, l)
    }
    print("{l == l}")
}
```

**A recursion between the Rust interpreter's stack and 100,000 calls runs
under the Grasm command and is refused by the Rust one -- *a difference
[E-RECURSION-DEPTH] allows*.** The Rust interpreter stops a recursion at
100,000 calls or when its 448 MiB of stack run out, and for every shape
measured the stack comes first: 41,941 calls of `1 + depth(n - 1)` (41,943
under `test`), 36,653 of `d(n - 1)` as a statement, 42,426 through a `map`,
29,775 through a closure argument. The bound depends on its frames' sizes.
The Grasm command keeps the reference's own count, 100,000, and refuses
past it in the same words and status, so a recursion in between runs under
it; `scripts/fixtures/stack/window-50000.gr`, counted by `clidiff`'s
`stack` section. The clause guarantees 10,000 and leaves the bound to the
implementation (the coordinator's decision, §6.23).

**Inside a task, the Grasm command's recursion stops at 10,999 calls --
*a difference [E-RECURSION-DEPTH] allows*.** A task of a `concurrent` block
runs on a host task, and goes deeper than one host stack holds on spare
host stacks of its block, made when the block starts, 21 of them, 500
calls each, shared by the block's tasks, and only for a program that may
recurse (§6.23, the coordinator's decision (b)); past them the recursion is
refused in the reference's words: 500 calls on the task's own stack and 500
on each spare, both stages alike. 21 is the largest of the counts measured
(21, 50, 100, 200) that kept every real task program within 10% of the old
command on both stages (the coordinator's rule; §6.23). The Rust
interpreter's task has the same stack as its main thread (41,941 calls of
`1 + depth(n - 1)`), so a recursion between the two runs there and is
refused here.
`scripts/fixtures/stack/task-past.gr`, counted by `clidiff`'s `stack`
section.

**Both runtimes report a failed name lookup as `ENOENT` -- *closed 2026-12-26
for 1.1.2 in the Rust command, was S1 (marked S3 until then); the Grasm
toolchain's part is its own entry (S9 part three, above)*.** `tcp_connect` to a name that does not
resolve answers `IoFailed("No such file or directory")` from a native
program, built by either toolchain: `grasm_sys` and `compiler/rt/src/net.gr`
turn any `getaddrinfo` failure into `ENOENT` and drop the code
`getaddrinfo` returned, so a program cannot tell an unknown host from a
missing file. The Rust interpreter, on `std`, says "failed to lookup
address information: nodename nor servname provided, or not known". The
Grasm command's `run`, on the runtime, says "No such file or directory" (with
" (os error 2)" until [L-LIB-IO]'s clarification of 2026-12-01): the one
`IoFailed` text the two commands still word otherwise,
counted by `clidiff`'s `journal` section and held to one
(`spec/conformance/L-LIB-NET.gr`). The fix belongs to the Grasm runtime,
at or after S9 (the coordinator's decision, §6.23).

Measured again 2026-12-01, after [L-LIB-IO]'s clarification (docs/self-hosting.md
§6.34): the Rust `grasm run` and its bundle print `IoFailed(failed to lookup
address information: nodename nor servname provided, or not known)`, `std`'s
words for `getaddrinfo`'s code (from `gai_strerror`, not `strerror`, so
there is no " (os error N)" to drop); the Rust native build, the Grasm `grasm
run`, its bundle and its native build all print `IoFailed(No such file or
directory)`. The coordinator's decision, 2026-12-02: in the Rust command,
`run` and the bundle printing `getaddrinfo`'s words where the native build
prints `ENOENT`'s stays S3 and goes with the crates at part six (decision
(11) of §6.31), and `clidiff`'s one-record exemption stays as it is, its cap
included; the Grasm toolchain's engines, which agree on words that are not
the system's description of the failure, are an entry of their own (in
the S9 part three section).

Closed on 2026-12-26: the Rust runtime words it as `grasm run` does, from
`getaddrinfo`'s own code, wherever a name is resolved. Two differences went
with it. An empty host was this machine to a native build, since the resolver
was asked for the port as well, and is a failed lookup now; and
`tcp_listen_on("localhost", p)` tried the first of the two addresses only, so
it failed with `p` taken there where `grasm run` listened on the other.

```
fn main() / {io, net} {
    match tcp_connect("no.such.host.invalid", 80) {
        Ok(_) -> print("connected")
        Err(e) -> print("{e}")
    }
}
```

## Found on 2026-11-15 by S8 part five (`lsp`, `dap` and the journal)

Found while measuring what the Rust `grasm lsp`, `grasm dap` and the
journal answer on the corpus, before the Grasm command took them over
(docs/self-hosting.md §6.22). The Grasm command copies each, so the two
stay comparable byte for byte (`scripts/clidiff.sh`), and none is fixed in
Rust. Severities are the coordinator's (2026-11-15) but for the dropped
diagnostic, rated S3 here for the reason the coordinator gave the first
two: it quietly gives the wrong answer.

**The debug adapter runs a program without the checker's facts -- *closed
2026-12-26 for 1.1.2, was S2, in the Rust command only*.** `grasm_dap::serve` made its interpreter with `Interp::new_program`
and never handed it what `grasm run` hands it from the checker
(`set_float_literals`, `set_narrow_ints`, `set_mem_ops`, `set_c_facts`,
`set_ok_wrapped`, `set_field_calls`, `set_interfaces`,
`set_fallible_closures`, `set_float_sums`; `crates/grasm_interp/src/lib.rs`).
So under `grasm dap` a program computed otherwise than under `grasm run`:
an integer literal a `[f64]` stores stays an integer, a `u8` does not wrap,
a `u64` is signed, `call_c` and raw memory are "not resolved", and an
actor's methods called from a task panic (`spec/conformance/E-ACTOR.gr`
ends 101 at its first `go`). Measured 2026-11-15:

```
fn main() {
    var xs: [f64] = []
    xs.push(3)
    print(xs)
    let b: u8 = 250
    print(b + 10)
    let u: u64 = 18446744073709551615
    print(u / 2)
}
```

prints `[3.0]`, `4` and `9223372036854775807` under `grasm run`, and `[3]`,
`260` and `0` as `output` events under `grasm dap`; its variables pane shows
`u` as an `i64` holding `-1`. Rated S2 by the coordinator (2026-11-15; the
owner may move it): a debugger that computes other values than `run`, with
no error, blocks a release. Not copied: the Grasm adapter runs the program
as `grasm run` does, since TIR carries the facts the Rust adapter drops and
undoing them would mean another interpreter; `clidiff` holds a session where
the Rust adapter prints or ends otherwise than `grasm run` to `grasm run`
instead, and counts it; a session that differs only in the variables pane (a
`u64` shown as an `i64`) is a counted and printed exception, the Grasm
adapter showing the right type and value (docs/self-hosting.md §6.22).
Confirmed 2026-12-01 (§6.34): the Rust adapter reports `[3]`, `260`, `0`
and the stage-2 adapter `[3.0]`, `4`, `9223372036854775807`, as `grasm run`.
It was to go with the crates at part six (the coordinator's decision (F8)).

Closed on 2026-12-26, since 1.1.2 ships the Rust command and an S2 holds a
release back: `Interp::new_program` asks for the checker's result and takes
every fact from it, so an interpreter without them does not compile. The
seven other places that listed them had the same nine each. The Rust adapter
and the stage-2 one now answer `E-ACTOR`, `L-LIB-MEM` and `L-LIB-CALL-C` byte
for byte alike, stepped 200 times or run through, and `clidiff` lets no
session through for this any more.

**A replay that ends with records unread says nothing -- *open, S3*.**
docs/replay.md: "A replay that ends with records unread says so". It does
not: `grasm_journal::check_exhausted` exists and nothing calls it, so a
replay that stopped short of the recorded run passes for a whole one.

```
$ printf 'fn main() / {io} {\n  print(now_millis() > 0)\n  print(now_millis() > 0)\n}\n' > two.gr
$ printf 'fn main() / {io} {\n  print(now_millis() > 0)\n}\n' > one.gr
$ GRASM_RECORD=two.jrnl grasm run two.gr >/dev/null
$ GRASM_REPLAY=two.jrnl grasm run one.gr; echo "exit $?"
true
exit 0
```

**A breakpoint set by another spelling of the path never stops -- *open,
S3*.** `setBreakpoints` answers `verified: true` when any loaded file has
the same *file name*, and stores the path as the client sent it; a stop
compares that path with the loader's spelling exactly. An editor sends an
absolute path, so for a program launched by a relative one the breakpoint
is reported verified and the program runs past it. Reproducer: launch
`pan.gr` (any program with a statement on line 3) with `"program":
"pan.gr"`, after `setBreakpoints` with `"source": {"path":
"/abs/dir/pan.gr"}, "breakpoints": [{"line": 3}]` -- the answer is
`{"line":3,"verified":true}`, and the next event is `exited`.

**Positions are byte offsets, not UTF-16 code units -- *open, S3*.** The
language server reads a position's `character` as a byte offset into the
line (`Doc::offset_at`, "for ASCII sources ... the same") and writes every
range's `character` as a byte column; the protocol counts UTF-16 code
units. On a line with `é` before the cursor, hover and definition look one
character to the right of where the editor points, and every range after
it is drawn one column late per two-byte character.

**A diagnostic at the end of the buffer is dropped -- *open, S3*.** The
server keeps the diagnostics that start *before* the first file's end
(`ds.retain(|d| d.span.start < end)`), so one that starts at the end --
every "expected `}`" of an unclosed block at the end of a file -- is never
shown, and the buffer is reported clean:

```
didOpen file://e.gr  "fn main() {\n  print(1)\n"
-> {"method":"textDocument/publishDiagnostics","params":{"diagnostics":[],"uri":"file://e.gr"}}
```

(`grasm check` of the same text reports the error.) In a source bundle,
whose first file is its first module, every diagnostic past that module is
dropped the same way.

**`grasm run` never gives a closed socket's handle out again, where a
native build does -- *closed 2026-12-26 for 1.1.2, was S1 (marked S3 until
then), the Rust command only*.** The Rust interpreter kept its sockets in
a list it only pushed to (`self.sockets.push`,
`crates/grasm_interp/src/interp.rs` lines 1330 to 1429), so after a
`net_close` the next socket got a new handle; the Rust runtime and the
Grasm one take the lowest free handle (`crates/grasm_rt/src/lib.rs`, a
`BinaryHeap` of free ones; `compiler/rt/src/net.gr`). The interpreter's own
comment says the two "keep the same table shape so a handle means the same
thing". Measured 2026-11-17:

```
fn main() / {net, io} {
    let a = tcp_listen(0) ?? -1
    net_close(a)
    let b = tcp_listen(0) ?? -1
    print("first {a}, second {b}")
}
```

printed `first 0, second 1` under the Rust `grasm run` and `first 0, second
0` built with `--native`, and under the Grasm command's `grasm run`, whose
interpreter has its sockets from the runtime it runs on. Rated S3 by the
coordinator (2026-11-17; the owner may move it): a value a program can see
differs between `run` and `--native` with no error. Not copied: no corpus
program prints a handle after a `net_close`, but a journal records the
handles (`spec/conformance/L-LIB-NET-WORKERS.gr` recorded `Ok(3)` by Rust
where the Grasm command records `Ok(0)`), so `clidiff`'s journal comparison
counts and prints a journal that differs only in socket handles after the
run's first `net_close`, as one renumbering (`scripts/lib/jnorm.py`; the
coordinator's decision, docs/self-hosting.md §6.22), and `clicontrols`'
`net-handle` holds that a handle differing before any `net_close` is still
caught.

Closed on 2026-12-26: by docs/release-scope.md a value that differs between
`run` and a native build is S1. The interpreter takes the lowest free handle
too, and `clidiff` lets no journal through for it. With it, in the
interpreter and in the Rust runtime: a listener that a `net_wait` had found
ready and that was closed before its `tcp_accept` left that word behind, and
the next listener to get its handle was not waited on: `tcp_accept` on it
answered "no connection is waiting". Nothing says what a handle's number is,
and [L-LIB-NET] now says that it means nothing.

**`😀` in a request reads as two U+FFFD -- *open, S4*.** Both
servers' JSON reader (`json.rs`, one copy in each crate) decodes `\u`
four digits at a time and has no surrogate pairs, so a character outside
the Basic Multilingual Plane escaped as JSON escapes it becomes two
replacement characters; the same character sent as UTF-8 is read right. It
also takes `\u+041` as `A` (`u32::from_str_radix` accepts a sign).

**An unparsable `Content-Length` after a good one -- *open, S4*.** The
language server sets the length from every `Content-Length:` header and an
unparsable value sets it to none, so `Content-Length: 5` then
`Content-Length: x` reads no body, and the five bytes are read as headers;
the adapter stops with `dap error: bad Content-Length:  x` (two spaces:
the value keeps its leading one).

**`terminate` and `disconnect` do not stop the program -- *open, S4*.**
Both answer success and stop *stopping*; the program runs on to its end
unsupervised, its output still sent as events. The capability is
advertised as `supportsTerminateRequest`.

**The adapter overflows its own stack and aborts -- *closed 2026-12-26 for
1.1.2, was S1 (marked S4 until then), the Rust command only*.** Under
`grasm dap` a program that recurses without end did not reach the
interpreter's depth check: `serve` ran the interpreter on the thread's
own stack, not the deep one `grasm run` gives it, and the process died
with "thread '<unknown>' has overflowed its stack", SIGABRT, exit 134,
mid-protocol. `spec/conformance/E-PANIC-TRACE.gr` did it in a stepping
session; `grasm run` reports `panic: stack overflow: recursion too deep`.
`serve` runs on the deep stack now, and the session ends with exit 101 and
the trace.

**The adapter does not say a panic's message -- *open, S4, both commands*
(2026-12-26).** A program that panics under `grasm dap` ends with its trace
as an `output` event and exit 101; the line `panic: ...` that `grasm run`
writes is in neither the events nor the adapter's standard error.

**The adapter does not resolve registry packages -- *open, S4*.**
`launch` loads with `load_from_disk`, without the registry walk `run`,
`check` and `build` make, so `examples/registry/app/src/main.gr` launches
as "`...` has errors: cannot load module ..." while `grasm run` runs it.

## Found on 2026-11-14 by S8 part four (the toolchain's one TOML reader)

The Rust toolchain reads manifests and lockfiles with `grasm_pkg::toml`, a
line-at-a-time reader of a TOML subset ("anything outside that is a clear
error rather than a silent misparse"). Fuzzed against Python's `tomllib`
(`scripts/tomldiff.sh`, `scripts/lib/tomlfuzz.py`, 1,500 manifest-shaped
files), it refuses valid TOML outside its subset -- floats, inline tables,
arrays across lines, literal strings, dates, `0x` and `1_000` integers,
nested arrays -- as it documents, and misreads in the ways below. The Grasm
toolchain's reader, `packages/toml`, is the same reader line for line
(docs/self-hosting.md §6.21, the owner's decision of 2026-11-14), so each is
reproduced there and the two stay comparable; `tomldiff` counts every file
on which they part from `tomllib` by a cause recorded here
(`scripts/lib/tomlclass.py`) and fails on one it cannot explain. All are
fixed in `packages/toml` at the S9 cutover, when the Rust reader is gone and
nothing holds the toolchain to it; none is fixed in Rust.

**A string is cut at an escaped quote followed by `#` -- *open, S3*.** The
comment cut (`strip_comment`) and the array split (`split_top_level`) turn
"inside a string" on and off at every `"`, escaped or not, so the `\"` of a
valid string ends it for them. A `#` after it starts a comment, and what is
left still begins and ends with a quote, so a value changes without an
error:

```
[server]
k = "a\"#b"
```

`grasm toml` -- and a program reading its configuration with
`packages/toml` -- reads `server.k` as `a\` (one backslash); `tomllib`
reads `a"#b`. In a manifest every key that could hold such a string is
checked after it is read, so there the cut surfaces as a misleading refusal:
`entry = "src/a\"#b.gr"` is refused because `` `src/a\` `` is not a `.gr`
file. In an array the same quote splits an item: `k = ["a\", \"b"]` is
refused (`cannot parse value`) where it is one string, `a", "b`.

**`\u`, `\U`, `\b`, `\f` and `\r` are not undone, nor an unknown escape
refused -- *open, S3*.** `unescape` knows `\n`, `\t`, `\"` and `\\` and keeps
any other escape as written: `k = "\u0041"` is the six characters
`\u0041`, not `A`; `k = "a\rb"` keeps the backslash. TOML refuses an escape
it does not define (`k = "\q"`); this reader keeps it.

**A multi-line string on one line is read with its quotes -- *open, S3*.**
`k = """x"""` starts and ends with `"`, so it is the string `""x""`;
`tomllib` reads `x`. Across lines, `k = """` is the string `"` and the lines
after it are read as keys, so the file is refused at a later line.

**Text after a string is taken into it -- *open, S3*.** A value that begins
and ends with `"` is a string whatever is between: `k = "a" "b"` is
`a" "b`, `k = "x"y"` is `x"y`. TOML refuses both.

**Other files TOML refuses are read -- *open, S4*.** A key with a space in
it (`a key = 1`, the key `a key`), an integer with a leading zero (`k = 007`,
7), a table name with an empty part (`[dependencies.]`, a table named
`dependencies.`, which a manifest then refuses as an unknown table). Each is
read with a value no TOML reader would give, but no manifest key takes it
silently.

**Quotes and spaces in a table name or key are kept -- *open, S4*.** A
header is the text between its brackets, trimmed: `[a."b.c"]` is the table
`a."b.c"` (TOML: `a` -> `b.c`), `[ dependencies . y ]` the table
`dependencies . y`, and a key loses only double quotes: `'lit' = 1` is the
key `'lit'`. In a manifest each is then refused as an unknown table or key,
or a dependency whose name does not match its package's.

**The Rust loader reads a dependency's path a second way -- *open, S4*.**
Beside `grasm_pkg::toml`, `loader.rs` reads a manifest line by line for a
package's dependencies, its entry and `runtime` (`package_dependencies`,
`package_entry`, `runtime_package`): the line cut at its first `#`, quotes
trimmed, no escape undone, and the first `entry =` on any line taken. So a
dependency's path with a `#` in it is resolved to one directory and loaded
from another:

```
app/grasm.toml     [package] name = "app" ... [dependencies.mid] path = "../mid"
mid/grasm.toml     [package] name = "mid" ... [dependencies.lib] path = "../lib#2"
lib#2/grasm.toml   [package] name = "lib" ...
mid/src/main.gr    import lib  (and `pub fn g` calling `lib.f()`)
```

`grasm check app/src/main.gr` says ``cannot load module `lib` `` and looked
in `lib/src/main.gr`, though the graph resolves. The Grasm loader asks the
same questions of the one reader's document (§6.21), so it loads `lib#2` and
accepts the program: a difference between the two toolchains, kept by
decision rather than reproduced, because reproducing it would mean a second
TOML reader. The fix in Rust is the loader asking `Manifest::load`.

## Found on 2026-11-13 by S8 part three (`doc`, `api` and the bundle in Grasm)

**`grasm doc` takes a fence or a hidden line behind any whitespace -- *open,
S4*.** `without_hidden_lines` and `fenced_blocks` (`grasm_sema::docs`) ask
`line.trim_start()` whether a doc line starts a fence (```` ``` ````) or is
a hidden setup line (`# `), and Rust's `trim_start` takes any amount of any
Unicode whitespace -- a no-break space (U+00A0), an em space (U+2003), five
spaces. CommonMark opens a fence behind at most three spaces (U+0020), and
reads a line behind four as an indented code block. So `grasm doc` hides
lines a Markdown reader sees as prose or as an indented block, and `grasm
test` runs as an example what a reader does not see as code:

```
/// Adds.
///
/// \u{a0}```
/// \u{a0}# let hidden = 1
/// shown()
/// \u{2003}```
///
///      ```
///      # also hidden
///      ```
pub fn add(a: i64, b: i64) -> i64 {
    a + b
}

fn main() {
    print("{add(1, 2)}")
}
```

(`\u{a0}` and `\u{2003}` stand for the characters themselves.) `grasm doc`
keeps the fence lines and drops `let hidden = 1` and `# also hidden`. The
Grasm `grasm doc` (§6.20) trims as Rust's does (gfmt's `ws_len`, Rust's
`char::is_whitespace`), so the two stay comparable and are fixed together;
the fix is to take a fence and a hidden line behind at most three spaces,
in the renderer and in the example runner alike.

## Found on 2026-11-05 by S8 part two (`fmt`, `lint`, `test` and `bench` in Grasm)

**`grasm bench` pads the name column by bytes -- *open, S4*.** The width is
the longest name's length in bytes (`r.name.len()`), and `format!`'s `{:<w$}`
pads to that many characters, so a name with non-ASCII characters widens the
column by its extra bytes. Nothing is misaligned -- every name is padded to
the same width -- but the column is wider than the longest name:

```
bench "été" { let x = 1 }
bench "ab" { let y = 2 }

fn main() {
}
```

`grasm bench` prints `été` and `ab` each followed by five columns' worth of
name and padding (`été  ` and `ab   `) before the two separating spaces,
where three would hold the longest name. The Grasm command (§6.19) pads the
same way, so the two stay comparable and are fixed together; the fix is to
count `r.name.chars()`.

**The Grasm `grasm test` ended on a panic inside a `concurrent` task --
*closed, 2026-11-19*.** Closed by S8 part six (docs/self-hosting.md §6.23):
the TIR interpreter schedules a block's tasks itself, as the reference
does, so a task's panic ends its block and is the test's failure, and the
next test runs; `scripts/fixtures/sched/panics.gr` in `clidiff`'s
`schedules` section. As it was: The Rust runner reports a test whose task panics as failed
and goes on to the next; the TIR interpreter runs a program's tasks as the
host's own tasks, whose scheduler cannot abort a task's siblings as
[E-TASK-PANIC] asks, so there the panic stays the host's: `panic: <message>`
on stderr and exit 101, the tests after it not run. Accepted as a
difference by the coordinator (§6.19, decision (3)); it goes with a
scheduler of the interpreter's own, which `--schedules` needs too.

```
test "a task panics" {
    concurrent {
        go { panic("boom") }
    }
}

test "after" {
    assert(true)
}

fn main() {
}
```

**The Grasm `grasm test` ended on a panic the runtime's channel operations
raise -- *closed, 2026-11-19*.** Closed with the one above: the program's
channels are the interpreter's, and their panics and a deadlock are a
test's failure in the reference's words. As it was: The TIR interpreter's
channels are the host runtime's, so sending on or closing a closed channel,
and a channel operation outside every task that would have to wait, panic
in the host, where the Rust runner reports the test failed and goes on.
Found by running `spec/conformance/E-CHANNEL.gr` and `E-DEADLOCK.gr` with a
`test "main" { main() }` appended (2026-11-05): `grasm test` says `test
"main" ... FAILED: send on a closed channel` and `... FAILED: deadlock: every
task is waiting on a channel, and nothing left can send or receive`; the
Grasm command `panic: ...` and 101. It is the same cause as the one above --
the interpreter's channels and tasks are the host's -- and goes with it:
accepted as a difference by the coordinator (2026-11-05, §6.19, with
decision (3)); its fix is a scheduler of the TIR interpreter's own.

**The Grasm `grasm test` ended when the TIR interpreter's own stack ran out
-- *closed, 2026-11-19*.** Closed by S8 part six (§6.23): a value is
printed and compared with stacks of the walk's own, an operator or `else
if` chain is read and evaluated on a fresh host stack every 400 levels, and
a task recurses on spare host stacks; what is left is the bound a task's
spare stacks set, below (§6.23). As it was: The interpreter stops a program's recursion at
100,000 calls with the panic every engine words the same way, and that panic
is a test's failure under `test`; but a recursion of the interpreter's that
the program's depth does not count (a value nested deep enough to exhaust a
host walk over it) ends the process on the host's stack, where the Rust
runner, on its 256 MiB stack, may go on. Accepted with the one above (§6.19,
decision (3)).

## Found on 2026-11-05 by b62diff (Ruby's Date, against Ruby 2.6)

- **Ruby 2.6's `Date` gives one day two calendar dates in the reform's gap
  (open, Ruby's; excluded, not copied).** With the reform at the earliest
  day Ruby takes, 2298874 (Julian 1581-12-22, Gregorian 1582-01-01),
  `Date.civil(1581, 12, 26, 2298874)` is accepted -- `Date.valid_civil?`
  says true, since a year before 1582 is always taken as Julian -- and Ruby
  keeps the fields it was given: `#<Date: 1581-12-26 ((2298878j,...` .
  `Date.jd(2298878, 2298874)`, the same day, is `1582-01-05`. Whatever reads
  the kept fields follows the first: `>> -23` gives 1580-01-26 from the
  civil date and 1580-02-05 from the jd one. `packages/rubydate` derives
  every field from the day number, so it answers as `Date.jd` does.
  Reproducer: `ruby -rdate -e 'p Date.civil(1581,12,26,2298874) >> -23,
  Date.jd(2298878,2298874) >> -23'`. Found once in 72,000 lines
  (SEED=757648692); `scripts/b62_diff.py` no longer draws a civil date in
  that window under that reform (1581-12-22 to 31, days -10 to -1 of
  December).

## Found on 2026-11-03 by S8 part one (the `grasm` command in Grasm)

**An `IoFailed` reads differently under `grasm run` and in a native binary
-- *closed 2026-12-01, S1*.** The interpreter fills `IoFailed` with Rust's `io::Error` as
it displays, the system's message and its number; the runtime, Rust's and
the one in Grasm alike, with the system's message alone. A program that
prints the error prints two different lines:

```
fn main() {
    match read_bytes("/") {
        Ok(_) -> print("read")
        Err(e) -> print("{e}")
    }
}
```

`grasm run` prints `IoFailed(Is a directory (os error 21))`; `grasm build
--native` and the executable print `IoFailed(Is a directory)`. Every
system error does it -- `Permission denied (os error 13)` against
`Permission denied`, `No such file or directory (os error 2)` against the
plain words where a write's directory is missing -- while `NotFound(path)`
reads the same in both. It is a disagreement between the engines that
[E-PANIC-TRACE] does not license, so S1; `difftest` has not reported it, so
no corpus program it compares prints one. The TIR interpreter, a native
program, printed the runtime's text, so the Grasm `grasm run` (§6.17)
answered as the native build does and not as the Rust `grasm run`; since S8
part six (§6.23, 2026-11-19) it words an `IoFailed` as the Rust interpreter
does, the system's message and " (os error N)" (`scripts/fixtures/io`), but
for a failed name lookup (below, in the part-six section). Not fixed: which
text is right is the specification's to say first ([L-LIB-IO] names the
variants, not their text).

Closed on 2026-12-01 by S9 part three (docs/self-hosting.md §6.34). The
owner chose the system's message alone: [L-LIB-IO] now says an
`IoFailed`'s text is the operating system's description of the failure and
nothing else, the same under `grasm run`, a bundle and a native build (a
clarification of a stable clause, `docs/spec-history.md`). The interpreters
changed, no runtime did: `tools/tirinterp` no longer appends " (os error
N)" (`os_words` deleted), and the Rust interpreter drops `std`'s suffix
(`os_words` in `crates/grasm_interp`), since `clidiff` holds the Grasm
command to the Rust one. The program above prints `IoFailed(Is a
directory)` under `grasm run`, its bundle and its native build, with both
commands; `hostcheck` asserts that one line from all three on each of the
four hosts, and `clicontrols`' `iofailed-old` plants the suffix back and is
caught. The command's own words for a source it cannot read keep the Rust
command's form ("cannot read `x.gr`: No such file or directory (os error
2)"): they are not an `IoFailed`.

## Found on 2026-11-02 by S7 part one (the x86-64 encoder)

**`grasm fmt` drops the space before the brace of a multi-line `if` in a
`let` whose condition ends in a capitalised name -- *open, S4*.** The
formatted text still parses as the same `if` and runs the same, so nothing
but the look of the code is wrong, and `fmttest` passes the formatter's own
output; it showed in `compiler/x86_64/src/mach.gr`, whose condition was
`m <= X_XCHG64`, and that code was rewritten as statements. A one-line `if`,
an `if` statement and a lower-case name are formatted correctly:

```
let X_A = 3

fn f(m: i64) -> i64 {
    let j = if m == X_A {     // grasm fmt writes `if m == X_A{`
        7
    } else {
        8
    }
    j
}
```

The formatter seems to read `X_A {` as the start of a struct literal, as the
parser may not in a condition; not investigated further, since the Rust
toolchain is not changed during S7.

## Found on 2026-11-01 by S6 (the compiler built by itself)

S6 built the Grasm compiler with itself and found it a fixed point at the
first attempt (docs/self-hosting.md §6.14): nothing failed to compile, link
or run, and no artifact differed between stages or between two builds of one.
What it found is one thing an artifact carries that §3's "no paths" says it
should not.

**An object names the directory it was compiled in -- *closed, 2026-12-01,
in compiler/s3*.** Closed by S9 part two (docs/self-hosting.md §6.33,
decision (R1)): `s3` writes the compile directory as `.`, whatever the
directory. The runtime object built from two directories was 555,424 and
555,432 bytes before, different from byte 65 on; with the directory written
as `.`, 555,384 bytes from each and the same bytes, no path in them, and
`dwarfdump --verify` "No errors." (§6.33). `reproarchive` holds it: the
release built from two directories is the same bytes, `rt.o` included, and
its `comp-dir` control, `s3` writing `$PWD` again, is caught. As it was found: `s3` writes `$PWD` into every object as DWARF's compile
directory (`DW_AT_comp_dir`), so one TIR compiled in two directories makes two
objects that differ in that string and in every offset after it:

```
cd /a/grasm && s3 p.tir -o /tmp/1.o
cd /b/grasm && s3 p.tir -o /tmp/2.o     # same p.tir, same sources
cmp /tmp/1.o /tmp/2.o                   # differ, in __debug_str
```

The executables do not carry it -- the linker writes no debug map -- so stage
2 built from a copy of the sources at another path has the same four
executables and the same TIR, and objects that differ only there; the
`fixpoint` and `stagediff` gates build every stage from the checkout's root
for this reason. Two builders in two directories get the same programs and
not the same objects. The poisoned runtime's object, built from a copy of
`compiler/rt`, carries that copy's path the same way, in its TIR's file
lines too. The fix is a compile directory the build names rather than the
process's (`-fdebug-prefix-map`'s job in clang), with `objtest`'s line-table
checks run against it; not done in S6, which changes no output of the
compiler.

## Found on 2026-10-31 by S2 part three (the diagnostics in Grasm)

Each was found by holding `front check` to `grasm check` byte for byte
(`diagdiff`, `fuzz_diag`). All but one are in the Rust frontend, which S2
does not change, and none is fixed there: where its output is deterministic
the Grasm frontend reproduces it, so the two stay comparable and are fixed
together, and the one that is not deterministic it cannot reproduce. The
other is in `compiler/front` itself.

**A `^` chain is not charged to the nesting cap, and a long one aborts
`grasm check` -- *closed 2026-12-01, S1*.** [G-NEST-LIMIT] counts a folded operator as one
level and promises a diagnostic past the cap, never a crash. The Rust parser
charges a `??` chain ("code is nested too deeply" past 2048) and does not
charge a `^` chain or an `else if` chain, which it parses in a loop: `let x =
2 ^ 2 ^ ... ^ 2` with 6,000 terms is accepted, and with 100,000 `grasm check`
dies with "fatal runtime error: stack overflow, aborting" (exit 134) --
`grasm ast` parses it, so it is the checker's recursion down the right-nested
tree that exhausts the 256 MiB stack, somewhere between 50,000 terms (still
accepted) and 100,000. An `else if` chain of 100,000 is checked. The Grasm
parser makes the same decisions, so it accepts both chains too, and
`compiler/front` checks the 100,000-term chain: `front check` says `ok`, or
the program's own diagnostics, where `grasm check` aborts (next entry).

S9 part three (docs/self-hosting.md §6.34) found it was not gone from the
Grasm toolchain, as §6.31 had read it from `check` alone: at 100,000 terms
the stage-2 `lint` panicked with "stack overflow: recursion too deep" (from
60,000 terms; and on an `else if` chain of 100,000 arms, where the Rust
`lint` answers), and `build --native` panicked with "a builder would need
more memory than one can hold" -- it compiled the indented TIR, which grows
with the square of the depth, about 20 GB here. Closed 2026-12-01 by three
changes. Both parsers charge a `^` a level, at the `^`, as [G-NEST-LIMIT]
says a folded operator is charged, so a chain past the cap (about 2,040
terms in `main`) is "code is nested too deeply" from both commands before
any pass reads it; `lint`'s walks take a binary operator's right operand and
an `else if` in a loop; and the native build compiles the flat TIR `grasm
run` reads, the same tree to the backend (the 650 corpus objects the same
bytes either way). `deepshape`'s first run then found an `else if` chain of
20,000 arms -- which the cap does not charge -- panicking the backend with
"stack overflow: recursion too deep" (10,000 built; the Rust command builds
100,000): `compiler/mir`'s `lower_if` lowered each `else if` by recursion,
and now loops, closing the joins innermost first, to the same instructions
in the same order. `deepshape` holds it: seven deep
shapes at 1,000 to 100,000 terms through `check`, `lint`, `fmt`, `run` and
`build --native` of the stage-2 command and the Rust `check`, each answered
or capped, with a control that removes the charge and is caught;
`diagdiff` and `fuzz_front` expect the diagnostic for every `^` chain past
the cap.

**`compiler/front` exhausted its recursion budget on a long `^` or `else if`
chain -- *closed, S1, in compiler/front*.** The checker recursed down a
right-nested `^` chain and down an `else if` chain as the Rust one does, and
a native Grasm thread stops a recursion 6 MiB down ([E-RECURSION-DEPTH]), so
`front check` and `front tir` panicked with "stack overflow: recursion too
deep" (exit 101) on a `^` chain of about 3,700 terms or more (3,500 was
checked, 4,000 was not) and an `else if` chain of a few thousand (4,000 with a
bound condition was checked, 6,000 was not), where `grasm check` accepts them.
Found by `fuzz_diag`'s run at 22,000 programs (seed 101): two copies of one
6,000-term `^` chain from `fuzz_front`'s deep generator. The parser and the
AST builder iterate these shapes (§6.8); the checker's binary operators and
`if` did not, and the effect pass's walks survived 6,000 terms and overflowed
at 20,000.

Closed 2026-11-01 without touching the cap or the thread's stack. `infer_expr`
and `check_expr` hand an arithmetic operator and an `if` to `sema.spine`, which
makes the same calls in the same order with the right operand or the `else if`
on a work stack and the rest of the node's work in a frame; `emit.expr` does
the same for TIR, and `emit.write` prints the node tree from a stack; and every
other walk `front check` and `front tir` make over an expression (the effect
rows and the effect pass, the ceilings' effect sites, the checker's predicates
on branches) walks the right operand and the `else if` in a loop. `front
check` now agrees with `grasm check` on both chains at 6,000, 20,000, 50,000
and 100,000 terms (the `^` chain at 100,000 excepted, where `grasm check`
aborts and `front check` answers), in fifteen positions -- a binding, a
function's last expression, a `return`, an argument, an interpolation, a
fallible function, a closure, a `while` condition, a `parallel` block, a test,
a constant, a `match` arm, a float chain, an annotated binding, a type error
-- and `front tir` with `grasm tir` at 3,000 and 6,000 terms (both) and
20,000 (`^`). `diagdiff` holds both chains at 6,000, 20,000 and 50,000, and
their TIR at 6,000.

**`front tir` printed nothing for a TIR of 4.0 GB -- *closed 2026-12-01,
S1, in both runtimes*.** An `else if` chain of 20,000 terms has a TIR of 4,003,372,658
bytes -- each level is indented one step further, so the text grows with the
square of the chain -- which `grasm tir` prints, and `front tir` printed one
empty line and exited 0. The `^` chain of 20,000 (about 800 MB) is printed
alike by both. Not investigated: the likely place is a string past 2^31 bytes
in `cmd_tir`'s copies or in the runtime's output. The gates compare TIR up to
361 MB.

S9 part three found the cause (docs/self-hosting.md §6.34), and it was
wider than `front tir`: macOS refuses a `read`, `write` or `send` whose
count is above `INT_MAX` with `EINVAL`, and both runtimes handed the whole
length to one call. So a `print` or `eprint` of 2^31 bytes or more wrote
nothing at all and exited 0, and a `write_file`, `write_bytes`,
`append_bytes` of that much, or a `read_bytes_at` asking for it, failed
with `IoFailed(Invalid argument)` -- in the native build of either command
and under the stage-2 `grasm run`, while the Rust `grasm run`, on `std`,
which caps each call, was right (measured: a `print` of 2,147,483,647
bytes came out whole, of 2,147,483,648 one byte, the newline). `cmd_tir`
prints the TIR in one `print`, in `compiler/front` and in the stage-2 `grasm
tir` alike. Linux moves at most 0x7ffff000 bytes a call and says so, and
the loops continue. Closed 2026-12-01: each call in `compiler/rt` asks for
at most 1 GiB (`sys.rw_chunk`), and in `grasm_sys` the same
(`RW_CHUNK`). `bigio` holds it: the six operations at 2^31 - 1, 2^31 and
2^31 + 1 bytes under the stage-2 `run`, its native build and the Rust
native build, with a control that removes the cap and is caught; on the
Mac, and on CI's Linux runners.



**A caret is placed by bytes on a line of characters -- *open, S4*.**

```
fn main() {
    let s = "héllo" + nope + "wörld" + also
}
```

`grasm check` reports `nope` at column 24 and `also` at 42 -- byte columns --
and pads the caret line with that many spaces, so the first caret sits one
column right of `nope` and the second two right of `also`; and the carets are
capped by the characters left on the line after a byte column, so `also`, at
the end of the line, gets two carets for four letters. `Diagnostic::render`
mixes the two units: `LineIndex::line_col` counts bytes and `window` cuts and
counts characters. On a line longer than 120 characters the window is cut by
characters around a byte column, so with forty two-byte characters before
the span the caret lands forty columns past it. The quoted line also keeps a
tab, under a pad of spaces, and a `\r` before its end. The Grasm frontend
renders all of it the same way.

**"did you mean" lists its candidates in a different order on every run --
*open, S4*.** With `pub fn helper()` in each of `alpha.gr`, `beta.gr`,
`gamma.gr` and `delta.gr`:

```
import alpha
import beta
import gamma
import delta
fn main() {
    print(helper())
}
```

eight runs of `grasm check` gave seven orders of `` `alpha.helper` or
`beta.helper` or ... `` in the help of "unknown name `helper`". The
candidates come from the module's import table, a `HashMap`. The Grasm
frontend lists them by alias; with one candidate the two agree, and with two
or more no byte-for-byte comparison can be made. No program in the
repository, the Rust test suites or the fuzzers' output has two; an edit
`clidiff`'s `lspedit` section makes does (a function of
`packages/regression` renamed, 2026-11-27), and there the two servers'
answers are compared with the candidates put in order, and counted
(docs/self-hosting.md §6.27).

**A diagnostic names a type the checker knows as `_` -- *open, S4*.**

```
fn add1(n: i64) -> i64 {
    n + 1
}

fn dbl(n: i64) -> i64 {
    n * 2
}

fn main() {
    let add1 = [dbl, add1]
    let xs = [add1, dbl]
    let y = xs[0](3)
}
```

says "`[_]` is not callable" of a value whose type is `[fn(i64) -> i64]`
(the line before, "expected `[fn(i64) -> i64]`, found `fn(i64) -> i64`",
names it in full). The callee's type is resolved only at its top before it is
displayed, so every variable inside it shows as `_` whether or not it is
bound; "cannot iterate over", "cannot index into" and "`try` applied to a
value that cannot fail" display the same way. Found by `fuzz_diag`, in a
generics program one renamed identifier from well typed. The Grasm frontend
displays these types the same way (`tys.show_shallow`).

**A function with a contract reports its declared row's breach twice --
*open, S4*.**

```
fn loud(n: i64) -> bool {
    print("checking")
    n > 0
}

fn f(n: i64) -> i64 / {}
    requires loud(n)
{
    print("body")
    n
}
```

prints "function `f` performs effect(s) `io` not in its declared row" twice,
at the same span and with the same help, and counts it twice in "N error(s)
found": the function and the body its contracts are lowered around
(`f@body`) each carry the declared row, and each is reported under the
source name. The Grasm frontend reports both.

**"cannot check the capability ceiling" does not say why -- *open, S4*.** A
dependency declaring `capabilities = []` with one source file that does not
parse -- `lib/tests/broken.gr` holding `fn t( {` -- refuses every consumer
with "cannot check the capability ceiling of `lib` — refusing to build
against a dependency whose reach is unknown" and nothing else. The reason,
with the file and its first diagnostic, is computed (`first_failure`,
"`lib/tests/broken.gr` — expected ...") and dropped by
`check_dependency_ceilings`. The Grasm frontend prints the same line.

**A `match` on a value whose type is an error does not bind its arms' names
-- *open, S4*.**

```
fn main() {
    let s = "abc"
    match s.nope() {
        Some(i) -> print("{i + 1}")
        None -> ()
    }
}
```

reports "no method `nope` on `str`" and then "unknown name `i`" with the
help "check the spelling, or declare it with `let` first" -- of a name the
pattern declares. Only the `match` cascades; `for x in nope()` and
`let (a, b) = nope2()` report the unknown function alone. The Grasm frontend
reports both.

## Found on 2026-10-28 by S5 part four (the rest of the runtime, in Grasm)

Each was found while holding the Grasm runtime to the Rust one. The Grasm
runtime kept the first four meanwhile, so the two stayed comparable, and
did the last right. All five were fixed in both runtimes on 2026-10-31, and
fixing the fourth uncovered a sixth, recorded last.

**A `bytes` window written to a socket sends the whole buffer it shares, not
the window -- *closed, S2, in the Rust runtime's `grasm_tcp_write_bytes`
and `grasm_udp_send`*.**

```
fn main() / {io, net} {
    let l = tcp_listen(0) ?? -1
    let c = tcp_connect("127.0.0.1", net_port(l) ?? 0) ?? -1
    let s = tcp_accept(l) ?? -1
    let b = bytes_of([1, 2, 3, 4, 5, 6])
    let _ = tcp_write_bytes(c, b.slice(0, 2)) ?? ()
    print("{tcp_read_bytes(s) ?? bytes_of([])}")
}
```

Prints `0x010203040506`, six bytes for a value two long; `grasm run` and
[L-LIB-NET] say `0x0102`. Both functions send `b.owner` -- the `Arc` of the
buffer every window of it shares -- where every other reader of a `bytes`
value reads `as_slice()`, the window. `udp_send` does the same with a
datagram. Closed 2026-10-31: both send the window (`as_slice()`, and
`window_bytes` in `compiler/rt/src/net.gr`); the reproducer prints `0x0102`
natively on both runtimes, and a cli test holds a TCP write and a datagram
to it. Two bytes too many would have put on the wire whatever else the
buffer held.

**`udp_send` to a host name answers `Invalid argument` when the name's first
address is IPv6 -- *closed, S3, in `grasm_sys::net::resolve`*.**

```
fn main() / {io, net} {
    let u = udp_bind(0) ?? -1
    let p = net_port(u) ?? 0
    print("{udp_send(u, "localhost", p, bytes_of([1])) ?? -1}")
}
```

Prints `-1`, natively and under `grasm run`, which shares `grasm_sys`: the
send fails `IoFailed(Invalid argument)`. `udp_bind` binds IPv4
(`0.0.0.0`), and `udp_send` resolves the destination with a stream hint and
takes the first answer, which on macOS is `::1` for `localhost`; an IPv4
socket cannot send to it. `tcp_connect` tries every address (`connect_to`);
`udp_send` tries one. Closed 2026-10-31: `udp_send` sends to the name's
first IPv4 address (`grasm_sys::net::resolve_for`, and the same choice in
the interpreter and `compiler/rt/src/net.gr`), or its first address when it
has none; the reproducer prints `1` natively on both runtimes and under
`grasm run`.

**A `parallel` block's tasks run on threads with the system's 512 KiB stack,
below the recursion floor's 6 MiB, so a deep recursion in one ends in SIGBUS
rather than the panic [E-RECURSION-DEPTH] promises -- *closed, S1, in the
Rust runtime's `par_words`*.**

```
fn deep(n: i64) -> i64 {
    if n <= 0 { 0 } else { deep(n - 1) + 1 }
}

fn main() / {io, async} {
    var x = 0
    var y = 0
    parallel {
        spawn { x = deep(300000) }
        spawn { y = deep(3) }
    }
    print("{x} {y}")
}
```

A native build exits 138 with nothing on standard error; `grasm run` ends
`panic: stack overflow: recursion too deep`, exit 101. A `par_map`'s
workers get 8 MiB (`WORKER_STACK`, the fix [E-RECURSION-PARALLEL] records);
the tasks of a `parallel` block of independent tasks are started with
`scope.spawn`, which asks for no size. Closed 2026-10-31: each task starts
on a worker's 8 MiB stack in both runtimes (a task that cannot start is a
panic, as `scope.spawn`'s failure was), and its allocations are handed back
when it ends. `deep(300000)` in a task now prints `300000 3`, as on the
main thread; `deep(30000000)` ends in the panic, exit 101, on both
runtimes, where it was SIGBUS.

**After its first spread `par_map` or `par_filter`, a thread runs every
later one on itself alone -- *closed, S4, performance, in the Rust
runtime's `par_words`*.** The calling thread takes chunks too, through the same
`drain` the workers run, which marks the thread as inside a parallel region
(`IN_PARALLEL`) and never unmarks it; `workers_for` then answers 1 on that
thread for good. A program mapping 400 costly elements three times took 74
ms the first time and 388 ms each time after on the Rust runtime (once, at a
load average of 33, on an 8-core machine). The answers are the same either
way. Closed 2026-10-31: the calling thread is unmarked when its share is
done, in `par_words` and `par_filter` and in `compiler/rt/src/par.gr`. The
same program, at a load of 12: 67, 397 and 388 ms before; 71, 77 and 75 ms
after, and 79, 84 and 86 ms on the Grasm runtime.

**The leak check counts a box a `parallel` block's task made, or a
`par_filter` worker made, as never made, so a task's string freed by `main`
is a leak of minus one -- *closed, S3, in the Rust runtime's leak check*.**

```
fn word(n: i64) -> str {
    var s = ""
    for i in 0..n { s = s + "ab" }
    s
}

fn main() / {io, async} {
    var a = ""
    var b = ""
    parallel {
        spawn { a = word(30) }
        spawn { b = word(40) }
    }
    print("{a.len()} {b.len()}")
}
```

Under `GRASM_LEAK_CHECK=1` a native build on the Rust runtime ends `leak: -2
allocation(s) still live at exit`, exit 7. A `par_map`'s workers hand their
counts to the process when they end (`hand_back_live`); a task's thread and
a `par_filter`'s workers do not. The Grasm runtime counts every thread's
boxes when the thread ends, whatever started it (`compiler/rt/src/alloc.gr`),
and ends `leak check: nothing live at exit`, exit 0: here the two differed,
and the Rust side was wrong. Closed 2026-10-31: a task's thread and a
`par_filter` worker hand their counts back as a `par_map` worker does; the
reproducer ends `leak check: nothing live at exit` on the Rust runtime too.

**Every worker thread left 144 bytes behind on the Rust runtime -- *closed,
S3, in `grasm_sys::tls`*.** Found on 2026-10-31 by the fix above: with
every spread `par_map` starting its workers again, `fuzz_rtrelease`'s Rust
build leaked 960 blocks where it had leaked 16, and `leaks` put them in the
worker threads, one of 16 bytes and one of 128 per thread. A thread-local's
destructor dropped the value but kept its box, as the way to say the value
was gone, since POSIX may call the destructor again and does not tell it
the key. The box now holds its key: the destructor sets the key to a marker
that is not an address, which repeat calls and later `try_with`s read as
gone, and frees the box. Three spread `par_map`s left 48 blocks, 3,456
bytes; now none, and `fuzz_rtrelease` requires that neither runtime leaks a
block with workers.

## Found on 2026-10-27 by S5 part three (the runtime's state, in Grasm)

Each was found while holding the Grasm runtime to the Rust one; neither is
in code S5 replaces in the Rust tree, so neither is fixed there. The Grasm
runtime does what each should.

**The interpreter loses a wake meant for an outer `concurrent` block's task
while a nested block runs, and reports a deadlock -- *closed, S1, in the
interpreter's scheduler*.**

```
fn main() / {io, async} {
    let ch = chan_new()
    concurrent {
        go {
            chan_send(ch, 1)
            print("sent")
        }
        go {
            print("got {chan_recv(ch)}")
        }
        go {
            let inner = chan_new()
            concurrent {
                go {
                    chan_send(inner, 2)
                }
                go {
                    print("inner {chan_recv(inner)}")
                }
            }
        }
    }
}
```

A native build, on the Rust runtime and on the Grasm one, prints `got
Some(1)`, `inner Some(2)`, `sent` and exits 0. `grasm run` prints the first
two lines and then `panic: deadlock: every task is waiting on a channel, and
nothing left can send or receive`, exit 101. The first task's rendezvous
send is taken by the second, which wakes the first; the wake is made while
the third task's nested block is the one scheduling, and the nested
scheduler does not leave it for the outer one -- the native schedulers keep
wakes for another block (`Chans::ready`, keyed by block, in
`crates/grasm_rt/src/tasks.rs` and `compiler/rt/src/tasks.gr`), and
[E-SCHEDULE] has the woken task run.

Closed 2026-10-28. The interpreter's scheduler kept one table of waiting
slots and one ready list for every block, and a nested block cleared both
when it started: the outer block's woken task was forgotten. It now keys
them as the compiled runtimes do -- a waiter is a block and a slot, each
block takes only its own wake-ups and leaves the rest for the block around
it, and the running slot is put back when a nested block returns. The
reproducer prints the three lines and exits 0, as both native builds do.
On `compiler/rttasks/taskfuzz.gr`'s seeds 1 to 20 with nested blocks, the
fixed interpreter prints and exits as the native build on all 20, and the
old one differed on all 20. `scripts/fuzz_rttasks.sh` now holds nested
rounds to the interpreter too.

**The Rust runtime's region sweep can free a box and then release it again
-- *latent; it becomes S1 if the backend ever sweeps regions*.**

```
extern fn grasm_region_push()
extern fn grasm_region_pop()
extern fn grasm_box_f64(v: f64) -> addr
extern fn grasm_list_new() -> addr
extern fn grasm_list_push(l: addr, v: addr) -> addr

fn main() / {io, unsafe, mem} {
    unsafe {
        grasm_region_push()
        let x = grasm_box_f64(1.5)
        let _l = grasm_list_push(grasm_list_new(), x)
        grasm_region_pop()
    }
}
```

Against the poisoned runtime (`--features grasm_rt/poison`) this ends
`panic: use after free: dec on a value already released`, exit 101; against
the ordinary one, with `GRASM_LEAK_CHECK=1`, `leak: -1 allocation(s) still
live at exit`, exit 7 -- the box was freed twice. With the Grasm runtime
interposed, both end with nothing live. `grasm_region_pop` frees each of the region's boxes
in turn and only then looks at the next box's children: the list's element
is the earlier box, already freed, and it is released again as a child
living outside the region. The backend never opens a region
(`REGION_SWEEP` is false in `crates/grasm_native`), so no compiled program
reaches it. The Grasm runtime's sweep (`compiler/rt/src/region.gr`) finds
every child outside the region before it frees anything.

## Found on 2026-10-27 by S2 part two (the checker and TIR in Grasm)

Each was found while building `compiler/front`'s checker with the Rust
compiler, and each is in the Rust compiler's native backend, which S2 does
not change. Neither is fixed; `compiler/front` is written around both.

**A native build passes a struct argument that a later `inout` argument
changes as it is after the change -- *closed, S1*.**

```
type T = { xs: [i64] }

fn add(inout t: T, v: i64) -> i64 {
    t.xs.push(v)
    t.xs.len() - 1
}

fn get(t: T, i: i64) -> i64 {
    t.xs.len() * 100 + i
}

fn main() {
    var u = T{ xs: [] }
    print("{get(u, add(u, 7))}")
}
```

`grasm run` prints `0`: arguments are evaluated left to right and `get`'s
first one is the value `u` had before `add` ran, which is what the language
says. `grasm build --native` prints `100`: the struct is handed to `get` as
it is after `add` pushed into it. An index read through the same value
(`t.k[f(t)]` where `f` takes `inout t`) reads the old value in both engines,
so the two engines disagree only for an argument. The Grasm frontend binds
such a call's result first, as the language's own advice for this shape
says, so neither engine's reading reaches it.

Closed 2026-10-27. Three paths of the Cranelift backend lend a variable to a
parameter the callee only reads, without a reference of its own: a plain
call's argument, a method call's argument after the receiver, and a small
callee spliced in place (`try_inline` binds the variable to the parameter
before the other arguments are evaluated). Lent, the value has one owner, so
the later `inout` callee changed it in place. Each now lends only when no
other argument names the variable, and takes a reference otherwise, so the
`inout` write copies. The splice was also a use after free when an
*earlier* argument replaced the variable: `first(reset(p), p)` bound `p`
lent before `reset` ran, `reset` released the struct `p` had held, and the
body read it -- the old contents with the ordinary runtime, "field access on
non-struct" with the poisoned one `s3rc` links. `cli_tests`'
`an_argument_is_read_before_a_later_inout_argument_changes_it` covers each
path, and fails with any one of the three changes undone. The Grasm backend
(`compiler/s3`) gave `grasm run`'s answer on every reproducer.

**An `if` used as a statement whose branches end in values of different
types is refused by the native backend -- *open, S3*.**

```
fn f(x: i64) -> i64 {
    if x == 1 {
        true
    } else {
        3
    }
    7
}
```

checks clean -- the `if` is a statement, so its branches' values are thrown
away and need not agree ([E-IF-VALUE]) -- and `grasm run` prints `7` for
`f(1)`; `grasm build --native` refuses the program with "codegen bug in `f`:
Compilation error: Verifier errors". An `else if` chain fails the same way.
The branches' values have to be dropped where they are made, and the
Cranelift lowering joins them at a block whose parameter has one type.
`compiler/front` writes such a branch's last call as `let _ = ...`.

## Found on 2026-10-27 by S2 part one (the frontend in Grasm)

Each was found by holding `compiler/front` to the Rust frontend
(`tokentest`, `asttest`, `parsediag`, `fuzz_front`) and each is in the Rust
frontend, which S2 does not change. Where the Rust frontend gives an answer
-- a wrong one -- the Grasm frontend gives the same, so the two stay
comparable and both are fixed together; where it crashes, the Grasm one does
what was meant, and the gates count the crash apart.

**The lexer panics on a backslash before a character of more than one byte
-- *closed, S1*.** `"\é"` is a whole program that aborts `grasm check`,
`grasm tokens` and every other command with `panicked at
crates/grasm_syntax/src/lexer.rs:706:37: end byte index 7 is out of bounds`
(exit 134), and `"\éa"` with "byte index … is not a char boundary". The
unknown-escape path in `lex_string` takes one byte after the backslash,
so the error token ends inside the character, and the next token starts on
a continuation byte that `lex_operator` slices as the start of one. The
fix is to take the whole character, as the Grasm lexer does: it reports
``unknown escape `\é` `` and goes on. `fuzz_front` and `parsediag` count
these programs as Rust panics, apart from agreement, and fail on any other.

Closed 2026-10-27: the Rust lexer takes the whole character after the
backslash and names it as `char::escape_debug` renders it (an invisible one
as `\u{200b}`), and the Grasm lexer renders it the same way; the test
`unknown_escape_of_a_multibyte_character` covers both forms. `fuzz_front`
and `parsediag` now fail on any Rust panic at all.

**A block whose value is a map literal is refused -- *open, S3*.**

```
fn f() {
    let x = { {"a": 1} }
}
```

is "expected `:` but found `}`" at the outer brace, and recovery then turns
the next statement into a top-level declaration. `{` is first read as a map
([G-MAP-BLOCK-AMBIG]); a failed reading that read a `key :` is a map with an
error in it, and `map_committed` records that. But the flag is one per
parser, and the inner map literal set it, so the outer reading, which failed
at its own missing `:`, is taken as committed too. Saving the flag around
each reading fixes it. The Grasm parser shares the flag the same way.

**A nested interpolation's spans count from the wrong place -- *closed
2026-12-26 for 1.1.2, was S1 (marked S4 until then), both commands*.** In `"a{ "{b}" }c"` the AST gives `b` the span 3..4, an offset in the
outer interpolation's text, not in the file (52..53 in a file where the
string starts at 46). An interpolation's tokens are shifted to the file's
offsets, but the offsets inside their string tokens are not, so an
interpolation inside an interpolation is parsed at the inner text's offset
alone; a diagnostic in it points at the start of the file. The Grasm parser
reproduced the offsets. S2 part two found that they are not moved by a
module's base either: in an imported module they are the offsets they would
be in the entry file, so a type error there is reported in the entry file
(`main.gr:1:8` for one in `lib.gr`), and the checker's facts for those nodes,
kept by span, are filed under the same keys as any node of the entry module
at those offsets. Six programs in the repository have such an interpolation
in an imported module; `compiler/front` reproduces the spans there too. S2
part three found the same of the parser's diagnostics: an expression missing
inside such an interpolation in `lib.gr` is "expected an expression but found
end of file" at `main.gr:1:8`, under the entry file's first line, before the
right diagnostic in `lib.gr` -- and `compiler/front` rendered both.

That those facts are filed under another node's key was written here from the
start, and what it does was not tried until 2026-12-26. The checker keeps by
offset which integer literal is a float, so the `3` in `"a{"..{half(3)}"}"`,
with `half` taking an `f64`, made a float of any integer at that offset, in
another module or in the same file: with 32 dots, `7 / 2` was `3.5` under
`grasm run`, and natively the bits of a float read as an integer. The offsets
inside the string are moved with it now, by both parsers (docs/self-hosting.md
§6.89 for `compiler/front`), and a literal past `i64` in such a string no longer
has another number refused. `crates/grasm_sema/tests/span_tests.rs`
holds that no two expressions of a program have one span, over the corpus,
the fixtures, the examples and `compiler/`; the modules of a program follow
each other in one range of offsets, so none shares one with another.

**A backslash at the end of a file is "unknown escape `\\0`" -- *open,
S4*.** A file ending `"abc\` reports ``unknown escape `\\0` `` -- the byte
read past the end is 0, rendered with `escape_debug` and a second
backslash -- and its end-of-file token sits one byte past the end. The
string is unterminated, and that is what it should say. The Grasm lexer
reproduces it.

**An interpolation inside a block inside an interpolation takes exponential
time.** `"{ {"{ {"{ { … 1 … } }"} }"} }"` takes 1.0 s to parse at 20 levels
and 16.5 s at 24 in `grasm check`'s parser, doubling with each level. A
`{` is read as a map and, failing that, again as a block, and the memo that
made that linear for plain braces (`not_a_map`) belongs to one parser: an
interpolation is parsed by a parser of its own, made afresh each time its
string is read, so both readings of every level parse everything inside it
again. The Grasm parser does the same work, about twenty times slower.

## Found on 2026-10-26 by S5 part one (the runtime in Grasm)

**An incremental `grasm build --native` of `compiler/link` gave a linker
that panics on every input -- *closed, S1, in the Rust compiler's incremental
build*.** Changing one module of `compiler/link` (`src/interpose.gr`: a
loop that fills a `Map[i64, bool]` was added to `apply`, nothing else) and
rebuilding with the object cache gave a binary that stops at once with
`panic: stack overflow: recursion too deep`, whatever it links; the same
source built with `--no-incremental` is right, and the two binaries differ.
It reproduces every time: on the S5 branch, build `compiler/link` with the
version of `interpose.gr` before that loop, then put the loop back and
build again, both incrementally, and run the second binary on any object
(the version without the loop built incrementally links; the version with
it built incrementally on top of that panics; the same built clean links).
The cache key
(`layout_fingerprint` in `crates/grasm_native`) covers C entries, exports,
thread-local cells, value structs and inline fields; something else that
one module's code decides for another's -- the stack-floor argument a
recursive function takes is the first suspect, since the panic is that
check failing -- is not in it. Not reduced further and not fixed: the fix
is in the Rust compiler, which S5 does not touch. Until then, S5's tools
are built with `--no-incremental`; the gates build theirs in a fresh
directory each run.

Closed the same day. The cached `main` and a cold-built `main` had the same
key and different code: `_g_main_run` passed `apply`'s `l` in `x0` where
the rebuilt `interpose` now read its stack floor, and `l` in `x1`. Whether a
function takes the floor is `recursive_functions`' answer, read from bodies.
It counts a function as able to reach itself when its body *names* a
function without calling it (a function value may be handed on), and it
matches those names against every function in the program, unqualified --
so the loop's new locals made `apply` floor-taking, an ABI change no
signature shows. `layout_fingerprint` now carries the sorted set of
floor-taking functions, so any change to it recompiles every module. The
regression test is `an_incremental_rebuild_sees_a_function_become_recursive`
(without the fix its binary dies on signal 11), and the new gate `inctest`
holds five kinds of cross-module edit -- a constant, a struct's layout,
recursion, a name clash, generic instantiations -- to "a rebuild over a
warm cache is byte-identical to a cold build, both ways", with a planted
stale object caught in each. Run on the compiler before the fix, it fails:
the warm build segfaults one way and prints `6088108833` for `41` the
other. Built incrementally again, `compiler/link` links.

**Which of two equally short digit strings a double prints as is not
specified -- *not a defect; [L-DISPLAY] is silent*.** `print(1000000000000000.25)`
prints `1000000000000000.3` in every engine; Python's `repr` gives
`1000000000000000.2`. The double's exact value is halfway between the two,
both have the fewest digits that read back as it, and [L-DISPLAY] asks for
the fewest digits and no more. Rust's `core::num::flt2dec` breaks the tie
away from zero (its Dragon4 rounds the last digit up when what remains is
exactly half); Python, JavaScript and Ryu take the even digit. The Grasm
runtime prints what the Rust one does, as it must, and
`scripts/fuzz_rtfmt.sh` checks that each such case against Python is
exactly this tie (19 of the 20,000 doubles its last run held to Python). If
the clause is ever made to say which, all three engines change together.

## Investigated from 2026-10-26 to 2026-12-01: refusals by the system's security policy

**Freshly linked binaries are sometimes refused at launch under heavy load --
*closed 2026-12-01, not the toolchain's*.** During S4's gate run with `grasm-link` linking
every native build, the kernel log recorded `ASP: Security policy would not
allow process` 21 times at 15:33 for `fuzz_mapkeys`' `p.bin`, and twice
earlier for `fuzz_operators`' `s3.bin`. The program is killed (`-9`, empty
output), the generator counts a disagreement, and the same seed passes on
rerun. Every refusal not planted by `linkcontrols`' bad-signature control was
of a binary `grasm-link` wrote, and they came in bursts while `syspolicyd`
was busy and the load average was 20-100.

What is known:

- The same symptom, `-9` with empty output at high load and passing on
  rerun, was seen with `cc`-linked binaries before S4. It was not traced to
  this message then. The kernel log keeps these messages only for hours
  under this machine's volume (on 2026-10-26 it reached back to 08:00), so
  there is no record of the earlier ones.
- It could not be reproduced on demand: 30 fresh links of each of
  `grasm-link`, `grasm-link -tool_version 1115.7.3` and `cc` + `strip`, 30
  links of each reusing one inode, and three alternating `fuzz_mapkeys` runs
  with each linker all launched every time.
- `grasm-link`'s output is byte-identical to `ld` + `strip -no_uuid` except
  that `LC_BUILD_VERSION` carries no `ld` tool entry, and `codesign -v
  --strict` accepts every output (`linktest`).

Until it is shown either way, `GRASM_LINKER=cc` links with the system's
`cc` as before. To settle it: run the generators under load with each
linker in alternation, recording every refusal from `log stream --predicate
'eventMessage CONTAINS "Security policy would not allow"'` against which
linker wrote the binary.

Closed on 2026-12-01 (docs/self-hosting.md §6.34, the coordinator's
decision (F6)), with what is shown and what is not:

- **The refused files were the gates' own, written over in place.** On
  2026-10-26 `p.bin` was written by `scripts/lib/inplace.py`'s `build` and
  `s3.bin` by `s3engine`'s `_link`, and both wrote each new program over
  the old file's inode (`truncate(0)` and `write`) to skip macOS's
  first-launch charge (read from the scripts as they were that day). That
  rewrite was measured on 2026-11-02 to get programs killed, and since then
  `inplace.py` runs a killed in-place file again from a fresh inode. The
  linker had written its output beside the target and renamed it over it
  since its first commit, so "of a binary `grasm-link` wrote" was true of
  the linker and not of the file the kernel refused.
- **That kill reproduces; fresh files are not refused.** Two programs
  written alternately over one inode and run after each write: 38 of 40
  killed at a load of 3 (a code-signing kill: the kernel's "load code
  signature error 2 for file", the crash report's "SIGKILL (Code Signature
  Invalid)", namespace `CODESIGNING`). Written to a new file and renamed,
  the linker's way: 0 of 2,520 launches killed, at loads up to 46 --
  twelve and twenty-four at once beside eight and twelve CPU burners, and
  320 of them `grasm build --native`'s own output, eight builders at once.
- **Not explained: the wording.** None of the 38 kills was logged "ASP:
  Security policy would not allow process", and no launch of the trials
  was; the log held `AppleSystemPolicy`'s lines for about nine hours, and
  that message in none of them. So either macOS 26.1 words the refusal
  otherwise than the system of 2026-10-26 did, or the in-place kill and
  the ASP refusal were two things that fell on the same files.

Reopened by a refusal or a -9 of a file no gate wrote over in place.
`allgates.sh` prints the total of `inplace:` reruns across the gates' logs
at the end of each run (decision (F7)), and a gate's own -9 of a fresh file
is a failure, as before.

## Found on 2026-10-25 by the generators' third engine (S3, part five)

**The Grasm backend refused `^` on every integer type but `i64` -- *closed,
a gap in the backend*.** `scripts/fuzz_intwidth.py` was the first
generator run with the Grasm backend as its third engine
(`scripts/lib/s3engine.py`), and the backend declined all forty of its
programs: "outside the subset: `^` on i32" (and `i8`, `i16`, `u8`, `u16`,
`u32`, `u64`). Declined is not agreed, so with nothing compared the
generator failed, as it is built to. No corpus program has `^` at a width,
so `s3subset` could not see it. The Cranelift build computes `a ^ b` at a
width as `i64` and wraps the answer to the width, and `u64` by its own
runtime function, whose exponent is never negative; the Grasm backend now
does the same, and the subset rule says so. Neither engine was wrong.

**The Grasm backend refused `str.parse_u64_base` -- *closed, a gap in the
backend*.** Found the same way, by `scripts/fuzz_laws.py`: one law of its
218 was declined ("method `parse_u64_base` on str"), and no corpus program
calls it. It is now the Cranelift build's call of
`grasm_str_parse_u64_base`, as `parse_int_base` already was; all 218 laws
agree on the three engines.

## Found on 2026-10-25 by the Grasm backend (S3, part four)

**`+=` on a string field or element, twice, was a use after free in the
native build -- *closed, S1*.** Found by `fuzz_s3`'s part-four generator, the
Cranelift build being its reference; reduced by hand:

```
type Leaf = | L(n: i64)

type Cell = { tag: str }

fn bump(c: ref Cell) {
    c.tag += "+"
}

fn main() {
    let c = ref(Cell{ tag: "xyz" })
    bump(c)
    bump(c)
    let more = [ref(L(8)), ref(L(9))]
    print("{c.tag} {more.len()}")
}
```

`grasm run` prints `xyz++ 2`; so does the S3 backend's build, with nothing
live at exit and nothing touched after its release under the poisoned
runtime. The native build exits with SIGSEGV (139) and prints nothing, or
with SIGBUS in a larger program. Each of these makes it go away: one `bump`
instead of two; `c.tag = c.tag + "+"` instead of `+=`; an `i64` field `+=`
instead of the string; references to integers instead of to a sum's
variants afterwards. So it is the compound string assignment to a place
behind a reference (the place path of `eval_stmt`'s `Stmt::Assign`, through
`read_place` and `write_place` in `crates/grasm_native/src/lib.rs`) that
leaves the heap inconsistent, and a later allocation that trips on it. No
corpus program has the shape: `difftest` and the S3 gates agree on all of
them.

Closed on 2026-10-25. The reference was not the cause: under the poisoned
runtime, `c.tag += "+"` twice on a `var` struct, `b.c.tag` on a nested field
and `xs[0]` on a list element failed the same way. `read_place` hands the
compound assignment the place's current value, and for a boxed type it
released the count the accessor had given it -- `unbox` passes a boxed value
through, so the box it released *was* the value it returned. `+` then
consumed that borrowed string and the write released it again as the old
field, so the second `+=` on a heap string released it twice; the first one
was over a literal, which no count frees. The value is now handed over with
its count. `a_compound_string_assignment_releases_the_old_string_once` in
`crates/grasm/tests/cli_tests.rs` builds the program above (and the other
shapes) natively and requires the interpreter's output with nothing live at
exit; with the release put back, its binary dies with SIGSEGV.

**Interpolating a `ref` into a string was an internal compiler error in the
native build -- *closed, S3*.** `grasm run` writes a reference as the slot it
names (`ref#0.0`), and so does `print` of one in the native build
(`grasm_out_ref`), but a reference interpolated into a string that is built
-- anything other than the direct argument of `print` -- reaches
`emit_pieces` in `crates/grasm_native/src/lib.rs`, whose match over the
piece's type has no arm for `VType::Ref` and ends in `unreachable!()`:

```
fn main() {
    let r = ref(5)
    let s = "at {r}"
    print(s)
}
```

`grasm run` prints `at ref#0.0`; `grasm build --native` stops with "the
backend panicked while generating code ... entered unreachable code at
crates/grasm_native/src/lib.rs:13596:30". No corpus program has the shape (a
program that has it does not build natively, so `difftest` would show it).
The S3 backend writes the piece as a boxed reference displays
(`grasm_box_ref`, then `grasm_str_from_val`) and prints `at ref#0.0`, as the
interpreter does; with no Cranelift build to compare against, no gate
compares that. The fix belongs in `emit_pieces`: a `VType::Ref` arm that
boxes the word with `grasm_box_ref` and writes it as the boxed arm does.

Closed on 2026-10-25 with that arm. `print(r)` of a bare reference -- the
argument itself, not an interpolation -- reached the same `unreachable!()`
in `lower_print` and now writes it with `grasm_out_ref`. The CLI test above
covers both.

**TIR does not record which system libraries a program links.** A program
whose package graph declares `links` (the three SDL programs: `sdl-demo`,
`pcview-demo`, `pcedit-demo`) can only be linked where the library is, and
`scripts/sdltest.sh` is the gate that builds them. The S3 gates ask the
compiler (`grasm links`) and set those programs aside, counted, as
`difftest` does; nothing in the TIR text says it, so a consumer of TIR alone
-- the S2 frontend's output included -- cannot tell. Not a defect in any
engine; written down so that S4's linker, which has to put the library on
the link line, knows to ask for it.

## Found on 2026-10-22 by the Grasm backend (S3, part three)

**`return` inside a closure passed to `map` returns from the enclosing
function in the native build -- *closed, S1*.** The Cranelift build compiles
`xs.map(|x| ..)`, `filter`, `fold`, `sort_by` and the searches by inlining
the closure's body into a loop in the calling function, and a `return` in
that body then leaves the *calling* function, with the closure's value as
that function's result. `grasm run`, the TIR interpreter and the S3 backend
(which lifts the closure into a function of its own) all return from the
closure. Measured on the shapes below with one `return` in the closure:
`map` and `fold` answer wrongly, `sort_by` exits with SIGSEGV (139), and
`filter` is refused ("codegen bug ... Verifier errors").

```
fn early(xs: [i64]) -> [str] {
    xs.map(|x| {
        if x > 2 {
            return "big"
        }
        "small {x}"
    })
}

fn main() {
    print(early([1, 2, 3, 4]))
}
```

`grasm run` prints `[small 1, small 2, big, big]`; the native binary prints
`big` -- a `str` returned from a function declared `-> [str]`, so the value
that comes back is not even of the declared type. No corpus program has the
shape. Twelve closures in three corpus programs (`numeric3-demo`,
`tui-demo`, `web-demo`) contain a `return`, but each is bound to a name or
returned rather than passed to one of those methods, so the Cranelift build
compiles it as a function of its own; all three programs are in the S3
subset and agree. Fixed: a closure literal whose body has a `return` of
its own is now bound to a local before the call, so the backend compiles it
as a function of its own and calls through it, as it already did for a
closure bound to a name. A CLI test runs all six shapes (`map`, `fold`,
`filter`, `sort_by`, `any`, `find`) in both engines; against the old backend
it fails, because `filter` does not build.

**An operator is written with the wrong operand type when an integer literal
on its left meets an `f64` -- TIR, no effect on any engine -- *closed*.** [E-NUM-PROMOTE]
makes the literal a double, and TIR writes it as a `float` node, but the
`binary` node keeps the literal's type as its operand type: `3 + f` is
`(binary f64 add i64 (float ..) (local f64 ..))`, and `5 == 5.0` is `eq
i64`. docs/tir.md §6.5 says the operator is written "with the operand type
that decides its meaning". Five nodes in two corpus programs
(`E-NUM-PROMOTE`, `L-LIB-TO-STR`). The TIR interpreter decides by the values
it holds and is unaffected; the S3 backend decides by the operands' own types
when both are `f64` (`lower_binary`). Fixed: the emitter writes `f64` as
the operand type when the left operand is a promoted literal, negated or
not.

## Found on 2026-10-22 by the Grasm backend (S3)

Writing a second native backend means deciding every case the first one
decided, and two of its decisions turned out to be wrong. Both are in the
Cranelift build; the interpreter and the S3 backend agree with each other.

**A bare `Err` pattern meant different things in the two engines -- *closed,
S1*.** In `match r { Err -> ..., Ok(v) -> ... }` the interpreter (and TIR)
read `Err` as a binding that matches anything, so an `Ok` takes the first
arm; the native build reads it as a variant test, so an `Ok` takes the
second. The checker accepts the program. Reproducer:

```
fn f(x: i64) -> i64 ! str {
    if x < 0 {
        fail("negative")
    }
    return x
}

fn main() {
    let r: i64 ! str = f(5)
    match r {
        Err -> print("first arm: the bare Err matched an Ok")
        Ok(v) -> print("second arm: ok {v}")
    }
}
```

`grasm run` printed the first arm, the native binary the second.
[G-PAT-BIND] already decides it: a bare name that is a variant carrying
fields is refused, because it is a payload left off far more often than a
binding. The checker applied that to declared sum types only; `Ok` and `Err`
over a fallible value are refused now too ("variant `Err` has 1 field(s) —
bind them: `Err(..)`"), pinned by a check test that fails against the old
checker.

**A `() ! E` function whose body ends in a value leaked that value natively --
*closed, S1*.** The checker accepts a non-unit tail in a function returning
`() ! E` and discards it; the native build never releases it.

```
fn step(n: i64) -> () ! str {
    if n < 0 {
        fail("negative")
    }
    "a value nobody asked for {n}"
}

fn main() {
    for i in 0..100000 {
        step(i) ?? ()
    }
    print("done")
}
```

Built natively and run with `GRASM_LEAK_CHECK=1`: `leak: 100000
allocation(s) still live at exit`; with the tail replaced by `let _unused =
n`, `nothing live at exit`. `leakcheck` never saw it because no corpus
program has this shape. The native backend now releases the discarded value
before returning the unit `Ok`; a CLI test builds this program and requires
a clean leak check, and fails against the old backend.


## Found on 2026-10-19 by an outside review

**The published release cannot build natively -- *closed by v1.1.0*.** v1.0.0 is two bare
binaries and `SHA256SUMS`. `grasm run` works from the download; `grasm build
--native` stops with "cannot find the Grasm runtime", because
`libgrasm_rt_abi.a` is not in it, and the message told the user to keep a
`libgrasm_rt.a` beside `grasm` that no release has shipped. Reproducer:
`scripts/verify_release.sh --tag v1.0.0 -R grasm-lang/grasm` (exits 1: "v1.0.0
has no .tar.gz archives"). `scripts/package.sh` now makes an archive with the
runtime and BUILD-INFO and refuses to checksum one that cannot build a program
from an empty directory; `.github/workflows/release.yml` runs it, publishes,
and downloads the result again to check it. v1.1.0 is the first release made
that way, for macOS on arm64 and x86_64, and was checked after publishing by
downloading it (`scripts/verify_release.sh --tag v1.1.0`); v1.0.0 stays as it
was.

**CI has never run -- *closed*.** The workflows moved into
`.github/workflows/` on 2026-11-26 and CI runs on Linux x86-64, Linux arm64,
arm64 macOS and x86-64 macOS, with Rust pinned to 1.99.1, the local gates'
toolchain. Its first eight runs found the faults recorded in CHANGELOG.md
under 1.1.1 (libm on Linux, a stale lockfile, a Linux-only lint, a C
prototype in a conformance program) and the `LC_UUID` entry below; on the
eighth, every job passed but arm64 macOS's. Since run 46258414656 (master
a31dabb8, 2026-11-29) every job passes, arm64 macOS's included. CI runs the workflow's list of
gates, not the whole of `scripts/allgates.sh`, which still runs on one arm64
Mac.

**arm64 macOS 26.7 refuses to start a native build -- S1, *closed on
master, not released*.** GitHub's `macos-26-arm64` runner (macOS 26.7.2)
stopped a program that has no `LC_UUID` load command: `dyld: missing
LC_UUID load command`. Every native build took the UUID out, for
reproducibility: `grasm build --native` ran `strip -no_uuid` after `cc`, and
`grasm-link -strip` wrote none. Since §6.28 of `docs/self-hosting.md` every
macOS native build carries one that depends on the program alone: `cc`
links with `-Wl,-S` (no debug map) and `strip` keeps ld's UUID, and
`grasm-link -strip` keeps its SHA-256 of the image. Behind it CI found a
second fault, on the runner's SDK 26.5 (Xcode 26.6): its text stubs list
`arm64e-macos` and no `arm64-macos`, and `grasm-link` bound none of
libSystem's symbols; since §6.29 it reads a stub per document as ld does.
CI's arm64 macOS job on master a31dabb8 (run 46258414656) built
`grasm-link` with itself, linked and ran a program, checked both carry an
`LC_UUID`, and passed every gate of the job. Not released: v1.1.0 is still
the latest macOS archive, and its native builds take the UUID out, so
arm64 macOS 26.7 is expected to refuse them (inferred from the code, not
tried on 26.7). The fix reaches macOS users with 1.1.2.

**Replay called C functions for real -- S1, *closed*.** Under `GRASM_REPLAY`
an `extern fn` ran live: `unsafe { getpid() }` recorded 18839 and replayed
18847, exit 0, in both engines. A recording holds nothing a C function did, so
both engines now stop at the first C call of a replay, with exit 7 and the
function's name -- a direct call, a method call and a function value alike.
`scripts/replaytest.sh` checks all three on both engines.

**`leakcheck` counted crashes and early exits as leak-free -- *closed*.** Only
exit 7 was a leak and only a timeout was set aside; everything else, a segfault
included, was "clean". The runtime now prints `leak check: nothing live at
exit` when the check runs and finds nothing, and only that counts as clean. A
death by signal is reported as a crash and fails. A program that ends before
`main` returns is named; 25 do so on purpose and are listed in the script, and
a new one fails. Those 25 had been counted leak-free without the check running;
none of the 604 crashed.

**One gate was red, and it was right to be: the specification is over the
budget it binds itself to.** `unittests` failed on
`the_kernel_budgets_do_not_regress` until 2026-10-19 (below); the spec is
still twenty pages over its commitment. That is not one of the severities
above -- nothing is wrong with the implementation -- but
`docs/release-scope.md` asks for every gate green, so it stays here until the
spec is within budget or the commitment is re-stated.

    the specification is ~71 pages against a §19.2 budget of 50. It has grown
    past the point where the gap is worth recording rather than closing.

MASTERPLAN §19.2 binds Grasm-Core to a formal spec of 50 pages, and
`spec/core.md` explains why that one is binding rather than aspirational: the
claim that Core fits in one context window is the thing no competitor can copy
quickly, and it is worth nothing unless the split is real and checked. The test
allows up to 70 pages -- 3,550 lines at the 50-lines-a-page conversion
`spec/core.md` states -- and the tripwire is there to say when recording the
gap stops being enough.

**It crossed on 2026-10-12, at `03b8aad`**, from 3,549 lines to 3,556: the
per-channel wait queue rewrote [E-SCHEDULE] and added seven lines. Counted at
each commit in the range rather than guessed.

Three of those seven are gone now, because they were performance rationale in a
normative document and `docs/task-scaling.md` already makes the same
O(runnable) point. That leaves 3,553 lines, still 71 pages, **and the gate is
still red** -- which is the honest outcome. The remaining four lines are the
wake rules themselves, and they are normative: a send wakes the longest-waiting
sender, a receive the longest-waiting receiver, closing wakes every waiter.

**What it would take to close, and why it is not done here.** 71 to 50 is
twenty-one pages, and `spec/core.md`'s own §"What would have to move" already
names the seven forms that would take Core from 37 constructs to 30 and what
each costs. That is a design decision about what Grasm-Core *is*, not an
editing job, and it belongs to whoever owns that decision. What must not happen
is the alternative: `spec/core.md` says it in as many words --

> A number that is met by redefining what counts is not a number.

so the tripwire is not being raised to 71, and the metric is not being
re-scoped to exclude `spec/README.md` (59 lines, which would buy exactly the
page needed). Either the spec gets smaller or the commitment gets re-stated
deliberately.

**Why it sat unseen for three days.** The gate that reports it is `unittests`,
and from 2026-10-12 that suite did not fail -- it **hung**, on F101's panic
deadlock, which landed the same day. Two defects from one day, and the first
one hid the second.

**Paid for again the same day.** [T-INT-FIXED], its three sub-clauses and
[L-LIB-INT-CONV] added 30 lines, which would have made the spec 3,576 lines --
71 pages, over the tripwire. The history below, sentences of record inside
seven normative paragraphs, came out to pay for them: 3,546 lines, 70 pages,
where the day started. The rule in each paragraph stayed; only the account of
what went wrong before it was written moved here.

> From [T-EXTERN-POINTER]:
>
> Without this the C boundary carried scalars only, which excluded `open`, `read`,
> `write`, `system`, `getenv`, `socket` — every libc function taking a pointer,
> which is nearly all of the useful ones. What could be called was `abs`, `sqrt`,
> `pow` and their kind, so "C ABI import overhead: zero-cost" was true and
> described arithmetic.
>
> From [L-LIB-TO-STR]:
>
> `"1.0"`. The interpreter used to hand the job to its host language, which drops
> the point on a whole value, so it answered `"1"` where the compiled backend
> answered `"1.0"` — and the documented idiom `xs.map(|v| v.to_str()).join(", ")`
> printed a `[f64]` as a list of integers, which [L-DISPLAY] exists to prevent.
>
> From [L-LIB-STR] character counts:
>
> proportional to the slice it returns), whatever the text. They
> count *characters*, so each used to decode the string from the start:
> `while i < s.len()` was quadratic in two ways at once, and 400 000 characters
> took 6.7 seconds where the identical loop over a list took 0.21. A string
> never changes once built, so its character count is computed once and kept.
>
> From [L-LIB-STR] character index:
>
> is asked for by position. Fixing only the ASCII half left the same 6.3 seconds
> waiting behind a single two-byte character, and building the index for
> `code_at` while leaving `substr` to walk from the start left a `substr(i, 1)`
> scan quadratic — 39 seconds over 262 144 characters — next to a `code_at` scan
> of the same string costing 0.11.
>
> From [E-CONST]:
>
> This is a promise about cost, not only a permission: rebuilding per mention
> made every *read* of an n-element constant O(n), so a loop of k reads over a
> 4 000-entry dispatch table took 632 ms where the same loop over a local copy
> took 1 ms. A constant is the shape this clause recommends for a table read in
> a loop, and reading one is O(1).
>
> From [E-PAR-FAIL]:
>
> run such a closure sequentially, and the native backend does: its parallel
> workers carry one machine word of result and no error channel, so a `fail`
> inside one used to leave the error's address in the result slot —
> `[1, 2, 3].par_map(|x| if x == 2 { fail(e) } else { x })` printed a raw pointer
> as its middle element and exited 0.
>
> From [T-OK-ERR-RETURN]:
>
> The wrapping happens wherever the branch lands, not only on the way out of a
> function. A fallible function re-wraps its whole body, which masked a gap
> everywhere except the positions that do not — a `let` annotation, a struct
> field, a list element — where the interpreter stored the *raw* value:
> `let a: i64 ! E = if true { 1 } else { Ok(2) }` held `1` rather than `Ok(1)`,
> so it printed as `1`, compared unequal to `Ok(1)`, and matched no arm of a
> `match` over it. A native build, which wraps by produced type, answered
> correctly — the normative engine was the wrong one, at exit 0 with nothing on
> stderr.

**Back to 70 pages on 2026-10-19, still 20 over.** `spec/core.md` carried the
two paragraphs below -- how the page and interpreter figures moved, with
dates -- which are a record, not a rule, and moved here. That took the spec
from 3,561 lines to 3,546, which is 70 pages, the tripwire's ceiling, so
`unittests` is green again; the ceiling was not raised and nothing was
excluded from the count. The 50-page commitment is as far off as before, and
the next normative clause will turn the gate red again unless prose pays for
it, as `spec/core.md` says.

> The page figure said ~70 while the gate computed 71, which is the drift
> the table exists to make visible, caught on 2026-10-15. It crossed at
> `03b8aad` on 2026-10-12 when [E-SCHEDULE] was rewritten, and
> `crates/grasm_spec/tests/core.rs` failed from then: its ceiling is 70 pages,
> because past that the gap is meant to be closed rather than recorded.
>
> The interpreter grew 6,009 → 6,667 for readiness and datagrams
> ([L-LIB-NET], [L-LIB-UDP]), then → 9046 for the sender's address, the file
> calls a crash-safe store needs ([L-LIB-BYTES]). Each is movement *away*
> from the 5,000 target, recorded rather than absorbed quietly, which is what
> the test forces. Each was honest -- the reference engine implements every
> builtin -- and that is the point: **three times running, the library has
> been the thing that grew**, the last two demanded by a program that hit a
> wall. What would shrink it is moving builtins out of the engine into Grasm,
> which needs a standard library written in the language.
>
> Then → 9,992 on 2026-10-28. From 9046, recorded on 2026-08-31, it had
> drifted to 9,948 inside the 10% margin -- tasks and channels, interfaces,
> fixed-width integers, raw memory and thread-local cells came in meanwhile
> -- and the fix for the scheduler's lost wake in nested `concurrent` blocks
> (S1, above) took it past the margin: the waiters are kept per block now, as
> both compiled runtimes keep them. The fix was written at 79 lines and cut
> to 44 before it was recorded. This time it was the engine and not the
> library that grew, to be right.

**Paid for again on 2026-10-20, by [T-U64].** The `u64` clause and its library
rows took the spec to 3,561 lines, 71 pages. The history below came out of
[T-FIELD-CALL] and [T-OK-ERR-RETURN] -- accounts of what each rule's absence
did, inside the rule -- and the spec is 3,542 lines, 70 pages, with every
rule still where it was. Nothing was excluded from the count and the ceiling
did not move.

> From [T-FIELD-CALL]:
>
> field: `n.run(5)`. Building the value and reading the field back both worked
> from the start and the call did not, so the only spelling that ran was
> `let f = n.run` followed by `f(5)` — which nothing pointed to, while the error
> suggested declaring a free `fn run(Node, ...)`, a different function that would
> not call the field at all.
>
> function in the first position; the error used to be "no method `0`", with
> help suggesting a free `fn 0(...)`, which is not a name that can be written.
>
> From [T-OK-ERR-RETURN], on annotations:
>
> same two shapes per branch, and demanding the whole type of every branch made
> `let v: f64 ! E = if c { 3.0 } else { Ok(4.5) }` a type mismatch while the same
> expression without the annotation was an unhandled failure whose help says to
> annotate it. Two diagnostics pointing at each other is no way to write the
> program at all.
>
> On `return`:
>
> `return if c { 3 } else { Ok(4) }` is the two shapes in one statement. Only the
> tail expression was taught this, so `return Ok(1)` was "this expression can
> fail but `i64` is required" — a message about the wrong problem, in the shape
> early exits are written in, and the workaround was to rewrite every one of them
> as `fail`. Deciding by *how the value was written* rather than by what it
> turned out to be left the same hole one level out: an `if` whose branches
> merged to the whole `T ! E` was wrapped a second time on the way out, and the
> caller printed a heap address.
>
> On mixing the halves:
>
> Taking the type from whichever branch came first instead meant
> `if n == 1 { 10 } else { Ok(n * 3) }` was typed `i64`: the `Ok` branch's value
> travelled as a machine word and was wrapped a second time on the way out, so a
> caller that matched `Ok(v)` printed a heap address where the number was.

**And again for [L-LIB-BITS-WIDTH].** Its six rows and two paragraphs came to
15 lines; the history below, from [L-LIB-SORT-BY], [L-LIB-TUPLE],
[G-STRUCT-NONEMPTY] and [G-MATCH-ARM-EXPR], paid for them. Each rule is where
it was.

> From [L-LIB-SORT-BY]:
>
> ([L-LIB-TUPLE]). This clause said "must be `i64`, `f64` or `str`" while tuple
> keys worked in all three engines — two clauses of one document disagreeing, and
> the one that was wrong was the one a reader would find first.
>
> mutates and `rev` answers with a new list, so the clause's earlier wording —
> `xs.rev()` on its own line — left the list ascending and said nothing.
>
> From [L-LIB-TUPLE]:
>
> error. `min` and `max` used to spell out the types they accepted instead of
> asking whether the element was ordered, so `xs.enumerate().min()` was refused
> on a list `sort` orders happily.
>
> From [G-STRUCT-NONEMPTY]:
>
> would be a type with no way to write a value of it. The rules above used to
> make both the field list and the literal's contents optional, so `type E = { }`
> was declared, accepted, and unbuildable, and `E{}` failed with "expected end of
> line after statement".
>
> From [G-MATCH-ARM-EXPR]:
>
> 0..2 { … } }`, not `1 -> for i in 0..2 { … }`. The rule used to read
> `( expression | statement )`, which the parser had never accepted — a grammar
> that promises more than the implementation gives is a worse guide than no
> grammar, because a reader trusts it and gets a parse error with no idea which
> of the two is wrong.

**And for [L-LIB-BUILDER].** The builders' clause, table and the reason they
are types of their own came to 25 lines. These paid for them, each an account
of a defect inside the rule that closed it; the rules stay.

> From [T-MOVE-LOOP]:
>
> rejected too. It was refused in the loop and accepted in the closure, which
> are the same program written two ways.
>
> From [T-PARAM-INOUT-PLACES]:
>
> And an `inout` parameter crosses a module boundary like any other. Both were
> compiled-backend gaps, and both mattered more than they sound — `inout` is the
> answer [T-CAPTURE-WRITE] gives for threading mutable state, so its stopping at
> a file edge reshaped a public API.
>
> From [T-MUTATE-PLACE]:
>
> `mk().pop()` are not: there is nowhere for the mutation to land, and they were
> accepted and then panicked at run time, one of them printing a
> compiler-internal `Span { start: .., end: .. }` into the terminal. Writing to
> a `let` binding was already a compile error, so the temporary was the one
> receiver nothing checked.
>
> From [T-MODULE-NS]:
>
> Clock` declares `Clock` and `ClockHandler`. Both were free to collide with a
> type, and both names stayed usable afterwards. [...] A *type alias* is a type
> declaration like any other, and it was the one that escaped both this rule and
> [T-TYPE-NO-PUB]: aliases resolve a pass after struct and sum bodies, so
> nothing had registered the first `type Id = i64` when the second was
> collected, and two declarations of one name checked clean with the later one
> silently winning.
>
> From [G-TYPE-NOT-QUALIFIED]:
>
> qualifier would carry no information — and the grammar used to allow one,
> which meant the only way to find out was the error.
>
> From [E-IF-VALUE]:
>
> otherwise, so a branch ending in a `with`, `for` or `while` statement sailed
> past the demand entirely: `if c { 7 } else { with D handled_by h { n } }` in an
> `-> i64` function checked clean, `grasm run` printed `()` where the integer
> belonged and a compiled build printed `0` — while the same `with` as the
> *whole* body was refused.
>
> From [E-ENTRY]:
>
> means what that clause says. Only the return type was refused for a while, so
> `fn main(x: i64)` checked clean and then panicked at run time with
> `unknown name \`x\`` — a compiler-internal message arriving after the point
> where types are supposed to be settled.
>
> From [E-IF-FALLIBLE-MERGE]:
>
> the ok half, so a branch that is only `Err` cannot decide the type by itself —
> taking it anyway made `xs.map(|x| if p { Err(e) } else { Ok(x) })` produce a
> list whose elements were later read as the wrong thing.
>
> From [E-LIST-CONCAT], replaced by a pointer to [L-LIB-BUILDER]:
>
> reason: strings are immutable, so each `s = s + x` copies everything so far.
> 400 000 appends take about 2.4 seconds. There is no string builder; collect the
> pieces in a list and `join` them, which is linear.

**And for raw memory and atomics, 2026-10-21.** [T-ADDR], [T-MEM-UNSAFE],
[L-LIB-MEM], [L-LIB-ATOMIC] and [E-MEM-UNCHECKED], their stability entries
and `mem` in [T-EFFECT-RESERVED] came to 70 lines. They were paid for
by restating [T-FN-TYPE-ROW-CARRIED] and [T-FN-VALUE-ROW] as their rules alone:
every rule in them is still there, and the accounts of what each one's absence
did are here instead. 3,543 lines, 70 pages; nothing excluded from the count
and the ceiling unmoved.

**And for function addresses and `export fn`, 2026-10-21.** [T-FN-ADDR],
[T-EXPORT] and [L-LIB-CALL-C], `addr` in [T-EXTERN-POINTER] and [T-EXTERN],
`call_c` in [E-MEM-UNCHECKED] and their stability entries came to 32 lines.
They were paid for by restating [T-EXTERN-POINTER], [T-EXTERN-VALUE],
[T-UNSAFE-FFI], [T-UNSAFE-UFCS] and [T-EXTERN] as their rules alone, the
accounts of what each one's absence did moved to `docs/spec-history.md`: 29
lines saved.
3,546 lines, 70 pages.

**And for thread-local cells, 2026-10-21.** [T-TLS], `mem_tls` in
[L-LIB-MEM]'s table, the declaration's rewrite in `spec/core.md` and its
stability entry came to 11 lines. They were paid
for by restating [T-EFFECT-OP-RESULT], [T-REGION-FOREIGN] and
[T-MAP-KEY-GENERIC] as their rules alone, the history moved to
`docs/spec-history.md`: 14 lines saved. 3,543 lines, 70 pages.

**And for tuple map keys, 2026-10-21.** Widening [T-MAP-KEY], [E-MAP-ORDER]
and [L-LIB-MAP] came to one line net, inside the slack: 3,544 lines, 70
pages.

**And for 1.1.2's clauses, 2026-12-26.** They had taken the specification to
3,576 lines, 71 pages, and the kernel check said so. 36 lines of history and
argument came out of `spec/grammar.md`, `spec/semantics.md` and
`spec/types.md` (34c4c1b9); every rule and every example stayed. With what the
release's later clauses added it is 3,544 lines, 70 pages, on 2026-12-28.

> From [T-FN-TYPE-ROW-CARRIED], as it read:
>
> This needed saying because it was not true. The row lived only in the syntax
> someone wrote and never in the type, so `fn(i64) -> i64` and
> `fn(i64) -> i64 / {io}` were the same type here and nothing could compare them;
> one hand-written check covered direct call arguments and nothing else. Every
> other route dropped the row, which made each of them a way to hand a printing
> function to a `/ {}` row, to `par_map` past [T-PAR-MAP-PURE], to the
> missing-handler backstop [E-HANDLER-MISSING] says well-typed programs never
> reach, and to a package declaring `capabilities = []`.
>
> That is the rule for a value *arriving* at a written type. Calling one that
> arrived is the other half, and it was only carried by `let`. `let f = fs[0]`
> charged `io` and `for f in fs` charged nothing — the same program, one keyword
> apart — and so did a `match` payload, a tuple destructuring and a closure
> parameter. Each of those is a `for` loop away from a printing function running
> inside a `/ {}` function, on `par_map`'s workers, and in a package declaring
> `capabilities = []`. A call through a local that no binder accounts for is
> charged every row written in the *enclosing function's own signature* at a
> position with no field name — its list elements, its tuple components, its
> `Option` payloads. Scoped to that signature rather than to the program: the
> wider pool charged `io` to a function whose own element type declares no
> effects, on the strength of an unrelated declaration elsewhere in the file.
>
> And the pool is reached for only where nothing is known about the part. Where
> every binding the expression reads has a written type, *those* types say what
> came out: a tuple component, a `??` between two known carriers, a block around
> one. Each of those drew the pool anyway, so a `/ {}` body performing nothing
> was refused on the strength of an unrelated parameter — including a parameter
> whose own row is charged exactly, at every mention of it. Where both a field
> name and the binding's own type are known, the answer is their
> **intersection**: each over-approximates the true row, so the intersection
> does too, and it is the tighter of the two.
>
> An **empty** carried row is a fact, not the absence of one. A parameter written
> `fs: [fn(i64) -> i64]` says its elements perform nothing, and reading one out
> hands that on — but only non-empty rows were recorded, so `let f = fs[0]`
> looked unaccounted and drew the whole pool: a sibling parameter whose own
> *named field* holds an `io` function refused a `/ {}` body that performs
> nothing, which is the shape this clause already records as fixed, one scope
> level in.
>
> Reading a part out of a binding hands on *that* binding's sources, and so does
> copying one whole: `let f = step` is `step`'s row, not the pool. A plain named
> parameter is not a position "with no field name", but the copy fell through to
> the fallback anyway, so an unrelated `log: fn(str) / {io}` in the same
> signature charged `io` to a call through a pure `step` — while `xs.map(step)`
> written directly was accepted. The same program one `let` apart, again.
>
> A `type` name counts as the type it stands for, here as everywhere
> ([T-TYPE-ALIAS]). This is inferred from written syntax rather than from
> resolved types, and a row behind a name was not there: `f: Cb` for
> `type Cb = fn(i64) -> i64 / {io}` recorded an *empty* row, which then shadowed
> every fallback. One `type` line laundered `io` past all four of the guarantees
> above.

> From [T-FN-VALUE-ROW], as it read:
>
> *And for every name, not only a function's.* A binding spelled like an imported
> module made `binding.field` take the *module function's* row: an `io` field
> looked pure, so a printing function reached `par_map` and a `capabilities = []`
> package; and a pure field was charged an unreachable private helper's `io`, so
> a package that performs nothing failed to build in its consumer. A parameter
> spelled like an **effect** demanded a handler for an effect the body never
> performs. Both directions of one defect, and both are the rule below applied
> to a name that is not a function's.
>
> *And only when it is a function.* Scope decides at a **call** as well as at a
> mention: the two arms disagreed, so a *parameter* spelled like a private helper
> was charged that helper's row — a `capabilities = []` package broke in every
> consumer, and `par_map`'s purity proof failed, over one parameter's spelling.
> A local of that name is a different thing:
> a parameter spelled like a private helper charged that helper's row, which
> broke a `capabilities = []` package in every consumer and failed a `par_map`
> purity proof over a closure parameter's spelling. Scope decides, here as
> everywhere else.
>
> *However it is named.* `lib.shout` is the same function `shout` would be and
> carries the same row, and it did not: only the bare spelling was charged, so
> one `import` emptied the row and with it every rule that rests on it —
> `/ {}`, [T-PAR-MAP-PURE], [E-CONST]'s constant table, [T-REGION-FOREIGN],
> [E-HANDLER-MISSING]'s "well-typed programs never reach it", and a package
> declaring `capabilities = []`, which `grasm deps` then certified as performing
> nothing while it printed. A capability ceiling one `import` away from
> meaningless is not a ceiling.
>
> This is deliberately conservative: storing an effectful function and never
> calling it is refused, and the way out is to declare the row. The alternative
> was worse. A built-in higher-order method's function parameter is
> unconstrained by design, since `xs.map(|x| print(x))` is ordinary code — so a
> *named* effectful function passed to one had no row to check against, and
> `[1, 2].map(shout)` inside a `/ {}` function typechecked and printed. One hop
> further, `let fs = [uses]` and then `fs.map(call)`, went past `par_map`'s own
> purity check as well: the effectful function is never called in the source,
> only mentioned, and something else calls it. That reached through `/ {}`,
> [T-PAR-MAP-PURE], the [E-HANDLER-MISSING] backstop, and a package's
> `capabilities = []` ceiling.
>
> That covers a named function. A function value that arrives as a *parameter*
> carries its row on its written type instead, and mentioning one is the same
> permission as mentioning a name: `xs.map(f)` where `f: fn(i64) -> i64 / {io}`
> performs `io`, exactly as `f(x)` does. Only the direct call was charged, so
> `map`, `fold`, `filter`, `any`, `all`, `find` and `sort_by` each carried an
> effect past a declared row. `par_map` was checked, which is what made the hole
> look closed.
>
> A declared C function has no body to infer a row from and what it does is
> unknowable, so its row is `{io, unsafe}` — and that travels with the value.
> Without it, pushing `sqrt` into a `[fn(f64) -> f64 / {io}]` inside an `unsafe`
> block was accepted, and calling it back out ran libc from a function declaring
> nothing at all.

Closed on 2026-09-22: a second `var` of a name already bound in the same block
leaked what the first binding owned. `FnCx::bind` inserted into the innermost
scope map and dropped whatever entry was there, and `pop_scope_with_decs`
releases each name's *current* variable — so the shadowed one was simply lost.
It took an append to bite, which is why it went unseen: a bare string literal
is immortal and has no reference to lose, so `var t = "xy"` twice over is
clean while `var t = "xy"; t = t + "a"; var t = "zw"` exits 7 under
`GRASM_LEAK_CHECK=1`. `bind` now releases at the point of replacement, guarded
on the variable actually differing — `rebind` refines a type on the same one
and must not release — on the old type being boxed and not lent, and on the
block being live, since a call after a terminator is a verifier error.
[E-STR-CONCAT] carries the repro. Found while writing a conformance case that
reused a name the file already had, and present before that day's changes.


Closed on 2026-09-21: `fuzz_exits` disagreed on four programs in eighty-five,
and each was the same leak. A tuple literal of two or three elements is built
in one call, and the guard on that path asked `body_can_fail` — whether an
element could `fail`. An element can also leave by `return`, `break`,
`continue` or `try`, and when it did, the elements already built were
abandoned with nowhere to release them from. `elem_can_leave` asks the whole
question now, and T-TUPLE carries all four spellings; it exits 7 under
`GRASM_LEAK_CHECK=1` on the compiler before the fix.

Closed on 2026-09-21: `gitsigndiff` differed on eight cases in a hundred and
five, and four of them produced the *same* wrong hash — which is not what
eight independent errors look like. `\ No newline at end of file` is a note
about the line above it, not a line of the patch, and git's `patch-id` passes
over it. `packages/patchid` fell through to its state machine, where after a
hunk's lines are consumed the next line must begin `diff ` — so a marker there
ended the walk, and every diff touching a file without a trailing newline
hashed as its own first hunk. The failing commits shared a first file, hence
one hash for four inputs. The marker is skipped now, and the gate reports
105/105.

Closed on 2026-09-21: `grasm_sema`'s thousand-deep projection tests overflowed
the stack in a *debug* build and aborted the test binary. `analyze` recurses
once per level of nesting, and how deep a program may go is decided by the
checker's own "code is nested too deeply" limit — not by whichever stack the
caller happened to have. `grasm` establishes that by running its front end on
a 256 MB thread; a test calling `analyze` directly got cargo's thread instead.
The test helpers now take the same stack the compiler takes, and
`cargo test --workspace` passes in both profiles.

Closed on 2026-09-20, and the entry it replaces was wrong twice before it was
right. Two programs — `packages/aes-demo` and `apps/broker` — released a value
twice and segfaulted natively while running correctly under the interpreter.
Neither was a code-generation defect. Both were **objects compiled by an
earlier build of the compiler and reused by a later one**.

`build_native_incremental` caches one object per module in `.grasm-cache`
beside the output, and recompiles a module only when its key is missing. The
key was the module's name, its source, and the program's whole signature
surface — and nothing about the compiler doing the compiling. So a session
spent changing code generation and rebuilding left every cached object valid,
and each new binary linked yesterday's code.

Everything that made it look like a program bug follows from that:

* *The output path mattered.* The cache lives beside the output, so `-o /tmp/a`
  and `-o /tmp/sub/a` are different caches with different staleness.
* *Padding the source fixed it.* It changes the key, so the module recompiles.
* *The same function emitted two releases in one program and three in another.*
  One of those was read from a stale object.
* *`difftest` never saw it.* It builds into a fresh directory per run, so its
  cache is always cold — which is also why the gate was right and the bug was
  real at the same time.
* *Instrumenting the backend printed nothing.* Nothing was being compiled.

The fix is `compiler_fingerprint()` in the cache key: the version, and the
executable's size and modification time, which cost one `stat` and change for
a user who upgrades as surely as for a developer who rebuilds. With it, a
compiler rebuild invalidates the cache; without it, a released upgrade would
silently mix old objects into new binaries. With a cold cache both programs run
clean, `usecheck` reports no use-after-free, and the previously failing
difftest slice is 71 of 71.

**`leakcheck` was red on `E-VALUE-SEMANTICS.gr` (16 allocations at exit) --
*closed*.** Found on 2026-10-15. On 2026-10-19 the program prints `leak check:
nothing live at exit` and the gate reports 0 leaking of 579 checked; the commit
that fixed it was not recorded here.

`scripts/usecheck.sh` and the `poison` feature stay. They are what turned an
intermittent segfault into a named, repeatable `use after free`, and the gate
`leakcheck` cannot replace.

F92 was open here and is fixed: a loop body is a block in statement position,
so its last expression is handed to nobody, and neither `while` nor `for`
released it.  See `ProjectGold/FINDINGS.md`.

Closed on 2026-08-17, all four found by writing a calculator in the language
rather than by a test: a closure in a `match` arm could not see the arm's own
pattern binding (S3 — a correct program had no spelling); the `--native` refusal
for a closure inside `Some(...)` in an arm stated a false reason and offered a
fix the source already contained; `&&` and `||` were reported as "unexpected
character `&`" with no mention of `and` and `or`; and a range's "no method" help
proposed `fn count(range, ...)`, a signature nobody can write.

Closed on 2026-08-16: the effect-row fallback pool (and the mechanism behind
it), writes through a `ref` under `--native`, returning a closure under
`--native`, and the UFCS help text.

This file is not empty because nothing is wrong — it is empty because what was
wrong is listed above as closed. The next round of evaluation is what refills
it.

## Representation limits

These are not defects. Nothing here is broken against a clause, and no gate is
red because of them -- they are things the language does not have yet, and the
reason a program can be correct here and still not be the right program to
write here. They are collected because the first person outside this repository
to port a real application hit every one of them in a week, and the list is
more useful than the sum of the clauses that imply it.

**One float width, no packed layout.** *Narrowed on 2026-10-19 by
[T-INT-FIXED], and on 2026-10-20 by [T-U64].* `i8 i16 i32 u8 u16 u32 u64` are
types of their own that wrap at their width in both engines, checked against
an exact oracle by `scripts/fuzz_intwidth.py`; a `u32` hash no longer wants
masking by hand, and a 64-bit hash (FNV, xxhash, SipHash) prints, compares and
divides as the unsigned number it is. What is still missing: `usize` and `f32`
are refused rather than implemented, so code that packs binary32 still writes
the bit layout itself. Every integer is held in 64 bits in a list or a struct
-- a `[u8]` is not a byte array, and there is no C struct layout -- and
`bytes` indexing still answers an `i64`.

One edge of `u64` is a limit rather than a defect. A `match` pattern on a
`u64` names 0 to 2^63 − 1: the parser folds a pattern's minus sign into its
literal, so `-1` and `0xFFFF_FFFF_FFFF_FFFF` arrive as the same number and
cannot be told apart; a value from 2^63 up is matched in a guard, `n if n ==
0xFFFF_FFFF_FFFF_FFFF`, and both spellings in a pattern are refused rather than
read either way.

Closed on 2026-10-20, found while writing `u64`'s `^`: `i64`'s `^` clamped its
exponent at 4294967295 in both engines (`wrapping_pow` takes a `u32`), so
`3 ^ 4294967296` printed 830436559519656619, the answer for `3 ^ 4294967295`,
where [E-ARITH-INT] wrapping gives 2491309678558969857. The two engines agreed,
so no agreement gate could see it. Both now multiply over every bit of the
exponent, and `scripts/fuzz_intwidth.py` draws exponents past 2^32.

**No mutable byte buffer.** *Closed on 2026-10-15 by [L-LIB-BYTES-WRITE].*
`bytes_filled(n, byte)` makes a buffer and `set`, `fill` and `copy_from` write
into it, under both engines, with the same panics from each. Measured on 24
million bytes, each written and then read: **25 MB** of resident memory and
0.37 s, against **196 MB** and 0.79 s for the same loop over a `[i64]`. So the
eightfold memory difference this entry used to predict is gone, and the byte
buffer is also about twice as fast, because a byte of cache is a byte.

What a write costs, and why there is no `push`: a `bytes` may be a *window* on
a larger allocation, since `slice` does not copy, so every write first checks
that nothing else can see the buffer and copies it when something can
([E-COW]). The check is one atomic refcount test and two comparisons, which is
what the timing above includes. Growing a buffer would move the allocation out
from under every window on it, so the length is fixed. A buffer that grows is
a `ByteBuilder` ([L-LIB-BUILDER]), below.

What remains is the integer width above, not the buffer: a `[f64]` of samples
is still eight bytes a sample, and packing binary32 still means writing the bit
layout by hand.

**No SIMD.** No intrinsics and no autovectoriser. `docs/performance.md`
records the one measurement taken against this: the flat struct-list sum is
scalar in both Grasm and Rust, so vectorisation is not what the geomean gap is
made of -- but it is also not available when a program wants it.

**No shared mutable state across threads.** `par_map` and `par_filter` require
an empty effect row and will not reach a `ref` from an enclosing scope, and a
task cannot be spawned per element of a list. A worker pool over a shared
tile cache -- `rayon` plus an `Arc<Tile>` -- has no direct expression. This is
the ordering guarantee and the replay guarantee being paid for, not an
oversight, but the cost is real and belongs here.

**No mutable globals, statics or thread-locals.** A handler cannot hold state
between invocations. A fresh-id counter, a lazily built transform cache and a
thread-local "current colour space" all have to be restructured -- the state
moves onto the value it belongs to and the context is threaded explicitly.
This is what makes a recording replayable, and it is also a rewrite of any
code that assumed otherwise.

**No pointer identity.** No address-keyed memo table and no weak map, so a
cache over a graph needs keys the program invents and maintains.

**No file handles.** Whole-file reads and writes plus ranged access --
`read_bytes_at`, `append_bytes`, `file_size`, `sync_file`, `rename_file`.
There is no reader object, no `seek`, no `mmap` and no streaming encoder.
Random-access container parsing works, by offset arithmetic rather than by a
cursor.

**No string builder.** *Closed on 2026-10-21 by [L-LIB-BUILDER].* `str` is
immutable, so `s = s + x` in a loop is quadratic under `grasm run`; the
external port measured roughly 2.4 s for 400,000 appends. `StrBuilder` and
`ByteBuilder` append in amortized constant time in both engines and stay
values -- a copy is a copy, before and after an append, which
`scripts/fuzz_builder.py` checks against a Python model through variables,
struct fields, list elements and `inout` parameters. Measured with
`scripts/builder_bench.py --sizes 100000,200000,400000,800000 --reps 2`
(best of two, on a loaded machine; growth per doubling is the number that
survives load):

    run           100000      200000      400000      800000   growth per doubling
      str  s = s + x          0.505s      1.311s      4.964s     30.907s   2.6x 3.8x 6.2x
      str  StrBuilder         0.041s      0.071s      0.138s      0.266s   1.8x 1.9x 1.9x
      bytes  b = b.concat(x)  0.394s      0.965s      2.556s     10.110s   2.5x 2.6x 4.0x
      bytes  ByteBuilder      0.045s      0.064s      0.120s      0.246s   1.4x 1.9x 2.0x

    native        100000      200000      400000      800000   growth per doubling
      str  s = s + x          0.005s      0.006s      0.006s      0.007s   1.3x 1.0x 1.2x
      str  StrBuilder         0.004s      0.005s      0.007s      0.011s   1.2x 1.3x 1.6x
      bytes  b = b.concat(x)  0.408s      0.996s      2.483s      9.865s   2.4x 2.5x 4.0x
      bytes  ByteBuilder      0.004s      0.005s      0.006s      0.008s   1.1x 1.2x 1.4x

Linear doubles; quadratic quadruples. Both builders double in both engines,
where the interpreter's `s = s + x` and both engines' `bytes.concat` go
past 4x at 800,000 -- 116 times slower than the builder for text under
`grasm run`, 1,200 times for bytes natively. The compiled `s = s + x` was
already linear: it appends in place when the string is the only holder of
its buffer (docs/performance.md, "A chained append was quadratic"); that
rewrite has no interpreter counterpart and no `bytes` one, and a builder does
not depend on recognising the shape.

**A union error cannot be narrowed.** `(A|B)` can be raised, propagated and
printed, but not destructured back into its arms. The way to branch on which
failure occurred is to declare one sum type and match it.

**The C boundary takes four types.** `extern fn` exists and the C ABI import
is zero-cost, but `[T-EXTERN-POINTER]` allows a parameter to be `i64`, `f64`,
`str` or `bytes` and nothing else. No struct by value, no callback, no opaque
pointer handed back and forth. That is enough for `cos` and for a syscall and
not enough for most real C libraries, which hand you a `struct` or want a
function pointer. A review called this "hard isolation from the C ecosystem",
which overstates it -- the boundary exists and declaring it is how a package
admits to crossing it -- but the narrow type set is the real limit behind that
complaint.

**No widget toolkit. A window, as of 2026-10-15.** The windowing half of this
entry is closed: `packages/sdl` binds SDL2 and `packages/sdlevent` decodes its
events, with `scripts/sdltest.sh` creating a real window, renderer and
streaming texture under `SDL_VIDEODRIVER=dummy` and measuring **0.4 ms a
frame** for generate-upload-clear-copy-present at 256x256 RGBA. The entry
claimed there was "no FFI shaped to bind one", and that was the part worth
retracting -- handles as `i64` and out-params as `bytes` were enough, and no
builtin was added.

What is still missing is everything above the window: no buttons, sliders,
text fields, menus or layout, and no glyph rasteriser, so text means binding
SDL2_ttf or writing one over the font tables that already exist (`sfnt`,
`glyf`, `cmap`, `fontmetrics`). Nothing addresses the GPU in any package, and
the wasm build ships the interpreter without reach into the DOM. A library
that passes structures by value or wants a callback -- raylib, Cocoa through
`objc_msgSend` -- still cannot cross the boundary at all.

**Raw memory stops at the process's own allocations.** *Added on 2026-10-21
with [L-LIB-MEM] and [L-LIB-ATOMIC].* What is not there yet, each on purpose:

- *Closed in S1 part three:* an `extern fn` takes and returns `addr`
  ([T-EXTERN-POINTER]). Under `grasm run` an address C returns points into no
  allocation the sandbox made, so every access through it is refused, and an
  address the sandbox made cannot be handed to C at all: memory C owns, and C
  reading memory Grasm allocated, need a compiled build.
- There is no `mem_copy` or `mem_fill`; a loop of loads and stores does it.
  Nor is there a way to move bytes between raw memory and a `bytes`.
- `mem_size_of` and `mem_align_of` answer for layout types only. A struct has
  no layout a program may rely on, so a runtime written in Grasm writes its
  own offsets down.
- Atomics were observed from one thread until S1 part three. Threads C starts
  now run Grasm ([T-FN-ADDR]), and a CLI test and `scripts/fuzz_tls.py` add to
  one counter from up to six of them and get the exact total; the orderings
  weaker than sequential consistency are still untested, because a compiled
  build makes every ordering sequentially consistent.
- The interpreter's addresses are made up and its sandbox is bounded only by
  the host: an allocation larger than 2^40 bytes is refused by both engines,
  and one the host cannot meet panics, but a large one that the host *can*
  meet is held in full, as a compiled build's would be.

**C reaching Grasm is native only.** *Added on 2026-10-21 with [T-FN-ADDR],
[L-LIB-CALL-C] and [T-EXPORT].* What is not there yet, each on purpose:

- `grasm run` cannot make machine code for a Grasm function, so it cannot give
  C one: handing C a function's address (a `qsort` comparator, a signal
  handler) panics there and works compiled, and an `export fn` is not in the
  interpreter's process for `dlsym` to find. Those programs are tested by CLI
  tests and `scripts/fuzz_fnaddr.py`, natively. The interpreter does call C
  through an address C handed it, and Grasm through a Grasm address.
- No variadic C function (`printf`), no struct passed or returned by value, and
  no closure as a callback: a closure has an environment C cannot pass, so a
  callback that takes a `void *` context gets an `addr` instead.
- `grasm run` and the TIR interpreter call C only in the shapes
  `crates/grasm_interp/src/ffi.rs` enumerates: at most three arguments, and no
  mixed integer and `f64` shapes past two. A compiled build calls any shape.
- A callback C runs on a thread it made gets the stack floor the main thread
  would have, so deep recursion on a small C-made stack can fault rather than
  panic.
- Names beginning `grasm_` cannot be exported, so a runtime written in Grasm
  cannot yet define the symbols `libgrasm_rt_abi.a` does; S5 lifts that for the
  package that replaces it.
- Executables are `arm64`, whose code pointers are not signed. An `arm64e`
  target would have to sign in `mem_fn_addr` and authenticate in `call_c`.

**A tuple key costs a probe.** *Added on 2026-10-21 with tuple keys
([T-MAP-KEY]).* A compiled lookup builds the key's tuple and then a probe
key from its components, one allocation each, where a `str` probe reuses a
buffer: 2,000,000 lookups in a 1,000-entry map took 64 ns each with a `(i64,
i64)` key, 53 with the same two parts joined into a `str`, and 26 with them
packed into one `i64` (three interleaved runs each, all within a
nanosecond). A borrowed probe that hashes the components where they lie
would close most of it; S5 rewrites the map and is the place for it.

**Thread-local cells hold a word.** *Added on 2026-10-21 with [T-TLS].* What
is not there yet, each on purpose:

- A cell holds one layout type; a pool or a struct of per-thread state is an
  `addr` cell pointing at memory the thread allocates the first time it finds
  the cell zero.
- Natively a thread's block holds every cell of the program and is made the
  first time the thread asks for any, by a runtime call per `mem_tls`; S3 may
  lower it to the platform's own thread-local variables.
- `grasm run` has one thread and one of each cell. The TIR interpreter reads
  the declarations and the operation, and gives each cell an address as
  `grasm run` does, but the bytes behind it wait for the raw-memory sandbox
  another branch is adding there: until the two meet, a program using a cell
  fails `scripts/tirinterp.sh` as the other raw-memory programs do.

## Nothing open

The six defects that were open on 2026-08-17 are closed:

* an incremental `--native` rebuild shipped a **stale imported constant** — the
  cache keyed a module's object on its own source and on the program's
  *signature* surface, and a signature omits a constant's value. Now keyed on a
  fingerprint of everything the object read, which is the rule rustc's
  incremental engine uses.
* an **effect operation's result** was not row-checked, so a handler could hand
  a printing function through an empty-row result and a `capabilities = []`
  package reached `io`. `check_expr` returned early for a closure after
  checking the closure's own row.
* the **registry** was found only when the working directory was exactly the one
  holding `.grasm/` — the walk up was by `parent()` from a relative path, which
  has no parents.
* [L-LIB-SORT-BY] said a sort key "must be `i64`, `f64` or `str`" while tuple
  keys worked; [T-REF-WRITE] said the compiled backend refuses writes through a
  reference, a day after it stopped doing so.
* a **deeply nested tuple literal** cost O(n³) to check — 1000 levels took 7.8
  seconds, now 31 ms.

## S3 — the checker did not enforce [T-GENERIC-TYPE] — *closed*

`let r = Good(1)` for `type Res[T, E]` passed `grasm check`, ran under `grasm
run` and was refused by `--native`. The clause said the annotation was the
language's rule and one engine of three enforced it.

Closed on 2026-08-25 by teaching the checker, which is what the clause asked
for. The check waits for inference to finish, so a parameter a *later* line
fixes is still determined: `let a = Good(1)` followed by a call wanting
`Res[i64, str]` compiles everywhere. The backend reads the checker's answer
rather than inferring from the constructor's arguments alone, which is what it
had been doing and why it refused a program the checker had settled.

## S3 — over-strict, effect-row inference

### The fallback pool — *removed*

[T-FN-TYPE-ROW-CARRIED] (`experimental`). Closed on 2026-08-16, and then the
mechanism behind it was deleted. The type checker publishes the row of every
function-valued expression it types and of every call site whose callee is not
an expression of its own; the effect pass reads that. The syntactic
reconstruction — a map of name to sources, a pool of every function value a
body mentions, the rows a signature writes at nameless positions, and the
per-binder special cases that fed them — is gone, 511 lines of it.

There is no fallback pool to be over-strict any more, so the shape recorded
here (a `match` payload charged a sibling parameter's row) cannot recur.

### `--native` — *no gaps in the repository's programs*

Every program in `spec/conformance/`, `examples/`, `projects/` and
`benchmarks/` compiles natively: **223 identical across all three engines, 0
unsupported, 0 leaking.**

The §11 table listed seventeen shapes the backend refused and now lists two,
neither of which is a defect: a generic sum constructor that leaves a type
parameter undetermined, which is the language's rule ([T-GENERIC-TYPE]) rather
than one engine's, and polymorphic recursion, which is what monomorphization
is. `scripts/nativegaps.sh` proves the list matches the compiler in both
directions, over 55 cases, comparing output, exit code and leaks.

Closed on 2026-08-16: writes through a `ref` (including around a cycle) and
returning a closure. Closed on 2026-08-24 and 25: the prelude's `IoError`
variants, a range held as a value, `map` with a function returning nothing,
`==` on two bare `ref`s, a call through a non-name callee, a `fold` seeded with
an unannotated `map()`, a closure whose parameter types nothing local fixes, a
type parameter only in a function result, every way of using an effect handler
as a value, a UFCS call of a generic free function, generic `type` declarations
for both structs and sums, and `fail` inside a fallible closure passed to `map`. Closed on 2026-08-25:
interpolating a unit whose type was inferred rather than annotated (F45), and
`return` of an `if` whose every branch fails (F46) — the second a Cranelift
verifier failure, so a defect rather than a gap. Closed on 2026-08-26: a write
through a `ref` to a sum, which [T-REF-VALUE] always described and the
implementation excluded along with the structs (F48), and a handler operation
capturing a unit, which panicked inside Cranelift rather than refusing
anything (F50), and a closure declared inside another closure, which was
refused for every representation and had never been written down as a gap
(F51), and an empty `map()` as an element of a list literal, which was the
one position that asked the probe rather than the lowering (F52), and a range reaching a method from any shape that produces one rather
than only from a name -- which also gave the range type the spelling `range`,
so one can be a parameter, a result or a field (F53); and `fold`,
`unwrap_or`, `expect` and `parse_int_base` where the backend has to name a
call's result type rather than a receiver's (F54). And a write *inside* a referent, `r.value[0] = v`, refused
at two sites one level apart while reading the same place always compiled
(F56). Closed on 2026-08-27: a handler left installed when a `fail` or
`return` leaves its `with` block, which answered from the wrong handler and
then from a dead frame (F59), and the `return` itself, whose following
statement was emitted past the terminator (F60), and the same for `break`
and `continue`, which leave the block without leaving the function (F61); and the handler's
captures, which every one of those four exits kept (F62); and a `region`, a
plain block or an `unsafe` block that was left early, whose following
statement was emitted past the terminator (F63); and a `parallel` block's
task list, kept by every early exit, whose statement had the same fault
(F64); and a list, map, tuple or struct literal under construction,
abandoned when an element or field left the function (F65); and reading
`.value` through a captured `ref`, which [T-REF-CAPTURE] is the clause for
(F67).

## S4 — diagnostics

### `x.f()` does not reach a library free function — *closed*

Closed on 2026-08-16 by narrowing the clause rather than widening the
implementation. [L-UFCS] now says the language's own free functions are not
methods of any type, and `"hi".print()` is refused with help that names the
spelling that works — `"hi" |> print`, which was always there and is charged
the same row a call is. The old help offered UFCS for `print`, which is the
call it had just refused.

## `ProjectGold/30-async-chat` crashed under the native backend — *not the compiler*

Recorded by `scripts/allgates.sh`'s `gold` gate on 2026-10-07: the interpreter
ran it to completion (21 lines); the native build stopped after three and
exited with a varying signal -- SIGSEGV, SIGBUS, SIGTRAP, and once `panic:
expected a list`. A signal that changes between runs of the same binary is
memory corruption rather than a logic error. It failed three times out of
three, and the compiler built from the commit before that day's compile-speed
fix failed identically, so it was not a regression from that fix.

**It no longer reproduces.** On 2026-10-15 the program built native and ran
**eight times out of eight** at exit 0, byte-identical to `expected.txt`, and
the `gold` gate reports **44 agreeing, 0 failing, 0 blocked** -- every project
it has, interpreter against bundle against native. `ProjectGold/30-async-chat/`
has not been touched since 2026-08-18, so what changed is the compiler, not
the program.

**No commit fixed it, because no commit broke it.** The bisect was run on
2026-10-15 and stopped at its first step, which is the step that tests the
endpoint rather than assuming it: the compiler built from `411812f`, the last
commit before the failing gate run, builds this program and runs it **16
times out of 16** clean. Whatever happened on 2026-10-07 was not a property
of that compiler, so there is no fixing commit to name and the five audit
fixes of 2026-10-12 are not what closed it.

Two hypotheses survive, and the evidence separates them:

* **CPU load alone: ruled out.** HEAD runs it 16 of 16 clean at load average
  70-112 on eight cores, and the 2026-10-07 commit does the same.
* **Memory pressure, or something about running inside the full suite:
  untested.** The failure was seen while `allgates.sh` was running the whole
  corpus, in the week a commit message records the machine reaching load 146
  and another records seven fuzzer failures that were "the machine again".
  Under swap thrash macOS can deliver SIGBUS on a page-in and SIGSEGV where a
  stack cannot grow, which fits a signal that changes between runs better
  than a code-generation defect does. Nothing here reproduces that state on
  purpose, so this stays a hypothesis.

The one condition not retested is the original one: this program running
*inside* a full gate suite rather than alone.

Two things in the original entry were wrong, and both pointed the next reader
away from the defect:

* It said the program "combines sockets with `concurrent`". The word
  `concurrent` does not appear in `main.gr` and never has. The program is
  explicitly **single-threaded** -- "one thread, three clients" -- and
  multiplexes with `net_wait`, because `spawn` carries no `net` capability.
* It therefore named the wrong place to look. The socket layer under
  `net_wait` is the place; threads are not involved.

An intermittent memory corruption that disappears without a diagnosis is not
the same as one that was fixed. Until a bisect names the commit, the bug class
cannot be called gone -- only this reproducer can.

## `bytes.to_str()` is lossy without saying so

`bytes_of([65, 200, 201, 66]).to_str().to_bytes()` answers
`[65, 239, 191, 189, 239, 191, 189, 66]`: each byte that is not valid UTF-8
on its own becomes U+FFFD, the replacement character. The round trip is not
one.

What makes it a defect rather than a documented conversion is that nothing
says so at the time. The `str` reports `len()` of 4 -- the number of bytes
that went in -- so a caller measuring it sees no loss. The three-byte
replacements only appear on the way back out.

`read_file` refuses a file that is not valid UTF-8, which is the right
answer for something that must produce a `str`. `bytes.to_str()` accepts the
same bytes and quietly mangles them, so the two disagree about whether a
`str` is UTF-8.

Found through `gitsigndiff`: `packages/patchid` must hash the bytes git
hashed, and `git show` of a commit adding a file with no NUL bytes in its
first few thousand treats that file as text and emits its bytes as added
lines. Four diffs out of a hundred and five in that corpus contain such
bytes, and the patch-id came out wrong for exactly those four -- not because
`canonical` is wrong, but because the diff it was given was no longer the
diff git read. An ASCII diff of the same shape agrees to the character.

Two ways out, and it is a language decision rather than a local fix:

* `to_str()` refuses invalid UTF-8, matching `read_file`, and a caller
  wanting raw bytes keeps them as `bytes`;
* or the round trip is made exact, which means a `str` may hold bytes that
  are not text, and every operation on it has to say what it does with
  them.

Until that is settled, a Grasm program cannot compute a patch-id over a
diff that is not valid UTF-8, and `packages/pidtest` therefore uses
`read_file`, which refuses one, rather than `read_bytes().to_str()`, which
would read it and hash the wrong bytes. A refusal is the honest answer; the
alternative was a confident wrong id.

`scripts/patchid_corpus.py` keeps such diffs out of the corpus and counts
them, and `gitsign_diff.py` asserts the count against a limit, so the
limitation cannot grow quietly.
