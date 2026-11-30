"""The content of each page. The chrome lives in `site.py`."""

E = "&amp;"


from site_highlight import code  # noqa: E402,F401
import os  # noqa: E402

import site_markdown  # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def markdown_file(rel):
    """A document from the repository, rendered as this page's body."""
    with open(os.path.join(_ROOT, rel)) as f:
        return site_markdown.render(f.read())


PAGES = {}


# The ProjectGold programs that run in a browser, and the phrase the page uses
# for each. A page beside the program is the evidence: a program with no HTML
# does not run in a tab, whatever its directory is called.
WEB_APPS = {
    "32-fullstack-counter": "a fullstack counter",
    "33-user-registration": "user registration",
    "34-voting-app": "a voting app",
    "35-blog-dashboard": "a blog dashboard",
    "36-markdown-editor": "a markdown editor",
    "38-upload-gallery": "an upload gallery",
    "39-chat-router": "a chat router",
    "40-collaborative-todo": "a collaborative todo list",
    "41-spa-router": "a SPA router",
    "42-realtime-analytics": "realtime analytics",
}


def browser_apps():
    """How many ProjectGold programs run in a tab, and which ones.

    The page said twelve and named twelve, and three of the names do not run
    in a browser: `43-weather-mashup` and `44-ecommerce-cart` have no page
    beside them, and neither does `37-user-auth`, which the sentence folded
    into the registration one. A hand-written list of examples drifts exactly
    the way a hand-written count does, so the number and the names both come
    from the tree, and a directory this map does not know about fails the
    build rather than going quietly missing from the sentence.
    """
    root = os.path.join(_ROOT, "ProjectGold")
    found = sorted(
        d for d in os.listdir(root)
        if os.path.isdir(os.path.join(root, d))
        # A `main.gr` is what makes it a program rather than the playground's
        # own host directory, which also holds a page. Not a manifest: five of
        # these ten have no grasm.toml.
        and os.path.exists(os.path.join(root, d, "main.gr"))
        and any(f.endswith(".html") for f in os.listdir(os.path.join(root, d)))
    )
    unknown = [d for d in found if d not in WEB_APPS]
    gone = [d for d in WEB_APPS if d not in found]
    if unknown or gone:
        raise SystemExit(
            "the browser applications the site names no longer match the tree.\n"
            + "".join(f"  ships a page, unnamed here: {d}\n" for d in unknown)
            + "".join(f"  named here, ships no page: {d}\n" for d in gone)
            + "Fix WEB_APPS in scripts/site_pages.py. The count on the page "
            "comes from this list, so a stale list is a wrong number."
        )
    names = [WEB_APPS[d] for d in found]
    return len(found), ", ".join(names[:-1]) + " and " + names[-1]



def doc_table(rel, after):
    """The markdown table that follows `after` in a document, as HTML.

    A benchmark table copied onto a page is a benchmark table that stops being
    the measurement -- the 21 ms harness artefact lived on in two published
    copies after the one in the scorecard was fixed. So the page renders the
    record, and a record whose shape changes fails the build here rather than
    going stale quietly.
    """
    with open(os.path.join(_ROOT, rel)) as f:
        lines = f.read().splitlines()
    try:
        at = next(i for i, line in enumerate(lines) if after in line)
    except StopIteration:
        raise SystemExit(
            f"{rel} no longer has the line the site anchors a table to: "
            f"{after!r}. Either the record moved or the table went; the page "
            "that renders it has to follow."
        )
    # The anchor may be the header row itself, or a sentence above the table.
    start = at if lines[at].startswith("|") else next(
        i for i in range(at + 1, len(lines)) if lines[i].startswith("|"))
    end = start
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    return site_markdown._table(lines[start:end])



def verdicts():
    """The supply-chain verdicts, as a table each row of which resolves in turn.

    `data-result` is the answer; `data-state` is what is currently shown. The
    script moves the second to the first, so with JavaScript off the table
    still renders — just already settled.
    """
    rows = [
        ("Grasm", "refused", "COMPILE ERROR", "inferred effects (io) exceed the declared ceiling ([])"),
        ("Rust", "clean", "builds clean", "std::fs is ambient; no capability is recorded"),
        ("Go", "clean", "builds clean", "os.ReadFile is importable by any package"),
        ("Python", "clean", "compiles clean", "open() needs no import and no declaration"),
    ]
    out = ['<div class="verdicts">']
    for name, state, verdict, why in rows:
        mark = "«icon_check»" if state == "refused" else "«icon_x»"
        out.append(
            f'<div class="verdict-row" data-result="{state}">'
            f'<span class="lang">{mark}{name}</span>'
            f'<span class="out">{verdict}</span>'
            f'<span class="why">{why}</span></div>'
        )
    out.append("</div>")
    out.append('<div class="actions">'
               '<button class="btn ghost" data-run-verdicts>Run it again</button></div>')
    return "".join(out)


# ---------------------------------------------------------------- index

PAGES["index.html"] = (
    "Grasm is a systems language where a dependency cannot reach further than its manifest allows.",
    """
<section class="lp-hero">
  <div class="lp-wrap">
    <div class="lp-hero-grid">
      <div>
        <span class="pill"><b>v«version»</b> Now available — read the status</span>
        <h1>Code that can’t overstep.</h1>
        <p class="lede">Grasm is a systems language where a dependency cannot
        reach further than its manifest allows. Overstep, and it is a compile
        error.</p>
        <div class="actions">
          <a class="btn" href="start.html">Get started <svg class="gl" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h13M13 6l6 6-6 6"/></svg></a>
          <a class="btn ghost" href="#try"><svg class="gl" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg> Try to break it</a>
        </div>
      </div>
      <div class="lp-art">
        <div class="head"><i></i><i></i><i></i> mathlib/grasm.toml</div>
        <div class="toml"><span class="cm">[package]</span>
<span class="k">name</span> = <span class="v">"mathlib"</span>
<span class="k">version</span> = <span class="v">"1.0.1"</span>
<span class="k">capabilities</span> = <span class="v">[]</span></div>
        <div class="deny">
          <span><b>read_file("/etc/passwd")</b>
          performs [io], permits []</span>
          <span>build failed</span>
        </div>
      </div>
    </div>
    <div class="lp-stats">
      <div><b>«difftest»</b><span>programs, every engine identical</span></div>
      <div><b>«hello_kb» KB</b><span>hello-world, statically linked</span></div>
      <div><b>«packages»</b><span>libraries, all written in Grasm</span></div>
      <div><b>«gates»</b><span>gates, judged by exit code alone</span></div>
    </div>
  </div>
</section>

<section class="lp-sec" id="try">
  <div class="lp-wrap lp-center">
    <span class="pill">Interactive</span>
    <h2>Sneak one past the compiler.</h2>
    <p class="sub">A trusted math library ships a patch release. Add the line
    that reads a file, loosen the manifest, and watch four toolchains react.</p>
  </div>
  <div class="lp-wrap">
    <div class="demo">
      <div class="ed">
        <div class="bar"><i></i><i></i><i></i><b>mathlib</b></div>
        <div class="file">grasm.toml</div>
        <pre><span class="cm">[package]</span>
<span class="kw">name</span> = <span class="st">"mathlib"</span>
<span class="kw">version</span> = <span class="st">"1.0.1"</span>
<span class="kw">capabilities</span> = <span class="st">[]</span></pre>
        <div class="rule"></div>
        <div class="file">src/lib.gr</div>
        <pre><span class="kw">fn</span> <span class="fn">add</span>(a: <span class="ty">i64</span>, b: <span class="ty">i64</span>) -&gt; <span class="ty">i64</span> {
    a + b
}</pre>
      </div>
      <div class="run">
        <h4>grasm build &#183; and the same patch elsewhere</h4>
        <div class="term">
          <div class="chrome"><span class="dot"></span><span class="dot"></span><span class="dot"></span>
            <span>app — grasm build</span></div>
          <div class="body"></div>
        </div>
        <p class="more"><a href="playground.html">Open the full playground &#8594;</a></p>
      </div>
    </div>

    <h2 class="reveal">The same attack, four toolchains</h2>
    <p class="reveal">A trusted pure library’s 1.0.1 starts reading
    <code>/etc/passwd</code>. <code>scripts/security_bench.sh</code> runs it
    against four toolchains on every green build. Three of them ship it.</p>
"""
    + verdicts()
    + """
    <p class="note"><strong>This is the reason the language exists.</strong>
    xz-utils, event-stream, SolarWinds: the attack is always the same shape,
    and the answer everywhere else is a runtime sandbox or a human reading the
    diff. Here it is a type error.</p>
  </div>
</section>

<section class="lp-sec">
  <div class="lp-wrap">
    <h2>Three ideas. One language.</h2>
    <p class="sub">They were built to compose. Each one closes a hole the
    other two leave open.</p>
    <div class="ideas reveal">
      <div class="idea">
        <img class="art" src="art/capabilities.svg" alt="An effect reaching the ceiling a package declared, and stopping there" width="440" height="200">
        <div class="say">
          <h3>Capabilities</h3>
          <p>A package states the effects it may perform. Exceed it, and the
          build fails in every consumer. Not in review. Not at run time.</p>
        </div>
      </div>
      <div class="idea">
        <img class="art" src="art/tiers.svg" alt="Three tiers of ownership, stacked" width="440" height="200">
        <div class="say">
          <h3>Ownership in tiers</h3>
          <p>Values by default. A region when a scope owns its allocations. A
          generational reference when a graph needs one. No lifetime
          annotations, anywhere.</p>
        </div>
      </div>
      <div class="idea">
        <img class="art" src="art/engines.svg" alt="Four engines converging on one answer" width="440" height="200">
        <div class="say">
          <h3>Four engines, one answer</h3>
          <p>Interpreter, bundle, ahead-of-time native, and wasm. Instant
          feedback while you build, a binary when you ship, the same program in
          a browser.</p>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="lp-sec lp-dark">
  <div class="lp-wrap lp-center">
    <span class="lp-badge"><i></i>Checked on every green build</span>
    <h2>Four engines.<br><span class="sheen">One answer.</span></h2>
    <p class="sub">Develop against the interpreter, ship a native binary, run
    the same program in a browser. The interpreter is normative; the other
    three have to match it byte for byte.</p>
  </div>
  <div class="lp-wrap">
    <div class="lp-three reveal">
      <div class="lp-prog">
        <div class="head"><b>One program</b><span>hello.gr</span></div>
        <pre><span class="kw">fn</span> <span class="fn">main</span>() {
    <span class="fn">print</span>(<span class="st">"hello from grasm"</span>)
}</pre>
        <div class="foot">+ «difftest» more in the corpus, every run</div>
      </div>
      <div class="lp-rows">
        <div class="lp-row ref">
          <span class="ic">«icon_terminal»</span>
          <span class="who"><b>Interpreter</b><span>grasm run hello.gr</span></span>
          <span class="tag">normative</span>
        </div>
        <div class="lp-row">
          <span class="ic">«icon_package»</span>
          <span class="who"><b>Bundle</b><span>grasm build hello.gr</span></span>
          <span class="tag">one file</span>
        </div>
        <div class="lp-row">
          <span class="ic">«icon_cpu»</span>
          <span class="who"><b>Native</b><span>grasm build --native</span></span>
          <span class="tag">«hello_kb» KB</span>
        </div>
        <div class="lp-row">
          <span class="ic">«icon_flow»</span>
          <span class="who"><b>Wasm</b><span>--target wasm32</span></span>
          <span class="tag">no OS</span>
        </div>
      </div>
      <div class="lp-answer">
        <b>One answer</b>
        <div class="out"><span class="dim">$ stdout &#215;4</span>hello from grasm</div>
        <div class="big">0<span>mismatches, across every<br>engine and both architectures</span></div>
        <div class="gates"><span>difftest</span><span>crosstest</span><span>wasmtest</span></div>
      </div>
    </div>
    <div class="lp-tiles reveal">
      <div><b>«difftest»</b><span>programs, interpreter and native and bundle identical</span></div>
      <div><b>«cross»</b><span>of them again, cross-compiled to x86_64</span></div>
      <div><b>«wasm_ok»</b><span>identical in the browser engine</span></div>
      <div><b>«gold»</b><span>whole applications, agreeing on every engine</span></div>
    </div>
  </div>
</section>

<section class="lp-sec">
  <div class="lp-wrap">
    <div class="split">
      <div>
        <h2>Effects live in the type.</h2>
        <p>You never write the row. The compiler infers it from the body and
        checks it against what you declared. Touch the network, and the
        function stops compiling — along with every caller that was not given
        the same permission.</p>
        <div class="saycards">
          <div class="saycard"><code class="warn">! MathError</code>
            <span>A failure the caller must handle.</span></div>
          <div class="saycard"><code>/ {io}</code>
            <span>A permission the caller must have.</span></div>
        </div>
      </div>
      <div class="slab">
        <div class="term">
          <div class="chrome"><span class="dot"></span><span class="dot"></span><span class="dot"></span>
            <span>effects.gr</span></div>
          <div class="body"><span class="kw">fn</span> <span class="fn">safe_div</span>(a: <span class="ty">i64</span>, b: <span class="ty">i64</span>) -&gt; <span class="ty">i64</span> <span class="st">! MathError</span> {
    <span class="kw">if</span> b == <span class="nu">0</span> {
        <span class="fn">fail</span>(<span class="ty">DivByZero</span>)
    }
    a / b
}

<span class="kw">fn</span> <span class="fn">load</span>(path: <span class="ty">str</span>) -&gt; <span class="ty">str</span> <span class="st">! IoError</span> <span class="kw">/ {io}</span> {
    <span class="kw">try</span> <span class="fn">read_file</span>(path)
}</div>
        </div>
      </div>
    </div>
  </div>
</section>

<section class="lp-sec">
  <div class="lp-wrap">
    <h2>Honest numbers.</h2>
    <p class="sub">«goals_distinct» measurable goals, «goals_total» rows once
    «goals_split» of them split in half. <strong>«goals_met» are met</strong>,
    «goals_over» are over by 4% and 2%, and «goals_blocked» cannot be read at
    all without users. <a href="achieved.html">The scorecard</a> puts every
    qualification beside its number rather than underneath it.</p>
    <div class="figures reveal">
      <div class="fig"><b>«hello_kb» KB</b><span>hello-world, static, down from «hello_was» KB</span></div>
      <div class="fig"><b>«tasks»</b><span>tasks in «tasks_s» s, natively</span></div>
      <div class="fig"><b>«geomean»×</b><span>of Rust, geomean — not ahead of it</span></div>
      <div class="fig"><b>«locs_low»k</b><span>lines a second, front end</span></div>
    </div>
    <div class="actions">
      <a class="btn ghost" href="achieved.html">The scorecard, all «goals_total» rows</a>
      <a class="btn ghost" href="different.html">What makes it different</a>
      <a class="btn ghost" href="performance.html">Every benchmark</a>
    </div>
  </div>
</section>

<section class="lp-sec tight">
  <div class="lp-wrap">
    <div class="lp-cta">
      <div>
        <h2>Start building.</h2>
        <p>Install, first program, first package. Ten minutes.</p>
        <div class="actions">
          <a class="btn" href="start.html">Getting started</a>
          <a class="btn ghost" href="different.html">Why Grasm</a>
        </div>
      </div>
      <div class="term">
        <div class="chrome"><span class="dot"></span><span class="dot"></span><span class="dot"></span>
          <span>Terminal</span></div>
        <div class="body">$ cargo build --release --workspace
$ ./target/release/grasm run examples/hello.gr
<span class="ok">hello from grasm</span></div>
      </div>
    </div>
  </div>
</section>
"""
)

PAGES["start.html"] = (
    "Write, run and compile your first Grasm program.",
    """
<p class="eyebrow">Start</p>
<h1>Getting started</h1>
<p class="lede">A first program, run three ways, in about two minutes.</p>

<h2>1. Write it</h2>
<p>Put this in <code>hello.gr</code>.</p>"""
    + code(
        """
fn main() {
    print("hello from grasm")
}
"""
    )
    + """
<p><code>main</code> needs no effect row: it is the entry point, and the
capability to print is granted there. Every other function that prints must say
so.</p>

<h2>2. Run it</h2>"""
    + code(
        """
grasm run hello.gr
"""
    )
    + """
<p>That is the interpreter, and it is normative: where the engines could ever
disagree, it is the one that is right by definition.</p>

<h2>3. Compile it</h2>"""
    + code(
        """
grasm build hello.gr --native -o hello
./hello
"""
    )
    + """
<p>Ahead-of-time through Cranelift. Byte-for-byte the same stdout, the same exit
code. Drop <code>--native</code> and you get a bundle instead — the interpreter
with your program attached, one file, no toolchain needed to run it.</p>

<h2>4. Something that can fail</h2>
<p>Failure is a value, not an exception. A function that can fail says so in its
type, and a caller that ignores it does not compile.</p>"""
    + code(
        """
type MathError = | DivByZero

fn safe_div(a: i64, b: i64) -> i64 ! MathError {
    if b == 0 {
        fail(DivByZero)
    }
    a / b
}

fn main() {
    match safe_div(10, 0) {
        Ok(v) -> print("{v}")
        Err(e) -> print("caught: {e}")
    }

    // or take a default and move on
    print("{safe_div(10, 0) ?? 0 - 1}")
}

test "division works" {
    let v = try safe_div(10, 2)
    assert_eq(v, 5)
}
"""
    )
    + """
<p>Tests live beside the code and run with <code>grasm test</code>.</p>

<h2>Next</h2>
<div class="grid two">
  <div class="cell"><h4><a href="tour.html">A tour of the language</a></h4>
  <p>Types, pattern matching, closures, generics — the whole surface in one
  read.</p></div>
  <div class="cell"><h4><a href="effects.html">Effects and capabilities</a></h4>
  <p>The part that is unlike other languages, and the reason to use this
  one.</p></div>
</div>
""",
)

# ---------------------------------------------------------------- install

PAGES["install.html"] = (
    "One command builds the whole Grasm toolchain.",
    """
<p class="eyebrow">Start</p>
<h1>Install</h1>
<p class="lede">Download one archive. Every subcommand is in the one binary,
and the runtime library a native build links sits beside it.</p>

<h2>Download</h2>"""
    + code(
        """curl -fLO https://github.com/grasm-lang/grasm/releases/download/v1.1.0/grasm-macos-arm64.tar.gz
tar -xzf grasm-macos-arm64.tar.gz
cd grasm-macos-arm64

./grasm run hello.gr""",
        "v1.1.0: grasm, libgrasm_rt_abi.a beside it, and BUILD-INFO naming the commit.",
    )
    + """
<p>Apple silicon. On an Intel Mac take <code>grasm-macos-x86_64.tar.gz</code>
instead; the checksums are in <code>SHA256SUMS</code> beside them.
<a href="https://github.com/grasm-lang/grasm/releases">Every
download and its checksum →</a></p>
<p>On Linux, v1.1.1, for x86-64 and arm64 (<code>grasm-linux-arm64.tar.gz</code>):</p>"""
    + code(
        """curl -fLO https://github.com/grasm-lang/grasm/releases/download/v1.1.1/grasm-linux-x86_64.tar.gz
tar -xzf grasm-linux-x86_64.tar.gz
cd grasm-linux-x86_64

./grasm run hello.gr""",
        "v1.1.1: Linux only; a native build links with cc.",
    )
    + """
<p>v1.1.1 has no macOS archive: arm64 macOS 26.7 refuses to start a native
build that has no <code>LC_UUID</code>, and v1.1.0's native builds take it out
(<code>docs/known-issues.md</code>). Master fixes it, shown by CI's arm64
macOS job; macOS stays on v1.1.0 until the next macOS release.</p>
<p>v1.1.0 links a native build with a C toolchain's <code>cc</code>. Grasm's
own linker, <code>grasm-link</code>, exists: built from source, a native build
on arm64 macOS links with it and runs no C compiler or system linker — it reads
only the SDK's text stubs for libSystem — and the arm64 macOS archive carries
it from the next macOS release. Elsewhere it links with <code>cc</code>.</p>

<h2>Or build it</h2>
<p>A Rust toolchain builds the compiler you download, the way every language
starts, and will until the cutover: a second compiler, written in Grasm,
already builds itself, and is not yet what ships
(<a href="architecture.html">how it is built</a>). And
<strong>none of the Rust survives into what you ship</strong>.
All four crates a compiled Grasm program links are <code>no_std</code>: the
runtime reaches the operating system through <code>grasm_sys</code>, over raw
syscalls and libc, never over Rust's standard library. A hello-world is
«hello_kb» KB and <code>nm</code> finds nothing of Rust's in it.
<a href="architecture.html">How that was done →</a></p>

<h3>From source</h3>"""
    + code(
        """
git clone https://github.com/grasm-lang/grasm.git
cd grasm
cargo build --release --workspace

./target/release/grasm run examples/hello.gr

GRASM_LINKER=cc target/release/grasm build compiler/link/src/main.gr --native -o target/release/grasm-link
"""
    )
    + """
<p>The binary is <code>target/release/grasm</code>. Put it on your path, or call
it where it is. The last line builds <code>grasm-link</code>, the linker
<code>--native</code> uses on arm64 macOS, with the compiler, linked by
<code>cc</code> this once; the gates do it for you. A native build finds
<code>libgrasm_rt_abi.a</code> and, on arm64 macOS, <code>grasm-link</code> beside it; <code>GRASM_LINKER=cc</code>
links with <code>cc</code> instead.</p>

<h2>What you get</h2>
<div class="scroll"><table>
<tr><th>Command</th><th>Does</th></tr>
<tr><td><code>grasm run FILE</code></td><td>Runs it under the interpreter.</td></tr>
<tr><td><code>grasm build FILE -o OUT</code></td><td>Writes a bundle — one file, runs anywhere.</td></tr>
<tr><td><code>grasm build FILE --native -o OUT</code></td><td>Compiles ahead of time through Cranelift.</td></tr>
<tr><td><code>grasm build FILE --native --target TRIPLE</code></td><td>Cross-compiles; link against the runtime for that target.</td></tr>
<tr><td><code>grasm test [DIR]</code></td><td>Runs <code>test</code> blocks.</td></tr>
<tr><td><code>grasm bench [DIR]</code></td><td>Runs <code>bench</code> blocks.</td></tr>
<tr><td><code>grasm check FILE</code></td><td>Types and effects only, no output.</td></tr>
<tr><td><code>grasm fmt [DIR]</code></td><td>Formats.</td></tr>
<tr><td><code>grasm deps [DIR]</code></td><td>Resolves dependencies, checks capability ceilings, writes <code>grasm.lock</code>.</td></tr>
<tr><td><code>grasm journal FILE</code></td><td>Reads a recording of a program's effects.</td></tr>
</table></div>

<h2>Editor support</h2>
<p>A language server is in <code>crates/grasm_lsp</code> and a VS Code extension
in <code>editors/vscode</code>. A debug adapter is in
<code>crates/grasm_dap</code>.</p>

<div class="note"><b>Release binaries.</b> v1.1.0 is published for macOS on
arm64 and x86_64 with SHA-256 sums and no Apple Developer signature, so
Gatekeeper asks before the first run. v1.1.1 is published for Linux on x86-64
and arm64 only; <a href="status.html">the status page</a> says why there is no
macOS v1.1.1.</div>
""",
)

# ---------------------------------------------------------------- playground

PAGES["playground.html"] = (
    "Run Grasm in your browser.",
    """
<p class="eyebrow">Start</p>
<h1>Playground</h1>
<p class="lede">Grasm compiles to <code>wasm32</code>, so the language runs in a
browser with no server behind it.</p>

<p>The engine below is the reference interpreter — the same one
<code>grasm run</code> uses — built for <code>wasm32</code> and held to the other
engines by <code>scripts/wasmtest.sh</code>. Your program never leaves this tab.
The examples are the files in <code>examples/</code>, read when this page was
generated.</p>

<section class="pg" id="playground" aria-label="Playground">
  <div class="pg-bar">
    <label class="pg-pick">Example
      <select id="pg-example" disabled></select>
    </label>
    <span class="pg-engine" id="pg-engine">loading the engine…</span>
    <button class="btn" id="pg-run" type="button" disabled>Run</button>
  </div>
  <textarea id="pg-src" class="pg-src" spellcheck="false" autocapitalize="off"
    autocomplete="off" aria-label="Program source"></textarea>
  <div class="pg-out-head">
    <span>Output</span>
    <span class="pg-status" id="pg-status" role="status"></span>
  </div>
  <pre class="pg-out" id="pg-out" aria-live="polite">Loading…</pre>
</section>
<noscript><div class="note">The playground needs JavaScript and WebAssembly.
The instructions below run the same engine locally.</div></noscript>
<script type="module" src="playground.js"></script>

<h2>Running it locally</h2>
<p>The wasm build and a host page live in the repository. Serve the directory
and open it:</p>"""
    + code(
        """
cargo build --release --target wasm32-unknown-unknown -p grasm_wasm
cp target/wasm32-unknown-unknown/release/grasm_wasm.wasm ProjectGold/web/grasm.wasm

python3 -m http.server -d ProjectGold/web
"""
    )
    + """
<p>That page runs the corpus: pick a program, and it executes in the tab.</p>
"""
    + "<p>%d of the programs under <code>ProjectGold/</code> are browser"
      " applications built this way, and they are the ones with a page beside"
      " them: %s.</p>\n" % browser_apps()
    + """

<h2>What the browser build can and cannot do</h2>
<p>«wasm_ok» programs produce identical output in wasm, «wasm_of», and both
figures below come from a run on «when_wasm_ok». The other
«wasm_skip» are skipped for a reason the host cannot supply, and each names
it: a filesystem, a socket, a process, threads, or a stack deep enough for the
recursion limit the specification promises.</p>

<p>In this page the missing facilities refuse the same way: a program that
opens a file or a socket gets the ordinary error back, and <code>par_map</code>
runs on one core with the same answer.</p>

<h2>A second module, built by Grasm</h2>
<p>The module this page serves is the Rust one. A second playground module
exists, <code>tools/playground</code> — the Grasm frontend and TIR interpreter
compiled by the compiler written in Grasm, through its own wasm32 backend —
and <code>playtest</code> holds it to the Rust module and to
<code>grasm run</code>. Its run of 25 and 26 November 2026: 508 corpus
programs compared, all 508 the same as <code>grasm run</code> and as the Rust
module, 114 set aside; 3,496,479 bytes against the committed Rust module's
1,939,255; 1.464 times the Rust module's time, as a geometric mean over three interleaved
rounds. Where the engine has JS promise integration it switches stacks and a
recursion runs to 99,999 calls, as under <code>grasm run</code>; on an engine
without it, it panics at 334 to 1,774 calls by shape, below the 10,000 the
specification promises. The Rust-built module traps at 174 calls and loses
the text of an <code>eprint</code>. The shallow recursion, the trap and the
lost text are open defects in <code>docs/known-issues.md</code>. This page
does not serve the Grasm-built module: switching is the owner's decision, not
yet taken.</p>
""",
)

# ---------------------------------------------------------------- tour

PAGES["tour.html"] = (
    "The whole language surface in one read.",
    """
<p class="eyebrow">Learn</p>
<h1>A tour of the language</h1>
<p class="lede">Everything you need to read Grasm, in order.</p>

<h2>Bindings</h2>
<p><code>let</code> binds; <code>var</code> binds something you may reassign.
Types are inferred and may be written.</p>"""
    + code(
        """
let n = 1 + 2
let x: f64 = 2          // an integer literal becomes a float where one is wanted
var total = 0
total = total + n
"""
    )
    + """

<h2>Types</h2>
<div class="scroll"><table>
<tr><th>Kind</th><th>Written</th><th>Example</th></tr>
<tr><td>Primitives</td><td><code>i64 f64 bool str bytes ()</code></td><td><code>let ok: bool = true</code></td></tr>
<tr><td>List</td><td><code>[T]</code></td><td><code>[1, 2, 3]</code></td></tr>
<tr><td>Map</td><td><code>Map[K, V]</code></td><td><code>{ "a": 1 }</code></td></tr>
<tr><td>Tuple</td><td><code>(A, B)</code></td><td><code>(1, "a")</code></td></tr>
<tr><td>Range</td><td><code>range</code></td><td><code>0..10</code>, <code>0..=10</code></td></tr>
<tr><td>Struct</td><td><code>type P = { x: i64 }</code></td><td><code>P{ x: 1 }</code></td></tr>
<tr><td>Sum</td><td><code>type C = | Red | Green</code></td><td><code>Red</code></td></tr>
<tr><td>Option</td><td><code>Option[T]</code></td><td><code>Some(1)</code>, <code>None</code></td></tr>
<tr><td>Fallible</td><td><code>T ! E</code></td><td><code>i64 ! MathError</code></td></tr>
<tr><td>Function</td><td><code>fn(A) -&gt; B</code></td><td><code>|n| n + 1</code></td></tr>
<tr><td>Reference</td><td><code>ref T</code></td><td><code>ref(0)</code></td></tr>
</table></div>
<p>There is no null. Something that may be absent is an <code>Option</code>, and
the compiler makes you open it.</p>

<h2>Control</h2>"""
    + code(
        """
let label = if n > 0 { "positive" } else { "not" }

match value {
    Some(v) -> print("{v}")
    None    -> print("nothing")
}

for i in 0..3 { }
for v in [1, 2, 3] { }
while more { }
"""
    )
    + """
<p><code>if</code> and <code>match</code> are expressions. A <code>match</code>
must cover its subject, and the compiler says which case is missing.</p>

<h2>Functions and closures</h2>"""
    + code(
        """
fn twice(n: i64) -> i64 {
    n * 2
}

let f = |n| n + 1                 // a closure captures by value, at creation
let g: fn(i64) -> i64 = twice     // a function is a value

[1, 2, 3].map(twice)
3 |> twice                        // the same call, written the other way
"""
    )
    + """

<h2>Generics</h2>"""
    + code(
        """
type Stack[T] = { items: [T] }

fn same[T](v: T) -> T {
    v
}
"""
    )
    + """
<p>Generics are monomorphised: one compiled copy per member of the family. The
one thing this cannot do is polymorphic recursion, and it is refused by name
rather than miscompiled.</p>

<h2>Parameters</h2>
<div class="scroll"><table>
<tr><th>Mode</th><th>Means</th></tr>
<tr><td><code>fn f(x: T)</code></td><td>A borrow. The caller keeps it.</td></tr>
<tr><td><code>fn f(own x: T)</code></td><td>Ownership moves in. Scalars copy, so the caller keeps those.</td></tr>
<tr><td><code>fn f(inout x: T)</code></td><td>An exclusive mutable borrow; writes land in the caller's value.</td></tr>
</table></div>

<h2>Next</h2>
<div class="grid two">
  <div class="cell"><h4><a href="effects.html">Effects and capabilities</a></h4><p>What a function may do, and how a package is held to it.</p></div>
  <div class="cell"><h4><a href="tiers.html">Ownership tiers</a></h4><p>Four ways to own a value, chosen per value.</p></div>
</div>
""",
)

# ---------------------------------------------------------------- effects

PAGES["effects.html"] = (
    "Effects are inferred, written in the type, and enforced across package boundaries.",
    """
<p class="eyebrow">Learn</p>
<h1>Effects and capabilities</h1>
<p class="lede">The row after a function's return type says what it is allowed
to do. It is inferred from the body, so it cannot lie, and it survives across a
package boundary — which is what makes a dependency's reach something you can
check rather than something you have to trust.</p>

<h2>The row</h2>"""
    + code(
        """
fn pure_sum(xs: [i64]) -> i64 {              // no row: it does nothing but compute
    xs.sum()
}

fn report(xs: [i64]) / {io} {                // it prints, so it says io
    print("{xs.sum()}")
}

fn fetch(url: str) -> str ! IoError / {net} {   // fails, and reaches the network
    tcp_get(url)
}
"""
    )
    + """
<p>You do not have to write the row — it is inferred. Writing it is a claim the
compiler checks: declare <code>/ {}</code> on something that prints and the
program does not build.</p>

<h2>Why inference matters</h2>
<p>A hand-written effect annotation is a comment that happens to be checked at
one point. An inferred one is a fact about the body. When somebody adds a
<code>print</code> three calls down, the row widens on its own and every caller
that promised not to print stops compiling — including callers in other
packages.</p>

<h2>Your own effects</h2>
<p>An effect is a set of operations. A handler supplies them for a block, and
the operation resolves where it is <em>performed</em>, not where it is
written — so a function five calls deep uses whichever handler is installed.</p>"""
    + code(
        """
effect Cfg {
    fn value() -> i64
}

fn deep() -> i64 / {Cfg} {
    Cfg.value()
}

fn main() {
    with Cfg handled_by CfgHandler{ value: || 42 } {
        print("{deep()}")             // 42
    }
}
"""
    )
    + """
<p>A handler is a value. It can be bound, passed to a function, stored in a
list — the function installing it need never have seen the literal. That is how
a test substitutes a clock, a random source, or a network for the real one
without the code under test knowing.</p>

<h2>Capability ceilings</h2>
<p>A package declares, in its manifest, the effects it may perform:</p>"""
    + code(
        """
[package]
name = "ecommerce_cart"
version = "1.0.0"
entry = "main.gr"
capabilities = ["io", "net"]
"""
    )
    + """
<p>Because effects are inferred from source, a dependency that quietly starts
touching the filesystem exceeds its declared ceiling and <strong>fails to build
in every consumer</strong>. Not a runtime surprise. Not something a reviewer has
to notice in a diff. A compile error, at the boundary, before the code runs.</p>

<p>This is the reason Grasm has a package system rather than a directory of
files.</p>
""",
)

# ---------------------------------------------------------------- tiers

PAGES["tiers.html"] = (
    "Four ways to own a value, chosen per value.",
    """
<p class="eyebrow">Learn</p>
<h1>Ownership tiers</h1>
<p class="lede">Most languages pick one memory model for everything. Grasm gives
four and lets the value decide, so the common case stays simple and the hard
case stays possible.</p>

<div class="scroll"><table>
<tr><th>Tier</th><th>What it is</th><th>Costs</th></tr>
<tr><td><b>0</b> — borrow</td><td>The default. A parameter borrows; the caller keeps the value.</td><td>Nothing.</td></tr>
<tr><td><b>1</b> — <code>region</code></td><td>A scope nothing allocated inside may outlive.</td><td>Nothing at the boundary; the guarantee is checked.</td></tr>
<tr><td><b>2</b> — <code>ref T</code></td><td>A generational reference into a shared heap. Copies freely, stores in a struct, forms cycles.</td><td>One allocation; a generation check on use.</td></tr>
<tr><td><b>3</b> — <code>unsafe</code></td><td>The explicit escape, and an effect in the row.</td><td>You are on your own, and the type says so.</td></tr>
</table></div>

<h2>Tier 2 in practice</h2>"""
    + code(
        """
let counter = ref(0)
counter.value += 1

let same = counter          // a reference is a word: it copies
same.value += 1
print("{counter.value}")    // 2 — both name one slot

release(counter)            // the slot goes back
print("{alive(counter)}")   // false, through every copy of it
"""
    )
    + """
<p>Reclamation is manual. A slot returns to the pool when it is released and not
before — which is the point of the tier: the lifetime is the program's to state.
Releasing twice is not an error, so cleanup order is not something every caller
has to track.</p>

<h2>Tier 1 in practice</h2>"""
    + code(
        """
let n = region {
    let scratch = build_a_big_thing()
    scratch.len()               // a scalar may leave; an allocation may not
}
"""
    )
    + """
<p>Three rules give the guarantee: a region may not write to a binding declared
outside it, may not <code>return</code> through its brace, and yields a scalar
or nothing. The rule is enforced today; the bulk deallocation it exists to make
sound is not yet implemented, and the specification says so rather than
implying otherwise.</p>
""",
)

# ---------------------------------------------------------------- errors

PAGES["errors.html"] = (
    "Failure is a value. There is no exception mechanism and no null.",
    """
<p class="eyebrow">Learn</p>
<h1>Errors</h1>
<p class="lede">A function that can fail says so in its type. Ignoring that is a
compile error, not a runtime one.</p>

<h2>Fallible types</h2>"""
    + code(
        """
type MathError = | DivByZero

fn safe_div(a: i64, b: i64) -> i64 ! MathError {
    if b == 0 {
        fail(DivByZero)
    }
    a / b
}
"""
    )
    + """
<p><code>i64 ! MathError</code> is an <code>i64</code> or a
<code>MathError</code>. Three ways to open it:</p>"""
    + code(
        """
match safe_div(10, 0) {                 // handle both halves
    Ok(v) -> print("{v}")
    Err(e) -> print("caught: {e}")
}

let v = safe_div(10, 2) ?? 0 - 1        // take a default; the right side is lazy

fn caller() -> i64 ! MathError {
    let v = try safe_div(10, 2)         // propagate, and say so in the type
    v * 2
}
"""
    )
    + """
<p>What you cannot do is nothing. <code>let _ = risky()</code> is refused too —
a binding being unnamed says nothing about whether its failure was considered.</p>

<h2>Panics</h2>
<p>A panic is for a bug, not for a condition: an index out of range, a division
by zero, an <code>expect</code> on <code>None</code>. It prints a message and
exits 101 in every engine. Whether a stack trace follows depends on how the
program was run, and the specification says which engines print one.</p>

<h2>No null</h2>
<p>Something that may be absent is an <code>Option[T]</code>, and the compiler
makes you open it before you can use what is inside.</p>"""
    + code(
        """
let found: Option[i64] = m.get("k")
print("{found ?? 0}")
"""
    ),
)

# ---------------------------------------------------------------- concurrency

PAGES["concurrency.html"] = (
    "Deterministic tasks, channels, actors, and the half of the goal that is still open.",
    """
<p class="eyebrow">Learn</p>
<h1>Concurrency</h1>
<p class="lede">Two shapes, and they answer different questions.
<code>parallel</code> runs a fixed set of jobs and joins; <code>concurrent</code>
runs tasks that talk over channels, and «tasks» of them run in
«tasks_s» s on a compiled build. Both are deterministic: the same program
prints the same bytes on every run and on every engine, which is the property
the whole gate suite is built on.</p>

<h2>parallel and spawn</h2>"""
    + code(
        """
fn main() / {io, async} {
    var log = ""
    parallel {
        spawn { log += "a" }
        spawn { log += "b" }
    }
    print(log)          // "ab", every time, on every engine
}
"""
    )
    + """
<p>The block records which <code>spawn</code> sites fired, in order, and the
bodies run afterwards — which is what makes the order deterministic and the
scope joined. A <code>spawn</code> body <em>sees</em> the enclosing scope rather
than capturing it, which is the opposite of how a closure behaves and is
documented as such.</p>
<p>A compiled build uses several cores here only where that cannot be observed
(<code>[E-NOT-PARALLEL]</code>): every task has to be <code>v = e</code> with
<code>e</code> pure, each <code>v</code> its own and read by no other task. Four
<code>fib(36)</code> tasks run on four workers; anything that could tell the
difference runs in order instead. The language does not have a rule saying
&ldquo;this is parallel&rdquo; — it has a rule saying parallelism may never
change an answer.</p>

<h2>concurrent, go and channels</h2>"""
    + code(
        """
fn main() / {io, async} {
    let ch = chan_new(0)            // unbuffered: a send waits for a receive
    concurrent {
        go {
            for i in 0..1000 {
                chan_send(ch, i)
            }
            chan_close(ch)
        }
        go {
            var total = 0
            while true {
                match chan_recv(ch) {
                    Some(v) -> total += v
                    None -> break   // drained, and closed
                }
            }
            print("{total}")
        }
    }
}
"""
    )
    + """
<p>A task sees its surroundings by value, as a closure does, and may not write a
binding outside it or reach a <code>ref</code> from outside: <strong>tasks share
nothing mutable</strong>. <code>chan_select(chs)</code> gives the index of the
first channel a receive would not wait on, and waits until there is one.</p>

<h3>Why the ordering is fixed, and what it cost to make it cheap</h3>
<p>A task runs alone until it ends or a channel operation has to wait; then the
next <em>runnable</em> task takes over. A send wakes the task that has waited
longest for room, a receive wakes the one that has waited longest for a value,
and closing wakes everything waiting on that channel
(<code>[E-SCHEDULE]</code>). That is a total order, so the output is the same on
every run.</p>
<p>It was also quadratic until recently: the scheduler resumed every live task
every round, so «tasks_was» tasks took «tasks_was_s» s. A wait
queue per channel <em>and per side</em> — so a send wakes a receiver rather
than another sender — made a round cost what is runnable rather than what is
alive, and «tasks» tasks now run in «tasks_s» s.
<a href="achieved.html">The measurement, and the fix that looked obvious and was
worth nothing →</a></p>
<p>The interpreter stops near «interp_tasks» tasks and is allowed to: an
interpreter frame costs about 10 KB where a compiled one costs 30 bytes, and
<code>[E-RECURSION-DEPTH]</code> guarantees 10,000 nested calls to every frame
it reserves.</p>

<h2>Actors: shared state without a lock</h2>"""
    + code(
        """
actor Counter(start: i64) {
    var n: i64 = start
    fn bump(inout self) { self.n += 1 }
    fn read(inout self) -> i64 { self.n }
}
"""
    )
    + """
<p>An actor is the one thing tasks may share. Every copy of the handle reaches
the same state, which only its methods reach. A method may not perform
<code>async</code>, so it runs to its end before another task runs —
<strong>exclusive without a lock</strong>, by the effect row rather than by a
mutex somebody has to remember to take.</p>

<h2>Many conversations on one thread</h2>
<p><code>net_wait(handles, ms)</code> returns the handles that can be read
without waiting, which is what lets one thread hold many connections. Every
other network call blocks, and a task does not carry <code>net</code>, so
without it a server serves one client at a time.</p>

<h2>Data-parallel methods</h2>"""
    + code(
        """
let doubled = xs.par_map(|v| v * 2)
let evens   = xs.par_filter(|v| v % 2 == 0)
"""
    )
    + """
<p>Both keep input order, and both require the closure to be pure — which the
effect system can <em>prove</em> rather than assume. A closure that prints will
not typecheck here. Order-preserving means a <code>par_map</code> is
interchangeable with a <code>map</code> in every observable way, including on
one core, so the number of cores is never part of an answer. Measured at 3.68×
on eight cores over boxed strings.</p>

<h2>Testing a schedule other than the one you got</h2>
<p>A deterministic scheduler means the order you see is the order you always
see, which is a problem of its own: a race that another order would expose
never runs. <code>grasm test --schedules N</code> reruns a test under
<em>N</em> other orders, each named by a seed that
<code>--schedule-seed</code> replays, so a failure found that way is a failure
you can get back.</p>

<div class="note"><b>What is missing, and it is half of a north-star goal.</b>
A task <strong>refuses every effect</strong>: it cannot read a file, open a
socket or print. «tasks» tasks run, which is the count G6 asks for, and
<em>uncolored</em> is the word in the goal that is not met — concurrency that
cannot do I/O is not the thing the goal is about. There is also no async/await
and no timer library. <a href="achieved.html">Where that sits on the
scorecard →</a></div>
""",
)

# ---------------------------------------------------------------- language

PAGES["language.html"] = (
    "Syntax and type-system reference.",
    """
<p class="eyebrow">Reference</p>
<h1>Language reference</h1>
<p class="lede">The normative text is <code>spec/</code>. This is the working
summary.</p>

<h2>Declarations</h2>
<div class="scroll"><table>
<tr><th>Form</th><th>Means</th></tr>
<tr><td><code>fn name(args) -&gt; T ! E / {row}</code></td><td>A function. Return, failure and effects are all part of the type.</td></tr>
<tr><td><code>type N = { f: T }</code></td><td>A struct.</td></tr>
<tr><td><code>type N = | A | B(v: T)</code></td><td>A sum, with or without payloads.</td></tr>
<tr><td><code>type N[T] = …</code></td><td>A generic type: a family, one member per use.</td></tr>
<tr><td><code>type N = T</code></td><td>An alias.</td></tr>
<tr><td><code>effect N { fn op() -&gt; T }</code></td><td>An effect and its operations.</td></tr>
<tr><td><code>import path</code></td><td>Brings a module in.</td></tr>
<tr><td><code>pub</code></td><td>Exports a declaration from its module.</td></tr>
<tr><td><code>extern fn c_name(...)</code></td><td>A C function. Calling it performs <code>unsafe</code>.</td></tr>
<tr><td><code>test "name" { }</code></td><td>A test, beside the code.</td></tr>
<tr><td><code>bench "name" { }</code></td><td>A benchmark.</td></tr>
</table></div>

<h2>Operators</h2>
<div class="scroll"><table>
<tr><th>Operator</th><th>On</th></tr>
<tr><td><code>+ - * / %</code></td><td><code>i64</code> and <code>f64</code>. <code>+</code> also concatenates a <code>str</code> or a list.</td></tr>
<tr><td><code>^</code></td><td>Exponentiation — not bitwise xor. A negative integer exponent panics; write it in floats.</td></tr>
<tr><td><code>== !=</code></td><td>Any two values of one type, structurally.</td></tr>
<tr><td><code>&lt; &lt;= &gt; &gt;=</code></td><td><code>i64</code>, <code>f64</code>, <code>str</code>, and tuples whose every component is ordered.</td></tr>
<tr><td><code>and or not</code></td><td>Booleans. <code>and</code> and <code>or</code> short-circuit.</td></tr>
<tr><td><code>??</code></td><td>Opens an <code>Option</code> or a fallible with a default. The right side is lazy.</td></tr>
<tr><td><code>|&gt;</code></td><td>Pipes a value into a call.</td></tr>
<tr><td><code>..</code> <code>..=</code></td><td>A range, exclusive or inclusive.</td></tr>
</table></div>

<h2>Strings</h2>
<p>Interpolation is <code>"{expr}"</code>, and the expression inside needs no
escaping for its own quotes. <code>len()</code> counts characters;
<code>byte_len()</code> counts bytes.</p>

<h2>Where the truth is</h2>
<p>«clauses» numbered clauses across <code>spec/</code>, each with a conformance
program that runs in the test suite. <a href="spec.html">More on the
specification.</a></p>
""",
)

# ---------------------------------------------------------------- library

PAGES["library.html"] = (
    "The standard library, rendered from spec/library.md.",
    """
<p class="eyebrow">Reference</p>
<h1>Library reference</h1>
<p class="lede">The standard library, clause by clause. This page is
<code>spec/library.md</code>, rendered when the site was written — not a summary
of it.</p>
"""
    + markdown_file("spec/library.md"),
)

PAGES["tutorial.html"] = (
    "Grasm in an hour: the guided tutorial, rendered from docs/tutorial.md.",
    """
<p class="eyebrow">Learn</p>
<h1>Grasm in an hour</h1>
<p class="lede">The whole language in one sitting. This page is
<code>docs/tutorial.md</code>, rendered when the site was written.</p>
"""
    + markdown_file("docs/tutorial.md"),
)

# ---------------------------------------------------------------- packages

PAGES["packages.html"] = (
    "Manifests, lockfiles, and the capability ceiling.",
    """
<p class="eyebrow">Reference</p>
<h1>Packages</h1>
<p class="lede">A manifest, a resolver, a lockfile — and a ceiling on what a
dependency may do, checked at compile time in every consumer.</p>

<h2>A manifest</h2>"""
    + code(
        """
[package]
name = "ecommerce_cart"
version = "1.0.0"
entry = "main.gr"
capabilities = ["io", "net"]

[dependencies.json]
path = "../../packages/json"
version = "^1.0.0"
"""
    )
    + """

<h2>The ceiling</h2>
<p><code>capabilities</code> is the set of effects this package may perform.
Effects are inferred from source, so the claim is checked rather than trusted. A
dependency that starts reading files without declaring <code>io</code> fails to
build — and it fails in <em>your</em> build, not silently in theirs.</p>
<p>This is the part of the package system worth having. Version resolution is
plumbing every language has; a supply chain where a dependency's reach is a
compile-time fact is not.</p>

<h2>Commands</h2>"""
    + code(
        """
grasm deps            # resolve, check ceilings, write grasm.lock
grasm deps --locked   # fail rather than update the lockfile
"""
    )
    + """

<h2>What ships today</h2>
<p>«packages» libraries, all written inside this repository because there
is no registry to get one from. The table below is a sample of them — the
ones where the capability column says something worth reading.</p>
<div class="scroll"><table>
<tr><th>Package</th><th>Capabilities</th><th>What it is</th></tr>
<tr><td><code>http</code></td><td><i>none</i></td><td>Requests, responses, routing with <code>:param</code> and <code>*</code> segments, percent decoding, HTML escaping.</td></tr>
<tr><td><code>http_server</code></td><td><code>io</code>, <code>net</code></td><td>The accept loop, and many conversations on one thread. Depends on <code>http</code>.</td></tr>
<tr><td><code>http_client</code></td><td><code>net</code></td><td>Dials, sends what <code>http</code> composed, reads until the declared frame arrives. Depends on <code>http</code>.</td></tr>
<tr><td><code>json</code></td><td><i>none</i></td><td>Parse, render, reach into a document, build one. Six programs in <code>ProjectGold/</code> depend on it.</td></tr>
<tr><td><code>bytes_codec</code></td><td><i>none</i></td><td>Hex, base64, url-safe, constant-time compare.</td></tr>
<tr><td><code>time</code></td><td><i>none</i></td><td>Civil calendar, ISO-8601, durations. The clock is a parameter.</td></tr>
<tr><td><code>random</code></td><td><i>none</i></td><td>Seeded generator, uniform without modulo bias, shuffle.</td></tr>
<tr><td><code>uuid</code></td><td><i>none</i></td><td>v4 and v7. The entropy is a parameter.</td></tr>
<tr><td><code>path</code></td><td><i>none</i></td><td>Join, normalise, split, containment. Touches no disk.</td></tr>
<tr><td><code>url</code></td><td><i>none</i></td><td>Parse, build, resolve, percent code, query strings.</td></tr>
<tr><td><code>log</code></td><td><code>io</code>, <code>Log</code></td><td>Logging as an <b>effect</b>: a library that logs declares <code>Log</code>, not <code>io</code>.</td></tr>
<tr><td><code>csv</code></td><td><i>none</i></td><td>Quoting, embedded newlines, headers, any separator.</td></tr>
<tr><td><code>cli</code></td><td><i>none</i></td><td>Flags, bundles, subcommands, <code>--</code>, a generated help page.</td></tr>
<tr><td><code>testing</code></td><td><i>none</i></td><td>Cases as values, table-driven suites, a golden diff that names the line and column.</td></tr>
<tr><td><code>toml</code></td><td><i>none</i></td><td>Tables, arrays, inline tables, reached by dotted path.</td></tr>
<tr><td><code>resilience</code></td><td><i>none</i></td><td>Backoff with full jitter, circuit breaker, token bucket, deadlines — the clock is a parameter.</td></tr>
<tr><td><code>cache</code></td><td><i>none</i></td><td><code>Cache[V]</code>, least-recently-used with an expiry.</td></tr>
<tr><td><code>crypto_hash</code></td><td><i>none</i></td><td>SHA-256, HMAC-SHA-256, PBKDF2, constant-time compare — every digest checked against FIPS 180-4, RFC 4231 and RFC 6070.</td></tr>
<tr><td><code>regex</code></td><td><i>none</i></td><td>A Thompson machine, so matching is linear in the input for every pattern — <code>(a+)+b</code> against thirty <code>a</code>s returns at once.</td></tr>
<tr><td><code>fs</code></td><td><code>io</code></td><td>Walk, glob, copy, temporary paths. The arithmetic half is <code>path</code>, which declares nothing.</td></tr>
<tr><td><code>jwt</code></td><td><i>none</i></td><td>HS256. The algorithm comes from the caller, never the token — so <code>alg: none</code> is refused because it disagrees, not by a special case.</td></tr>
<tr><td><code>cors</code></td><td><i>none</i></td><td>A request in, the headers a response needs out.</td></tr>
<tr><td><code>dotenv</code></td><td><code>io</code></td><td><code>.env</code> files. It answers a map and never touches the process environment.</td></tr>
<tr><td><code>sanitize</code></td><td><i>none</i></td><td>Escaping by <em>destination</em> — HTML text, an attribute, a script block, a URL, a shell argument, a header. There is no general <code>escape</code>, because there is no such thing.</td></tr>
<tr><td><code>metrics</code></td><td><code>Metric</code></td><td>Counters, gauges, histograms and the Prometheus text format — the registry is an effect, so a library that counts declares <code>Metric</code> and not <code>io</code>.</td></tr>
<tr><td><code>errors</code></td><td><i>none</i></td><td>A failure carrying its cause, its place and its fields. Grasm has no captured backtrace, so every link is one somebody wrote — which is the work, and is why nothing is lost.</td></tr>
<tr><td><code>trace</code></td><td><code>Trace</code></td><td>Spans and W3C <code>traceparent</code>, as an effect. An all-zero trace id is refused, since a receiver that accepts one joins every unrelated request into a single trace.</td></tr>
<tr><td><code>redis</code></td><td><code>net</code></td><td>RESP2 and RESP3 both — a client that reads only one refuses half the servers it meets. The encoder and decoder are pure, so the demo drives them with bytes and never opens a socket.</td></tr>
<tr><td><code>websocket</code></td><td><i>none</i></td><td>The upgrade handshake (checked against RFC 6455's own example) and the frame format. A frame's masking is checked in both directions, because a server that accepts an unmasked one sits behind a proxy that can be poisoned. <code>ws://</code> only — there is no TLS.</td></tr>
<tr><td><code>password</code></td><td><i>none</i></td><td>PBKDF2-HMAC-SHA256. The stored form carries its own algorithm and cost, so a file written today can be verified after both change.</td></tr>
<tr><td><code>protobuf</code></td><td><i>none</i></td><td>The wire format: varints, zigzag, packed and nested fields. A message without its schema still reads, which is what makes a proxy possible. <b>Not gRPC</b> — that needs HTTP/2 and TLS.</td></tr>
<tr><td><code>postgres</code></td><td><code>net</code></td><td>The v3 wire protocol and <b>SCRAM-SHA-256</b>, checked against RFC 7677's own vector. No TLS, so a trusted network or a local socket.</td></tr>
<tr><td><code>xml</code></td><td><i>none</i></td><td>Parse and render. <b>No DTD and no external entities, ever</b> — that is what XXE is, and a first release does not need it. Which is also why this can declare nothing and mean it.</td></tr>
<tr><td><code>oauth2</code></td><td><i>none</i></td><td>The authorisation-code flow with PKCE (checked against RFC 7636's vector) and client credentials. PKCE and <code>state</code> are not optional here.</td></tr>
</table></div>
<p><strong>«packages_pure» of the «packages» libraries declare
<em>nothing</em>.</strong> Only «packages_reaching» ask for any capability
at all. That is the pattern the whole design is for, and the number is counted
from the manifests rather than asserted: reach is
split from computation, so a program that joins paths, formats a date or
builds a URL acquires no capability by doing so — and where a library really
does need the world, it asks for it as an effect the consumer supplies, which
is what <code>log</code> demonstrates.</p>
<p>They are three packages because <code>http</code> <em>cannot</em> open a
socket, and that is checked rather than claimed: its manifest declares no
capability, effects are inferred from its source, and a version of it that
started dialling out would fail to build in every consumer. So a program can
parse and route HTTP while remaining provably unable to reach the network, and
a program that only builds requests never acquires the ability to send them. In
every other language, depending on the HTTP library means depending on
something that can.</p>

<h2>Where packages come from</h2>
<p>The registry is called <b>Blade</b>. It is not a separate program —
<code>grasm add</code> pulls from it, <code>grasm publish</code> pushes to it,
and <code>grasm deps</code> resolves against it, all from the one binary.</p>

<p>Two sources work today: a <code>path</code> dependency, and a local Blade
registry under <code>.grasm/registry</code> (or wherever <code>GRASM_REGISTRY</code>
points). Both resolve, lock and check ceilings.</p>

<div class="note"><b>There is no remote registry.</b> Nothing fetches, publishes
or verifies over a network yet, and there are no third-party packages to fetch.
Both are on the <a href="roadmap.html">roadmap</a>, and they are the largest
thing standing between this language and ordinary use.</div>
""",
)

# ---------------------------------------------------------------- spec

PAGES["spec.html"] = (
    "«clauses» numbered clauses, each with a conformance program.",
    """
<p class="eyebrow">Reference</p>
<h1>Specification</h1>
<p class="lede">The language is defined by numbered clauses, each with a program
that exercises it, and each filed at a stability level that says whether it may
change.</p>

<div class="figures">
  <div class="fig"><b>«clauses»</b><span>clauses</span></div>
  <div class="fig"><b>«spec_pages»</b><span>pages, against a «spec_cap»-page cap</span></div>
  <div class="fig"><b>«law_defs»</b><span>laws checked against arithmetic</span></div>
</div>

<h2>How a clause works</h2>
<p>A clause is a paragraph with a tag: <code>[T-REF-VALUE]</code>,
<code>[E-SPAWN-ORDER]</code>, <code>[L-LIB-BITS]</code>. Every one has a program
under <code>spec/conformance/</code> tagged with it, and the test suite fails if
a clause has no program, if a program has no clause, or if a clause is filed
under a stability heading that disagrees with its own level.</p>

<h2>Stability</h2>
<div class="scroll"><table>
<tr><th>Level</th><th>Means</th></tr>
<tr><td>Stable</td><td>It will not change under you.</td></tr>
<tr><td>Provisional</td><td>It works and it may still move.</td></tr>
<tr><td>Experimental</td><td>Expect it to change.</td></tr>
</table></div>

<h2>Three budgets the specification sets itself, and misses</h2>
<p>§19.2 of the specification states a budget for its own size and for the
size of the reference interpreter, and records what each one is today. None of
the three is met, and the site had never shown any of them — the page led
with <b>«spec_pages»</b> labelled <em>the cap</em>, when «spec_cap» is the
cap and «spec_pages» is «spec_over»% past it. This is the table as
<code>spec/core.md</code> records it:</p>
"""
    + doc_table("spec/core.md", "| Budget | §19.2 target | Today |")
    + """
<p>The specification's own note on them is the useful part: <em>the
specification's is the binding one — a new clause is paid for out of
prose.</em> A language that cannot be read is not specified by having been
written down, and «spec_constructs» core constructs against a budget of
«spec_constructs_cap» is the number that decides whether the next feature gets
one.</p>

<h2>Why there is also a law for most of them</h2>
<p>A conformance program records what a clause says the output is. Where the
clause and the implementation were written together — which, for a young
language, is most of them — both can be wrong together, and the program agrees
with them.</p>
<p>So the behavioural clauses in scope also have a <em>law</em>: one of
«law_defs» relations checked against
arithmetic, not against a recorded string. <code>rev</code> puts the last
element first. <code>a / b * b + a % b == a</code>. A released slot is dead
through every reference to it. A clause in scope with no law fails the gate by
name.</p>
<p class="note">How many laws there are is a count, taken from <code>scripts/fuzz_laws.py</code> as this page is written. Whether they <em>hold</em> needs a run, and the last recorded one checked <b>«laws»</b> of them with none broken, on «when_laws» — a green run of that gate checks every law it defines, so the gap between the two figures is laws added since. The page used to show only the run's figure, which is how it said 197 while the file defined 205.</p>

<h2>The page budget</h2>
<p>The specification is capped at seventy pages and the test suite enforces it.
When a clause was added recently and the file went one line over, the clause was
made shorter rather than the cap raised. A specification nobody finishes reading
is one nobody checks the implementation against.</p>
""",
)

# ---------------------------------------------------------------- examples

PAGES["examples.html"] = (
    "«gold» whole programs, each running identically on three engines.",
    """
<p class="eyebrow">More</p>
<h1>Examples</h1>
<p class="lede">Not snippets. «gold» whole programs, «gold_lines» lines, each one
checked on three engines for identical output, exit code and diagnostics.</p>

<h2>Systems</h2>
<div class="grid three">
  <div class="cell"><h4>HTTP server</h4><p>«lines_http» lines. Sockets, routing, request parsing.</p></div>
  <div class="cell"><h4>SQL engine</h4><p>«lines_sql» lines. Parser, planner, execution.</p></div>
  <div class="cell"><h4>Micro VM</h4><p>A bytecode machine.</p></div>
  <div class="cell"><h4>Garbage collector</h4><p>Written in a language with no garbage collector.</p></div>
  <div class="cell"><h4>DNS resolver</h4><p>Wire format, UDP.</p></div>
  <div class="cell"><h4>Turing machine</h4><p>Because the tests needed one.</p></div>
</div>

<h2>Tools and formats</h2>
<div class="grid three">
  <div class="cell"><h4>JSON parser</h4><p>«lines_json» lines, and a package.</p></div>
  <div class="cell"><h4>Markdown to HTML</h4><p>A package too.</p></div>
  <div class="cell"><h4>SHA-256</h4><p>Bit operations, byte handling.</p></div>
  <div class="cell"><h4>grep</h4><p>Files, patterns, streams.</p></div>
  <div class="cell"><h4>Self-hosting lexer</h4><p>Grasm, lexing Grasm.</p></div>
  <div class="cell"><h4>Expression REPL</h4><p>Parse, evaluate, loop.</p></div>
</div>

<h2>Concurrent</h2>
<div class="grid three">
  <div class="cell"><h4>Multithreaded scraper</h4><p>Parallel fetches, joined.</p></div>
  <div class="cell"><h4>Async chat</h4><p>Many connections, one process.</p></div>
  <div class="cell"><h4>Sorting benchmark</h4><p>Where the performance numbers come from.</p></div>
</div>

<h2>In a browser</h2>
"""
    + "<p>%d programs compiled to wasm and run in a tab with no server: %s."
      " Both the count and the list come from the tree — a program runs in"
      " a tab when there is a page beside it — because this sentence said"
      " <em>twelve</em> while naming three that have none.</p>" % browser_apps()
    + """

<p>All of them live under <code>ProjectGold/</code> in the repository, with the
expected output recorded beside each.</p>
""",
)

# ---------------------------------------------------------------- status

PAGES["status.html"] = (
    "What works, what does not, and what is not yet true.",
    """
<p class="eyebrow">More</p>
<h1>Status</h1>
<p class="lede">Every number here comes from the repository as the site is
written, or out of the document that recorded the measurement. Five figures
here used to be typed by hand instead. Four of them were wrong by the time
anybody looked — the worst by a factor of two — and the fifth, &ldquo;0 open
defects&rdquo;, was a claim no gate on this page makes.
<a href="achieved.html">The scorecard</a> has all «goals_distinct» goals and
where each one stands.</p>

<h2>What holds</h2>
<div class="figures">
  <div class="fig"><b>«difftest»</b><span>programs, engines identical</span></div>
  <div class="fig"><b>«wasm_ok»</b><span>identical in wasm</span></div>
  <div class="fig"><b>«cross»</b><span>cross-compiled, agreeing</span></div>
  <div class="fig"><b>«conformance»</b><span>conformance programs</span></div>
  <div class="fig"><b>«findings»</b><span>findings recorded</span></div>
  <div class="fig"><b>«generators»</b><span>fuzz generators</span></div>
</div>
<p>Interpreter, bundle and native builds agree byte for byte on stdout, exit
code and diagnostics. All «cross» are also compiled for x86_64 and run under
Rosetta, every one of them agreeing, on «when_cross». Every generated program
is checked for what it keeps as well as for what it prints.</p>
<h2>Which run wrote which figure</h2>
<p>The corpus is <b>«programs»</b> standalone programs, counted as this page is
written and by difftest's own filter — so a program added today is in that
number today. Everything below it needs a run, and these are not all from one
run. <code>site/facts.json</code> used to carry no date at all, which is how a
September figure sat on this page under a sentence claiming every number came
from the run that proved it; it carries one per figure now, and this is the
whole record:</p>
<div class="scroll"><table>
<tr><th>Gate</th><th>What it compared</th><th>Figure</th><th>Taken</th></tr>
«facts_rows»
</table></div>
<p class="note"><b>Every figure in this table was taken today</b>, which has
not been true before and is the only reason the paragraphs that used to sit
here are gone. <code>crosstest</code> had two records and neither was the
sentence anybody wants: a clean run over the corpus as it stood in September,
against an October one that attempted <b>«cross_total»</b> of the corpus on a
machine at load 38 rising to 134, which <code>docs/binary-size.md</code> asked
to have retaken on a quiet machine. It has been — at load 12.4, the whole
corpus, nothing declined, in twenty-four minutes. The October row stays in that
document as the record of what a machine under that load could measure at all,
which was always its point.</p>

<p class="note"><code>difftest</code> used to be the other one, and is not any
more: its row is a run of today over all <b>«difftest»</b> programs, which is
every program the corpus holds, and it agrees exactly with the count this page
takes from the tree. Three earlier attempts at it were stopped at a two-hour
limit, which read as the gate being too big for the window — and was not. The
run that finished took <b>nineteen minutes</b> on a machine at load 13. The
same work had not finished in two hours at load 100, so what those attempts
measured was the load, not the gate.</p>

<p class="note">The <code>depth</code> figure is a capacity, not a limit, and
it is only comparable with itself. A frame holds the locals of whatever
function is recursing, so the number moves with the <em>shape</em> of the
program measuring it: the gate's own function reaches «depth_cap», where the
one in <code>ProjectGold/08-fibonacci</code> reached about 42,000 on the same
build. That is why the gate pins one shape and asks not to have it tidied.
What the specification promises is <b>10,000</b>, and what the gate fails on is
the margin falling under twice that — the smallest margin in which a frame
doubling is caught here rather than by the guarantee breaking. It is in the
table because the margin moved once already with nothing noticing: see
<code>F99</code>.</p>

<h2>What does not work</h2>
<div class="scroll"><table>
<tr><th>Limit</th><th>Detail</th></tr>
<tr><td>«packages» libraries, all first-party</td><td>See <a href="packages.html">Packages</a>; the plan for the rest is in <code>docs/packages-plan.md</code>. Anything else you need, you write, or bind to C with <code>extern fn</code>.</td></tr>
<tr><td>Blade is local only</td><td>A <code>path</code> dependency and a local Blade registry both work. Nothing fetches from or publishes to a remote one yet.</td></tr>
<tr><td>Downloads are not code-signed</td><td>macOS binaries for both architectures (v1.1.0) are published on the <a href="https://github.com/grasm-lang/grasm/releases/tag/v1.1.0">releases page</a> with SHA-256 sums, but they carry no Apple Developer signature, so Gatekeeper will ask before the first run. Notarisation is release work, not language work.</td></tr>
<tr><td>Not faster than Rust</td><td>The geomean is «geomean»× of it, «geomean_floor»× with the harness floor taken out of both sides, against a 0.95× target — so the goal is met and the claim is not available. <code>tree</code> at «tree_ratio»× is the worst row. On the systems suite Grasm loses <code>etl</code> by «etl_ratio»×, and wins memory everywhere — «chat_mem_ratio»× on <code>chat</code>. <a href="performance.html">Every row →</a></td></tr>
<tr><td>No 32-bit float</td><td><code>i8</code>, <code>i16</code>, <code>i32</code>, <code>u8</code>, <code>u16</code>, <code>u32</code> and <code>u64</code> are real types that wrap at their width (<code>spec/types.md</code> [T-INT-FIXED], [T-U64]), converted with <code>as_U</code> and <code>try_U</code>; a <code>u64</code> divides, compares, sorts and prints unsigned. <code>usize</code> and <code>f32</code> are refused rather than aliased. There is nothing wider than 64 bits. <code>bytes</code> is writable in place at one byte each, so a byte buffer is no longer eightfold — but a buffer of <em>samples</em> is still <code>[f64]</code> at eight bytes apiece.</td></tr>
<tr><td>No shared mutable state across threads</td><td><code>par_map</code> and <code>par_filter</code> demand an empty effect row and will not reach a <code>ref</code> from outside; a task cannot be spawned per list element. No mutable globals, statics or thread-locals, and a handler holds no state between calls — which is what makes a recording replay.</td></tr>
<tr><td>No SIMD, no file handles</td><td>No intrinsics or autovectoriser. Whole-file and ranged reads only — no <code>seek</code>, no <code>mmap</code>, no streaming encoder. <code>str</code> is immutable, so <code>s = s + x</code> in a loop is quadratic; a <code>StrBuilder</code> appends in amortized constant time (<code>spec/library.md</code> [L-LIB-BUILDER], an experimental clause), or collect and <code>join</code>.</td></tr>
<tr><td>A window, but no widgets</td><td><code>packages/sdl</code> binds SDL2 — window, renderer, streaming texture, event poll — and <code>scripts/sdltest.sh</code> drives the whole path at <b>0.4 ms a frame</b> at 256&times;256 RGBA, gated with no display. What is missing above that is the toolkit: no buttons, sliders, text fields or layout, and no glyph rasteriser, so text means binding SDL2_ttf. Nothing addresses the GPU, and the wasm build ships the interpreter without DOM reach.</td></tr>
<tr><td>A union error cannot be narrowed</td><td><code>(A|B)</code> is raised, propagated and printed, never destructured. Declare one sum type and match it.</td></tr>
<tr><td>Polymorphic recursion</td><td>Refused by name at build time. It is what monomorphization is; no work removes it.</td></tr>
<tr><td>Small standard library</td><td>«methods» methods. Enough for «gold» whole programs and «apps» applications; you will find gaps in something larger.</td></tr>
<tr><td>Linux: v1.1.1 and CI</td><td>v1.1.1 is a Linux release, x86-64 and arm64, built, published and downloaded again by CI on GitHub's Ubuntu runners; it ships the Rust <code>grasm</code> command, which passes CI's gates on both. CI has run since 26 November 2026 on Linux x86-64, Linux arm64, arm64 macOS and x86-64 macOS; since 29 November 2026 every job passes, arm64 macOS's included, which had stopped because macOS 26.7 refuses a native build without an <code>LC_UUID</code>; master fixes it, and macOS gets the fix with the next macOS release (<code>docs/known-issues.md</code>). The <code>grasm</code> command written in Grasm runs on Linux too since 30 November 2026: a stage-2 archive for each Linux target passes the release checks on its own CI runner, and there builds itself to the archive's bytes (<code>.github/workflows/stage2.yml</code>, <code>docs/self-hosting.md</code> §6.32); no release ships it yet. What its compiler's Linux output runs on: since 30 November 2026 the five Linux gates run on CI (<code>.github/workflows/elf.yml</code>, <code>docs/self-hosting.md</code> §6.30) -- a macOS runner compiles and links, and GitHub's Ubuntu 24.04 runners, x86-64 and arm64 natively, run and compare. Their reference is the Rust compiler's objects for the triple, linked with the Rust runtime by the runner's GNU tools; against it, the ELF objects of the compiler written in Grasm, linked by its own linker. On the first green run, 46386060876: on each triple 648 of 648 programs identical, 0 mismatched; 324 links per triple byte for byte GNU ld 2.42's; 28 of 28 controls caught. Getting there found and fixed a fault in <code>compiler/link</code>'s count of GNU ld's symbol hash table, which the earlier local runs, in an Ubuntu 25.10 virtual machine, could not show.</td></tr>
<tr><td>The compiler in Grasm does not ship yet</td><td>A second compiler, written in Grasm, builds itself to a fixed point (<a href="architecture.html">how it is built</a>), but the Rust toolchain is still what a release is built with, the oracle every gate compares against, and the bootstrap. S8, the rest of the toolchain, is closed; S9, the cutover, is under way: its part one gives a stage-2 archive for each of the four platforms that passes the release checks on CI, and no release is built by stage 2 yet.</td></tr>
<tr><td>Tasks refuse every effect</td><td>«tasks» tasks run, and none of them may do I/O. G6's <em>uncolored</em> half is the open one.</td></tr>
<tr><td>The specification is over its budget</td><td>The specification is <b>«spec_pages»</b> pages against the «spec_cap» §19.2 binds it to, and <code>crates/grasm_spec/tests/core.rs</code> fails past 70 because that is where recording the gap stops being enough. It crossed on 12 October when <code>[E-SCHEDULE]</code> was rewritten, and was back at 70, the test's ceiling, on 19 October, by moving records out of normative clauses rather than by raising anything; the commitment is still 20 pages away. The ceiling is not being raised and the metric is not being re-scoped, because <code>spec/core.md</code> rules both out: <em>a number that is met by redefining what counts is not a number</em>. <code>docs/known-issues.md</code> has what closing it costs.</td></tr>
<tr><td>No query engine</td><td>Edit-to-diagnostic is p95 «incr_p95» ms by re-checking the whole program, which is fast enough at this repository's size and will not be at a million lines.</td></tr>
<tr><td>No users but this project</td><td>Nobody has hit it from an angle nobody here thought of.</td></tr>
<tr><td>Region sweep not implemented</td><td>Tier 1's rule is enforced; the bulk deallocation it makes sound is not built.</td></tr>
</table></div>

<h2>Deliberate, and still surprising</h2>
<p>Four things an outside port tripped over in its first week. None is a
defect and each one refuses with a diagnostic that explains itself — they are
here because a reader arriving from Rust, npm or Go will write all four by
reflex, and finding out one at a time costs an afternoon.</p>
<div class="scroll"><table>
<tr><th>You write</th><th>What happens</th><th>Why</th></tr>
<tr><td><code>pub type Shape = …</code></td><td>refused</td>
    <td>Types are one namespace across the whole program, so every type is already reachable from every module. There is nothing for <code>pub</code> to change.</td></tr>
<tr><td><code>let own = 1</code></td><td>refused</td>
    <td><code>own</code> is a parameter mode and one of the «spec_constructs» Core constructs, so it is reserved. It is a common variable name, and that is a real cost of spending the word here.</td></tr>
<tr><td><code>name = "my-pkg"</code></td><td>refused</td>
    <td>A consumer writes <code>import my_pkg</code> with the name bare, so the name has to be a Grasm identifier. Registries whose import syntax quotes the name — npm, PyPI — can afford hyphens; this one cannot.</td></tr>
<tr><td><code>let x = fallible()</code></td><td>refused</td>
    <td>A failure cannot be dropped on the floor. Use <code>try</code> to propagate, <code>match</code> to handle both arms, or annotate the binding <code>: T ! E</code> to hold the failure as a value.</td></tr>
</table></div>

<h2>What is not claimed</h2>
<p>Grasm is not faster than Rust, Go or Zig, and no benchmark here says it is.
It is not battle-tested. Defects are still being found at roughly one per
working session — falling, but not zero, and a language with zero known defects
and no users has told you more about its test suite than about itself.</p>
<p>The <code>no_std</code> conversion that took a hello-world from «hello_was» KB
to «hello_kb» KB found nine defects on its way, and <em>no gate on this page
would have caught any of them</em>: they were in the operating-system layer,
below everything the corpus exercises. Two would have shipped silently —
a variadic <code>open</code> passing a garbage mode, and an <code>RwLock</code>
releasing the wrong lock. <a href="achieved.html">The list is on the
scorecard.</a></p>

<h2>How that is kept honest</h2>
<p>All «findings» findings are written down in <code>ProjectGold/FINDINGS.md</code>,
including the ones that were the test harness's fault, the ones withdrawn as
wrong, and the ones caught before they shipped. Every gate is verified by
breaking the thing it guards and confirming it fails — and one of them had to
be, because <code>replaytest</code> was matching <strong>0 of 39</strong>
journalled builtins and exiting 0 for weeks, its pattern expecting a struct
written on one line. It now asserts its own count, which is the check that
would have caught it on day one.</p>
""",
)

# ---------------------------------------------------------------- roadmap

PAGES["roadmap.html"] = (
    "What is being built next, and what would have to be true to call it done.",
    """
<p class="eyebrow">More</p>
<h1>Roadmap</h1>
<p class="lede">Five workstreams, running alongside the defect loop rather
than instead of it.</p>

<h2>1. This site</h2>
<p>In progress — you are reading it. The <a href="playground.html">playground</a>
now runs programs in the page, on the wasm module <code>wasmtest</code>
compares against a fresh build of the compiler — which is a gate, so that
module is only as current as the last time anybody ran it. It has been wrong
twice: the copy this site serves was five days behind the committed one, and
the committed one was then nine days behind the compiler, so every page under
<code>ProjectGold/</code> was running an older language than the pages
describing it. Both found by checking rather than by noticing. A second
module, built by the compiler written in Grasm, is held to that one by
<code>playtest</code> and is not what this site serves; switching is the
owner's decision (<a href="playground.html">the playground page</a> has its
figures). The
<a href="tutorial.html">tutorial</a> and
<a href="library.html">library reference</a> are the documents themselves,
rendered when the site is written rather than summarised here.</p>

<h2>2. Speed</h2>
<p>«geomean»× of native Rust against a 0.95× target, computed by
<code>scripts/bench.sh</code> from the numbers it prints, so the goal is met and
the suite still has a worst row at «tree_ratio»×: <code>tree</code>. On
2026-10-15 that row was measured apart rather than reasoned about, and the
answer moved. The deficit is the <em>walk</em>, not the building: a traversal
over a tree built outside the timed loop reads the same ratio. Allocation is
not it — interposing <code>malloc</code> counts 206,721 calls and 13.2 MB
against Rust's 196,852 and 18.9 MB, so Grasm allocates no more often and fewer
bytes. The box per node is not it either: the same traversal written in C with
the words inline, with a box between them, and with a header before them all
measure within 0.01 ns of each other. What is left is 3.68 ns a node against
C's 1.63 for identical work, and it is in the emitted code — an accumulator
loop comes out seven instructions of which four are avoidable. The earlier
reading on this page, that storing nodes inline measured <em>1.33× slower</em>,
described the <em>build</em> path, which the profile puts at 28 samples of
4,131. Binary size is
no longer on this list: «hello_kb» KB against a 300 KB target. What is left, in
order: the release path, the atomic reference count every boxed value carries
because a <code>parallel</code> body may hold one, and borrowed string views,
which is what the <code>etl</code> benchmark loses «etl_ratio»× to.</p>

<h2>3. Packages and libraries</h2>
<p>The mechanism is built: manifests, resolution, lockfiles, path and local
registry dependencies, and the capability ceiling. «packages» libraries are
written, all of them inside this repository. What is missing is a remote
registry — nothing fetches and nothing publishes, so nobody else can write the
next one.</p>
<p>This table used to list six libraries as not started —
<code>testing</code>, <code>log</code>, <code>time</code>, <code>uuid</code>,
<code>base64</code> and <code>regex</code>. All six exist. What it tracks now is
the shape of the set rather than a checklist of names:</p>
<div class="scroll"><table>
<tr><th>Area</th><th>State</th></tr>
<tr><td><b>http</b> — server and client</td><td><b>Built.</b> <code>packages/http</code> parses and routes and declares no capability; <code>http_server</code> owns the socket; <code>http_client</code>'s demo talks to <code>http_server</code> over a real one. There is <code>http2frame</code>, <code>http2client</code> and <code>https_client</code> besides.</td></tr>
<tr><td><b>json</b></td><td><b>Built</b>, and so are <code>jsonschema</code>, <code>jsonpath</code>, <code>jsonpatch</code>, <code>jsonpointer</code> and <code>jsonmergepatch</code>. All declare no capability.</td></tr>
<tr><td><b>Concurrency</b></td><td><b>In the language rather than a library.</b> Channels, <code>concurrent</code>/<code>go</code>, actors and <code>chan_select</code> are in, «tasks» tasks run in «tasks_s» s on a compiled build, and <code>net_wait</code> holds many connections on one thread. A task still refuses every effect, which is the half of G6 that is open, and there is no timer library above any of it.</td></tr>
<tr><td><b>Everything else</b></td><td>«packages» libraries, the six that were listed as missing among them. See <a href="packages.html">Packages</a>.</td></tr>
<tr><td><b>A registry</b></td><td><b>The one that matters, and it is not built.</b> Nothing fetches and nothing publishes, so every library here had to be written here — which is also why there are «packages» of them.</td></tr>
</table></div>
<p>The comparison to hyper, axum, tokio, gin and fiber is a comparison against
years of work by thousands of people, and a count does not close it: these are
«packages» libraries with one set of eyes on them and no production use
behind any of them. The honest target for a first release is the packaging to
publish them — so that the next one can be written by somebody else.</p>

<h2>4. Is the compiler ready</h2>
<p>Yes, with the limits on the <a href="status.html">status page</a> stated
rather than glossed. Four engines agree; the list of shapes the native backend
cannot compile is one entry long and permanent.</p>

<h2>The bar for calling it finished</h2>
<p>Zero known defects, every gate green, and <em>two consecutive independent
review rounds finding nothing new</em> — each conducted by someone who has seen
only the language pack, not this repository's history. Those rounds have not
run. Until they do, the claim is not available, and no number of green gates
substitutes for it.</p>

<h2>5. Self-hosting</h2>
<p>Decided on 20 October 2026 and planned in <code>docs/self-hosting.md</code>:
the whole toolchain in Grasm — the compiler, its machine-code backends, the
linker and the runtime — built by <code>grasm</code> itself, with no Rust,
Cranelift, LLVM, C compiler or system linker in building it or in a user's
native build. It writes machine code and object files itself; it never
translates a program to C or any other language. Until the cutover the Rust
toolchain is stage 0: it builds the first stage, it is what a release is built
with, and every gate compares against it.</p>
<div class="scroll"><table>
<tr><th>Stage</th><th>Where it stands, as recorded</th></tr>
<tr><td>S0, TIR</td><td>Specified in <code>docs/tir.md</code>; a TIR interpreter in Grasm prints and exits as <code>grasm run</code> does on every corpus program with a <code>main</code>.</td></tr>
<tr><td>S1, the systems subset</td><td><code>u64</code>, bit operations, builders, raw memory and atomics, function addresses, <code>call_c</code>, <code>export fn</code>, thread-local cells and tuple map keys, each with spec clauses, both engines, conformance tests and a fuzz gate; the context switch was built with the runtime (§5, §6.9).</td></tr>
<tr><td>S2, the frontend</td><td>Lexer, parser, checker and TIR in Grasm, held to the Rust frontend's tokens, trees, TIR and diagnostics; its exit criteria met (§6.13).</td></tr>
<tr><td>S3, the arm64 backend</td><td>Every corpus program with a <code>main</code> that links no system library, 648 of 651, prints and exits as the Cranelift build does (<code>s3subset</code>, 25 and 26 November 2026). Its code is slower than Cranelift's; the figures §6.15 records were taken under load and are marked not to be quoted.</td></tr>
<tr><td>S4, the linker</td><td>Grasm's own; it links the native build on arm64 macOS from source, and <code>cc</code> stays as <code>GRASM_LINKER=cc</code>.</td></tr>
<tr><td>S5, the runtime</td><td>All of the runtime's entry points come from Grasm, and a program links with the Grasm runtime alone (§6.12).</td></tr>
<tr><td>S6, self-compilation</td><td>Built by the Rust toolchain (stage 1), the compiler builds itself with no Rust runtime, no <code>cc</code> and no system linker on the way (stage 2), and stage 2 builds a stage 3 that is the same bytes: <code>fixpoint</code>, 54 of 54 identical, 25 and 26 November 2026.</td></tr>
<tr><td>S7, more targets</td><td>x86-64 Mach-O, run under Rosetta, and Linux ELF on arm64 and x86-64 with an ELF linker. The Linux gates run on CI since 30 November 2026, on x86-64 and arm64 Ubuntu runners (<a href="status.html">the status page</a>).</td></tr>
<tr><td>S8, the rest of the toolchain</td><td>Closed on 29 November 2026. The <code>grasm</code> command is written in Grasm, every subcommand of the Rust one with it, and held to the Rust one by <code>clidiff</code>; the language server runs on a query engine; the wasm32 backend builds the 533 corpus programs <code>wasmsubset</code> compares, each as <code>grasm run</code> and the native build, and a playground module. What it left is cost and limits, moved past S9 by the owner: the debugger's cost per statement, the scheduler's cost per switch, the in-task recursion bound, recursion below 10,000 calls on an engine without JS promise integration, and others (<code>docs/self-hosting.md</code> §11); the site's switch to the Grasm-built playground stays the owner's decision.</td></tr>
<tr><td>S9, the cutover</td><td>Planned and measured on 30 November 2026 (<code>docs/self-hosting.md</code> §6.31): a release built entirely by stage 2, diverse double-compiling against the archived Rust implementation, Rust removed from the main branch and kept on a tag. Part one, done on 30 November 2026 (§6.32): the stage-2 command builds for the host it runs on, and a stage-2 archive for each of arm64 and x86-64 macOS and Linux passes the release checks on its own CI runner, where the command builds itself, to the archive's bytes on arm64 macOS and both Linux hosts. Its programs take 2.65 times the Cranelift build's time (geometric mean, measured under load); the owner's bar is at most 1.25 times, no program over 2 times. No Rust has been removed.</td></tr>
</table></div>
<p>Not promised by the plan: peak performance beyond Cranelift's class, Windows,
or a target beyond the four of S7.</p>
""",
)

# ---------------------------------------------------------------- security

PAGES["security.html"] = (
    "A Grasm package declares what it may reach, and the compiler enforces it.",
    """
<p class="eyebrow">Learn</p>
<h1>A dependency cannot quietly grow teeth.</h1>
<p class="lede">When you install a library that says it does arithmetic, nothing
in Python, Go, Rust or Zig stops it from opening your files or reaching the
network. Grasm writes that permission down and refuses the build when it is
exceeded.</p>

<h2>The attack</h2>
<p>A trusted, pure library ships a patch release. Same name, same signature,
same return value — and it now reads <code>/etc/passwd</code> and writes it
out. Nothing about the call site changes. This is not hypothetical; it is the
shape of every dependency compromise of the last decade.</p>

<div class="term">
  <div class="chrome"><span class="dot"></span><span class="dot"></span><span class="dot"></span>
    <span>app — grasm build</span></div>
  <div class="body"></div>
</div>
"""
    + verdicts()
    + """

<p>Only Grasm’s toolchain refuses. Everywhere else the tampered code builds,
ships and runs; detection is left to runtime sandboxing or to a reviewer
noticing — neither of which the toolchain does.</p>

<h2>How it works</h2>
<p>Two halves. The first is the effect row, which is <em>inferred</em>, so it
cannot be wrong about the body:</p>
"""
    + code(
        """
// the row is worked out from the body, then checked against what you wrote
fn load(path: str) -> str ! IoError / {io} {
    try read_file(path)
}
"""
    )
    + """
<p>The second is the manifest, which is the ceiling for the whole package:</p>
"""
    + code(
        """
[package]
name = "mathlib"
version = "1.0.1"

capabilities = []        # this package may perform no effect at all
"""
    )
    + """
<p>Add the <code>read_file</code> and the package performs <code>io</code>,
which exceeds <code>[]</code>. The error names the exact place:</p>
"""
    + code(
        """
error: package `mathlib` performs `io` but its manifest only permits nothing
  help: either add the capability to that package's manifest, or stop it
        from performing the effect
  performed: `io` at mathlib/src/main.gr:2:9
"""
    )
    + """
<p>The maintainer <em>can</em> raise the ceiling — but the manifest is in the
diff, and a package that used to declare <code>[]</code> and now declares
<code>["io"]</code> is one line a consumer can see, refuse, or gate in CI.
That is the whole design: make the change visible where a human is already
looking.</p>

<h2>What this does not do</h2>
<p class="note"><strong>This is a build-time check, not a sandbox.</strong> It
constrains what code in a Grasm package can be <em>written</em> to do. It does
not contain a process that is already running, it does not survive
<code>unsafe</code>, and it says nothing about a compromised compiler or
operating system.</p>
<ul>
  <li><code>unsafe</code> and <code>extern fn</code> reach C, and C is outside
  this. That is why the tier is called Tier 3, why every call must sit inside an
  <code>unsafe</code> block, <em>and</em> why the package must additionally
  declare the <code>unsafe</code> capability — so a consumer can refuse the
  whole package by reading one line.</li>
  <li><code>exit</code> performs no effect and can still end the process. So
  can a panic and an endless loop. A ceiling bounds what a dependency can
  <em>reach</em>, never how long it runs.</li>
</ul>

<h2>Prior art</h2>
<p>This stands on proven ground. <a href="about.html">Austral</a> pioneered
capability-secure modules, Wyvern did capability-safe modules before that, and
the effect row is <a href="about.html">Koka</a>’s. What no one had shipped is
the combination, with a gate that proves it:
<code>security_bench.sh</code> runs the real attack against four toolchains on
every green build, and three of them wave it through.</p>
"""
)

# ------------------------------------------------------------ architecture

PAGES["architecture.html"] = (
    "How Grasm is built: four engines, one normative interpreter, and the gates that hold them together.",
    """
<p class="eyebrow">Reference</p>
<h1>How it is built.</h1>
<p class="lede">One language, four ways to run it, and a set of gates whose only
job is to stop them disagreeing. The interpreter is the specification; the other
three have to match it.</p>

<h2>The pipeline</h2>
<table>
  <tr><th>Stage</th><th>Crate</th><th>What it produces</th></tr>
  <tr><td>Lexer and parser</td><td><code>grasm_syntax</code></td><td>Tokens, then a tree. Also the formatter.</td></tr>
  <tr><td>Checker</td><td><code>grasm_sema</code></td><td>Types, effect rows, ownership, exhaustiveness — and an <code>Analysis</code> the backend reads.</td></tr>
  <tr><td>Interpreter</td><td><code>grasm_interp</code></td><td>The normative answer.</td></tr>
  <tr><td>Native backend</td><td><code>grasm_native</code></td><td>Cranelift IR, then an object file.</td></tr>
  <tr><td>Runtime</td><td><code>grasm_rt</code></td><td>Reference-counted boxed values with copy-on-write.</td></tr>
  <tr><td>Operating system</td><td><code>grasm_sys</code></td><td>Threads, thread-locals, locks, files, sockets, subprocesses, float maths. Raw syscalls and libc; no <code>std</code>.</td></tr>
  <tr><td>Program ABI</td><td><code>grasm_rt_abi</code></td><td>The <code>#[global_allocator]</code> and <code>#[panic_handler]</code> a linked program needs, and nothing else.</td></tr>
  <tr><td>Fibers</td><td><code>grasm_fiber</code></td><td>The stack switch a lightweight task runs on.</td></tr>
  <tr><td>Wasm</td><td><code>grasm_wasm</code></td><td>The interpreter, compiled for <code>wasm32</code>.</td></tr>
</table>
<p>Those crates are Rust, and they are what a release is built from. Beside
them is a second compiler, written in Grasm.</p>

<h2>The compiler in Grasm</h2>
<p><code>compiler/</code> holds the toolchain again, in Grasm: a frontend to
TIR (<code>compiler/front</code>); a mid-end and register allocators shared by
the arm64 and x86-64 backends (<code>compiler/mir</code>,
<code>compiler/vcode</code>, <code>compiler/aarch64</code>,
<code>compiler/x86_64</code>) and a wasm32 backend
(<code>compiler/wasm32</code>); Mach-O and ELF object writers; a linker for
both (<code>compiler/link</code>); the runtime (<code>compiler/rt</code>); and
the <code>grasm</code> command (<code>compiler/grasm</code>). It writes machine
code and object files itself, with no Cranelift, LLVM, C compiler or system
linker, and never translates a program to another language.</p>
<p>Built by the Rust toolchain, it is stage 1. Stage 1 builds the compiler
again, on its own runtime and linked by its own linker, with no Rust runtime,
no <code>cc</code> and no <code>grasm</code> on the way: stage 2. Stage 2
builds stage 3, and <code>fixpoint</code> requires the two to be the same
bytes — on 25 and 26 November 2026, 54 compared, 54 identical. On the same
runs it was held to the Rust toolchain: 648 corpus programs built by its arm64
backend identical to the Cranelift build (<code>s3subset</code>), 533 compiled
to wasm identical to <code>grasm run</code> and the native build
(<code>wasmsubset</code>), and the whole <code>clidiff</code> with stage 2's
<code>grasm</code> command passing against the Rust command.</p>
<p>It does not ship yet. Until the cutover the Rust toolchain stays stage 0,
the oracle every gate compares against, and what a release is built with;
<a href="roadmap.html">the roadmap</a> has each stage, and
<code>docs/self-hosting.md</code> every gate's line.</p>

<h2>Why a compiled program links no standard library</h2>
<p>A hello-world was «hello_was» KB, and about «symbolizer_kb» KB of it was
Rust's own backtrace symbolizer — a DWARF reader, pulled in by
<code>std</code>'s default panic hook, which a hello-world never calls. All four
crates a compiled program links are <code>no_std</code> now, which is what
<code>grasm_sys</code> exists for: every operating-system facility the runtime
needs, over raw syscalls and libc rather than over <code>std</code>. A
hello-world is «hello_kb» KB, and <code>nm</code> shows zero symbolizer
symbols.</p>
<p>Two consequences worth stating, because they are constraints rather than
wins. A <code>#[panic_handler]</code> returns <code>!</code>, so a
<code>no_std</code> crate cannot unwind — <code>panic = "abort"</code> is not a
preference here, it is the only option. And the operating-system layer is now
code this project owns and must get right: the conversion found nine defects,
<a href="achieved.html">listed on the scorecard</a>, of which the gates on this
page would have caught none.</p>

<h2>Why the checker hands types to the backend</h2>
<p>It did not, once. The backend re-derived them — roughly 950 lines of a
<em>second</em> type inference — and nine of twelve findings in one period
traced to the two disagreeing. The checker now exports every expression’s
resolved type; it answers 94% of the backend’s questions on real code and
87% on generated code. Where it answers, the two <em>cannot</em> disagree,
because there is only one answer.</p>
<p>Nothing was deleted on the strength of that, and the reason is recorded:
an arm the corpus never reaches is not an arm nothing reaches.</p>

<h2>The memory model, plainly</h2>
<p>Boxed values — strings, lists — are reference-counted with
copy-on-write. The count is atomic so a value may cross a thread, and that cost
was measured rather than assumed: 4.3% on the most reference-count-heavy
program here, no movement at all on three others, about half a percent on the
geometric mean.</p>
<p>Effects, capabilities, ownership modes and exhaustiveness are erased before
codegen and cost nothing at run time. <code>ref T</code> costs a generation
check. <code>region</code> is checked but does not yet free in bulk — the
specification says so in the clause itself rather than implying otherwise.</p>

<h2>The gates</h2>
<p>«gates» of them, each judged by its exit code and nothing else. That rule
exists because a gate once reported <code>identical: 184  mismatched: 0</code>,
which was true, while failing three lines further down.</p>
<div class="grid two">
  <div class="card"><h3>Agreement</h3><p>difftest, crosstest, wasmtest and
  agreetest run the corpus through every engine and require identical bytes.</p></div>
  <div class="card"><h3>Differential</h3><p>Against things outside this project:
  OpenSSL for certificates, real zlib, git’s own object store, V8 for
  WebAssembly, clang’s assembler.</p></div>
  <div class="card"><h3>Generated</h3><p>«generators» generators build programs
  nobody wrote, then require every engine to agree on them too.</p></div>
  <div class="card"><h3>Laws</h3><p>«law_defs» properties that must hold. A law a
  degenerate implementation satisfies is not a law, and each one here is chosen
  so that it is not.</p></div>
</div>

<h2>Record and replay</h2>
<p>Every builtin that touches the world is journaled. A recorded run replays
deterministically, and the gate requires each journaled builtin to
<em>refuse</em> under an empty journal — so a replay cannot quietly reach
the real world instead.</p>
"""
)

# ---------------------------------------------------------------- about

PAGES["about.html"] = (
    "What Grasm is, the research it ships, and exactly where it stands.",
    """
<p class="eyebrow">More</p>
<h1>A language built on twenty years of research.</h1>
<p class="lede">Grasm is a systems language with an effect system, capability
ceilings on packages, and tiered ownership without lifetime annotations. It is
version «version», it has «packages» libraries, and every one of them was
written inside this repository.</p>

<h2>The lineage</h2>
<p>Every mechanism in Grasm has a research pedigree — a decade or two of papers
and prototypes behind it, in languages most working programmers never get to
use. Grasm is where they arrive together, in one toolchain, with gates that
prove the combination holds.</p>
<table>
  <tr><th>In Grasm</th><th>Where it came from</th></tr>
  <tr><td><code>let</code> / <code>inout</code> / <code>own</code>, value semantics, no lifetimes</td>
      <td><b>Hylo</b> (formerly Val) has <code>let</code>/<code>inout</code>/<code>sink</code>. <b>Swift</b> has exclusivity, ARC and copy-on-write.</td></tr>
  <tr><td>Effect rows, inferred and unified</td>
      <td><b>Koka</b> — row-based effect types with inference. Also <b>OCaml 5</b>, <b>Unison</b>, <b>Eff</b>, <b>Frank</b>.</td></tr>
  <tr><td>Capability ceiling per module</td>
      <td><b>Austral</b> — capability-secure, no ambient I/O. <b>Wyvern</b>, and the <b>E</b> language before it.</td></tr>
  <tr><td>Reference counting with copy-on-write</td>
      <td><b>Swift</b>, <b>Nim</b>.</td></tr>
  <tr><td>Generational references</td>
      <td>The slotmap pattern, in every entity-component system.</td></tr>
  <tr><td>A reference interpreter as the specification</td>
      <td><b>WebAssembly</b> set the precedent: a reference implementation that <em>is</em> the specification.</td></tr>
</table>
<p>The closest single comparison is <b>Hylo plus Koka, tied to a manifest the
way Austral does it</b> — and that combination has never shipped as one
language before. Each of those ideas is proven on its own; putting all of them
in the same type system, and holding them there with «gates» gates on every
build, is the part that is new.</p>

<h2>The honest edge</h2>
<p>Version «version», pre-alpha, built inside one repository. Everything above is real and
gated; here is precisely where the edge of it sits today, so nobody finds out
the hard way:</p>
<ul>
  <li><b>The library set is young.</b> «packages» of them, every one written
  in Grasm and every one capability-declared — which is why they exist at all.
  Python has hundreds of thousands, and none of them can tell you what they
  reach for.</li>
  <li><b>Rust and Zig are still faster.</b> «geomean»× of Rust on the
  benchmark geomean — close, and not ahead.
  <a href="achieved.html">The numbers</a> say exactly where, including the
  systems suite Grasm loses on time and wins on memory.</li>
  <li><b>You would be early.</b> Nobody outside this repository has written
  Grasm yet.</li>
  <li><b>Native debugging is not there yet.</b> The Debug Adapter Protocol
  server works against the interpreter. The Cranelift backend emits no DWARF,
  so GDB and LLDB cannot meaningfully inspect a compiled binary.</li>
  <li><b>Concurrency without async/await.</b> Threads, channels, structured
  concurrency and non-blocking I/O on a single thread — «tasks» tasks in
  «tasks_s» s. A task refuses every effect, which is deliberate and which is
  also not yet the concurrency the plan asks for.</li>
</ul>

<h2>Who it is for</h2>
<p>Anyone who treats an untrusted dependency reaching the network or the
filesystem as a threat, and who wants the compiler to enforce that boundary
rather than a sandbox at run time. Rust, Go, Zig and Python all leave that gap
wide open. Closing it is the whole point of this language.</p>

<h2>How it is built</h2>
<p>«clauses» normative clauses in «spec_lines» lines of specification, under a
hard ceiling — every addition since has been paid for by compressing prose
already written. «stable» clauses are <code>stable</code> and will not change
incompatibly before 2.0; «provisional» are <code>provisional</code> and
«experimental» are <code>experimental</code>. Version 1.0 promoted nothing: a
clause moves when it passes the five-part test, one at a time, on its own
evidence.</p>

<p class="note">A count on this site — clauses, libraries, programs,
gates — is computed from the repository as the page is written. A
<em>measurement</em> is read out of the document that recorded it, so the page
and the record cannot disagree and a record that changes shape fails the build
rather than leaving a stale number here. If a gate has not run, the page says
so rather than printing a figure nobody took. That is not a claim that nothing
here is typed: a target, and a number quoted from a story about how something
was found, are both typed, and both say where they came from.</p>
"""
)


# ---------------------------------------------------------------- syntax

def _row(name, note, src):
    return (
        f'<div class="syn-row"><div class="k">{name}<span>{note}</span></div>'
        f'<div class="v">{code(src)}</div></div>'
    )


def _table(rows):
    return '<div class="syn">' + "".join(_row(*r) for r in rows) + "</div>"


PAGES["syntax.html"] = (
    "Every construct in Grasm, with an example of each.",
    """
<p class="eyebrow">Reference</p>
<h1>Syntax</h1>
<p class="lede">The whole language on one page. Every form below is checked by
a conformance program in <code>spec/conformance</code>, so an example that
stopped compiling would fail the build rather than sit here misleading
somebody.</p>

<h2>Declarations</h2>
"""
    + _table([
        ("fn", "A function. The row after <code>/</code> is inferred and checked.",
         """fn add(a: i64, b: i64) -> i64 {
    a + b
}

fn greet(name: str) / {io} {
    print("hello, {name}")
}"""),
        ("pub", "Visible outside the module. Types are always visible.",
         """pub fn parse(text: str) -> i64 {
    text.parse_int() ?? 0
}"""),
        ("let / var", "A binding. <code>let</code> cannot be reassigned.",
         """let limit = 10
var seen = 0
seen = seen + 1"""),
        ("type — struct", "Named fields. At least one.",
         """type Point = {
    x: f64,
    y: f64,
}"""),
        ("type — sum", "Alternatives, each with named payload fields.",
         """type Shape =
    | Circle(r: f64)
    | Rect(w: f64, h: f64)
    | Empty"""),
        ("type — alias", "Another name for a type.",
         "type Meters = f64"),
        ("effect", "An interface a handler supplies at the call site.",
         """effect Clock {
    fn now() -> i64
}"""),
        ("interface / impl", "A contract and its implementation.",
         """interface Show {
    fn show(self) -> str
}"""),
        ("import", "A module or package. Named by its last path segment.",
         "import json\nimport crypto_hash"),
        ("const", "A module-level value, one for the whole program.",
         "pub let MAX_RETRIES = 5"),
        ("test", "A unit test, or a property test when it takes parameters.",
         """test "reversing twice is the identity" (xs: [i64]) {
    assert(xs.rev().rev() == xs)
}"""),
        ("extern fn", "A C symbol. Tier 3 — every call sits in <code>unsafe</code>.",
         """extern fn getpid() -> i64
extern fn strlen(s: str) -> i64"""),
    ])
    + """
<h2>Types</h2>
"""
    + _table([
        ("Primitives", "<code>i64</code> and the fixed widths <code>i8</code> to <code>u32</code>, one float, and text is UTF-8.",
         "let a: i64 = 42\nlet b: f64 = 1.5\nlet c: bool = true\nlet d: str = \"text\""),
        ("bytes", "A sequence of 0..255. Distinct from <code>[i64]</code> on purpose, "
         "and writable in place at one byte each rather than eight.",
         """let raw: bytes = bytes_of([72, 105])
let from_text = "hi".to_bytes()

var buf = bytes_filled(4, 0)
buf.set(0, 255)
buf.fill(7)
buf.copy_from(2, raw)"""),
        ("Lists", "Homogeneous and growable.",
         "let xs: [i64] = [1, 2, 3]\nlet empty: [str] = []"),
        ("Maps", "Keyed, with <code>get</code> returning an <code>Option</code>.",
         """var m: Map[str, i64] = map()
m.set("k", 1)
let v = m.get("k") ?? 0"""),
        ("Tuples", "Positional, reached with <code>.0</code>.",
         "let pair = (1, \"one\")\nlet first = pair.0"),
        ("Option", "<code>Some</code> or <code>None</code>.",
         """let found: Option[i64] = Some(3)
let n = found ?? 0"""),
        ("Error unions", "<code>T ! E</code> — a value or a failure.",
         """fn half(n: i64) -> i64 ! MathError {
    if n % 2 != 0 {
        fail(NotEven(n))
    }
    n / 2
}"""),
        ("Function types", "<code>fn(...)</code> closes up; it is a type, not a call.",
         "fn apply(f: fn(i64) -> i64, v: i64) -> i64 {\n    f(v)\n}"),
        ("Generics", "Square brackets, on the declaration.",
         """fn first_of[T](xs: [T]) -> Option[T] {
    if xs.len() == 0 {
        return None
    }
    Some(xs[0])
}"""),
        ("ref T", "Tier 2 — a generational reference, storable in a struct.",
         """let r = ref(Point{ x: 1.0, y: 2.0 })
let alive_now = alive(r)
release(r)"""),
    ])
    + """
<h2>Expressions</h2>
"""
    + _table([
        ("Operators", "<code>and</code>, <code>or</code>, <code>not</code> are words. <code>^</code> is power.",
         """let a = 1 + 2 * 3 - 4 / 2 % 3
let b = 2 ^ 8
let c = a > 0 and not (b < 0)"""),
        ("Comparison", "Structural, on everything comparable.",
         "let same = [1, 2] == [1, 2]"),
        ("if", "An expression: it yields a value.",
         """let label = if n > 0 {
    "positive"
} else {
    "not"
}"""),
        ("match", "Exhaustive. Arms are newline-separated.",
         """match shape {
    Circle(r) -> 3.14159 * r ^ 2
    Rect(w, h) -> w * h
    Empty -> 0.0
}"""),
        ("Patterns", "Literals, wildcards, alternatives, and tuples.",
         """match n {
    0 -> "zero"
    1 | 2 | 3 -> "small"
    _ -> "large"
}"""),
        ("Closures", "<code>|params| body</code>. The body may be a block.",
         """let double = |n| n * 2
let total = xs.fold(0, |acc, v| acc + v)"""),
        ("Interpolation", "<code>{}</code> inside a string. A literal brace is <code>\\{}</code>.",
         'print("{name} has {xs.len()} item(s)")'),
        ("try", "A prefix. Propagates the error branch.",
         """fn load(path: str) -> str ! IoError / {io} {
    try read_file(path)
}"""),
        ("??", "The else of an Option or a fallible call. Lazy.",
         'let port = env("PORT") ?? "8080"'),
        ("Pipeline", "<code>|></code> feeds the left into the right.",
         'let n = xs |> len'),
        ("Ranges", "<code>..</code> excludes the end, <code>..=</code> includes it.",
         "for i in 0..10 {\n    print(\"{i}\")\n}"),
        ("Blocks", "A block is an expression; its last line is its value.",
         """let v = {
    let a = 2
    a * a
}"""),
    ])
    + """
<h2>Statements and control</h2>
"""
    + _table([
        ("for", "Over a list, a map or a range.",
         """for x in xs {
    print("{x}")
}"""),
        ("while", "While the condition holds.",
         """while queue.len() > 0 {
    let _v = queue.pop()
}"""),
        ("break / continue", "Leave or skip an iteration.",
         """for x in xs {
    if x < 0 {
        continue
    }
    if x > 99 {
        break
    }
}"""),
        ("return", "Leaves the function early.",
         """fn find(xs: [i64], want: i64) -> bool {
    for x in xs {
        if x == want {
            return true
        }
    }
    false
}"""),
        ("fail", "Takes the error branch of a <code>T ! E</code>.",
         "fail(NotEven(n))"),
        ("Assignment", "<code>=</code>, and the compound forms.",
         "var n = 0\nn = 5\nn += 1\nn -= 1\nn *= 2\nn /= 2"),
    ])
    + """
<h2>Ownership and effects</h2>
"""
    + _table([
        ("Parameter modes", "Default reads; <code>inout</code> mutates; <code>own</code> takes.",
         """fn read(xs: [i64]) -> i64 { xs.len() }
fn grow(inout xs: [i64]) { xs.push(1) }
fn consume(own xs: [i64]) -> i64 { xs.len() }"""),
        ("Effect rows", "Written after <code>/</code>. Inferred, then checked.",
         """fn fetch(url: str) -> str ! IoError / {io, net} {
    try http_get(url)
}"""),
        ("with / handled_by", "Supplies a handler for an effect, for one scope.",
         """with Clock handled_by ClockHandler{ now: || 1000 } {
    print("{Clock.now()}")
}"""),
        ("region", "Tier 1 — nothing allocated inside may outlive it.",
         """region {
    var scratch: [i64] = []
    scratch.push(1)
}"""),
        ("unsafe", "Tier 3 — where the guarantees stop, named in the source.",
         """unsafe {
    let pid = getpid()
}"""),
        ("parallel / spawn", "Structured concurrency: the block waits for its tasks.",
         """parallel {
    spawn {
        print("one")
    }
    spawn {
        print("two")
    }
}"""),
    ])
    + """
<h2>Lexical</h2>
"""
    + _table([
        ("Comments", "<code>//</code> to end of line; <code>/* */</code> nests; <code>///</code> documents.",
         """// a line
/* a block /* that nests */ */
/// documentation for what follows
fn documented() -> i64 { 1 }"""),
        ("Numbers", "Decimal, hex, underscores, floats and exponents.",
         "let a = 1_000_000\nlet b = 0xFF\nlet c = 1.5\nlet d = 1e-9"),
        ("Strings", "Double-quoted, with escapes; <code>\"\"\"</code> for raw.",
         'let s = "a\\tb\\n"\nlet raw = """no escapes here"""'),
        ("Statement ends", "A newline ends a statement. A line may continue if it ends with an operator.",
         """let total = 1 +
    2 +
    3"""),
        ("Identifiers", "Letters, digits and <code>_</code>; not starting with a digit.",
         "let snake_case = 1\nlet _ignored = 2"),
    ])
    + """
<p class="note"><strong>One namespace for types.</strong> Every type is
reachable from every module, which is why <code>pub</code> means nothing on
one — and why two packages cannot both declare a <code>Node</code>. A generator
checks the whole package set for that collision on every build.</p>

<p><a href="language.html">The language reference</a> gives the rules behind
these forms; <a href="spec.html">the specification</a> gives the clause and the
conformance program for each.</p>
"""
)
# ---------------------------------------------------------------- different


def _why_row(icon, head, body):
    return (
        f'<div class="card"><span class="ico">«{icon}»</span>'
        f"<h3>{head}</h3>{body}</div>"
    )


PAGES["different.html"] = (
    "What Grasm does that Python, Go, Rust and Zig do not.",
    """
<p class="eyebrow">Start</p>
<h1>Seven things nothing else gives you.</h1>
<p class="lede">Seven capabilities you cannot get from the four languages a
working programmer would otherwise reach for — each one shipped, and each one
with the gate that proves it holds. Every idea here has a lineage, and
<a href="about.html">the About page names it</a>; what follows is what only
Grasm puts in your hands.</p>

<h2>1. A dependency cannot reach further than its manifest</h2>
<p>This is the reason the language exists, and no production toolchain a
working programmer would reach for enforces it. A package writes down the
effects it may perform. The compiler infers what the code <em>actually</em> does, through
every call and into every dependency, and refuses to build when the two
disagree — in the package, and in every consumer of it.</p>
"""
    + code(
        """[package]
name = "mathlib"

capabilities = []          # reaches nothing at all""",
        "mathlib/grasm.toml — the ceiling, in one line a reviewer can see.",
    )
    + """
<p>A trusted pure library ships a patch release that starts reading
<code>/etc/passwd</code>. Same name, same signature, same return value.
<code>scripts/security_bench.sh</code> runs that tamper against four toolchains
on every green build:</p>
"""
    + verdicts()
    + """
<p>Three of them ship it. Everywhere else the answer is a runtime sandbox or a
human reading the diff; here it is a type error, before anything runs.</p>
<p>The test of whether that is a real design or only a mechanism is how much of
the library set can live under it. Of «packages» libraries,
<strong>«packages_pure» declare no capability at all</strong> — they
compute and nothing else — and only «packages_reaching» ask for any.
A library that joins paths, formats a date, parses JSON, hashes a password or
validates a schema acquires no reach by doing so. Of the ones that do ask,
«cap_io» ask for <code>io</code> and «cap_net» for <code>net</code>
— some for both — and <strong>«cap_unsafe» for
<code>unsafe</code></strong>: one
library in «packages» may call into C at all, and which one is a line in
a manifest rather than a thing you have to go and find out.
<a href="security.html">How it works →</a></p>

<h2>2. The effect row is inferred, so a signature cannot lie</h2>
<p>You do not write the row after <code>/</code>. The compiler works it out
from the body and checks it against whatever was declared, so a function that
starts touching the network stops compiling — and so does every caller that
was not given the same permission. A declaration you have to maintain by hand
is a declaration that drifts; this one cannot.</p>
"""
    + code(
        """fn safe_div(a: i64, b: i64) -> i64 ! MathError {
    if b == 0 {
        fail(DivByZero)
    }
    a / b
}

fn load(path: str) -> str ! IoError / {io} {
    try read_file(path)
}""",
        "! MathError is a failure the caller must handle. / {io} is a permission the caller must have.",
    )
    + """
<h2>3. Four engines, and one of them is the referee</h2>
<p>A language with one implementation and a test suite can only ask "did the
output change". Grasm has four engines — interpreter, bundle, ahead-of-time
native, and wasm — and the interpreter is <em>normative</em>: the specification
is written against it and the other three have to match it byte for byte on
stdout, exit code and diagnostics.</p>
<p>That turns a test suite into an oracle. All «programs» standalone
programs in the corpus run through the interpreter, the bundle and the native
build and are compared on every build; the last recorded run of that gate
covered «difftest» of them. «wasm_ok» also run in the browser engine
— «wasm_skip» are skipped, because they want a filesystem, a socket, a
process or threads, and both figures are from a run on «when_wasm_ok» — and
all «cross» are compiled for x86_64, linked
with <code>cc -arch x86_64</code> and <strong>run under Rosetta</strong>, which
reaches code the arm64 build never does: <code>readdir$INODE64</code> exists
only there, and x86_64 passes variadic arguments in registers where arm64 puts
them on the stack. A defect does not have to be predicted to be caught — it
only has to make two engines disagree.</p>
<div class="viz">
  <canvas id="engines" data-programs="«difftest»"
    aria-label="Programs flowing through four engines to one answer"></canvas>
  <div class="cap">difftest · crosstest · wasmtest — «difftest» programs, 0 mismatched</div>
</div>

<h2>4. A run recorded in production replays in a browser</h2>
<p><code>GRASM_RECORD</code> writes a journal of everything a run read from
outside itself. <code>GRASM_REPLAY</code> hands it back, and the replaying run
reaches outside itself for <strong>nothing</strong> — not the reads, and not
the writes. All «replay_builtins» journalled builtins, on all four engines:
the whole <code>io</code>, <code>net</code> and <code>proc</code> surface bar
<code>print</code>, which is repeated on purpose.</p>
<p>The part that is unusual: a journal recorded by the <em>native</em> build
replays byte-identically <em>inside a wasm module that has no sockets, no
processes and no filesystem</em> — TCP session and child process included.
<code>scripts/replaytest.sh</code> additionally runs each of those builtins
under an empty journal and requires it to refuse, so a builtin that quietly
stopped being recorded fails the build.</p>

<h2>5. Ownership in tiers, and no lifetime annotations anywhere</h2>
<p>Four ways to own a value, chosen per value rather than per language. Value
semantics by default; <code>region</code> when a scope should own its
allocations; <code>ref</code> — a generational reference — when a graph needs
one; <code>unsafe</code> where the guarantees stop, named in the source so a
grep finds every place they do.</p>
<p>No <code>'a</code>, no borrow checker to argue with, and no garbage
collector either. <a href="tiers.html">The four tiers →</a></p>

<h2>6. The specification is normative, and every clause has a program</h2>
<p>«clauses» normative clauses in «spec_lines» lines, under a hard ceiling —
every addition since has been paid for by compressing prose already written —
and «conformance» programs in <code>spec/conformance</code>, so a clause is
not a sentence about intent but a file that fails. «stable» clauses are
<code>stable</code> and will not change incompatibly before 2.0;
«provisional» are <code>provisional</code> and «experimental» are
<code>experimental</code>, and a clause moves between those levels one at a
time, on its own evidence.</p>

<h2>7. A hello-world is «hello_kb» KB, on a stable toolchain</h2>
<p>It was «hello_was» KB, of which about «symbolizer_kb» KB was Rust's own backtrace
symbolizer, reached from the default panic hook. All four crates a compiled
program links are now <code>no_std</code>; <code>nm</code> shows zero
symbolizer symbols; no nightly compiler is involved.
<a href="achieved.html">The nine defects that came out of that conversion →</a></p>

<h2>What this does not buy you</h2>
<p>The same list is on the <a href="about.html">About</a> and
<a href="status.html">Status</a> pages, because it belongs next to every claim
above and not only at the end of the site.</p>
<div class="scroll"><table>
<tr><th>If you need</th><th>Then</th></tr>
<tr><td>Libraries</td><td>There are «packages», and every one was written inside this repository. Python has hundreds of thousands.</td></tr>
<tr><td>To be faster than Rust</td><td>You will not be. The geomean is «geomean»× of Rust on the benchmark suite, and <em>no benchmark here claims a win over it</em>. On the systems suite Grasm loses <code>etl</code> by «etl_ratio»×, is at throughput parity on <code>proxy</code> and last on its tail, and wins memory everywhere — «chat_mem_ratio»× on <code>chat</code>, which is «chat_rss» MB against Rust's «chat_rss_rust». <a href="performance.html">Every row →</a></td></tr>
<tr><td>To hire</td><td>Nobody outside this repository has written Grasm.</td></tr>
<tr><td>A native debugger</td><td>There is a DAP server and it works against the interpreter. The Cranelift backend emits no DWARF, so GDB and LLDB cannot meaningfully inspect a compiled binary.</td></tr>
<tr><td>async/await</td><td>There are threads, channels, structured concurrency and non-blocking I/O on one thread. There is no async/await, and tasks still refuse every effect.</td></tr>
<tr><td>Linux, today</td><td>v1.1.1 ships the Rust <code>grasm</code> command for Linux on x86-64 and arm64, held by CI there; the <code>grasm</code> command written in Grasm does not run on Linux yet. The compiler written in Grasm has arm64 and x86-64 Linux backends and its own ELF linker, and since 30 November 2026 CI runs the corpus built by it on Ubuntu 24.04 runners, x86-64 and arm64: 648 of 648 identical to the Rust compiler's build on each triple, 0 mismatched.</td></tr>
</table></div>

<p class="note"><strong>The one-line version.</strong> Everywhere else, the
boundary between your code and a dependency you did not read is enforced at run
time, by a sandbox, or not at all. Here it is enforced by the type checker, and
there are four engines that agree on what that means.</p>
""",
)


# ---------------------------------------------------------------- achieved


def _goal(name, target, pct, measured, hit, note):
    """One scorecard row: what the goal asks, how far along, and the figure."""
    cls = "hit" if hit else "miss"
    num = "num" if hit else "num miss"
    return (
        f'<div class="bar-row"><span class="what">{name}<br>'
        f'<span class="goal">{note} · {target}</span></span>'
        f'<span class="bar-track"><span class="bar-fill {cls}" '
        f'data-pct="{pct}"></span></span>'
        f'<span class="{num}">{measured}</span></div>'
    )


PAGES["achieved.html"] = (
    "The eleven north-star goals, what each measures, and where each one stands.",
    """
<p class="eyebrow">More</p>
<h1>Every goal, measured.</h1>
<p class="lede"><code>MASTERPLAN.md</code> §2.3 sets ten measurable goals and
§19.3 adds an eleventh; two of them split in two, so the scorecard has
«goals_total» rows. <strong>«goals_met» are met</strong>, «goals_over» are
narrowly over, and «goals_blocked» cannot be measured at all without users.
<code>scripts/northstar.sh</code> takes the readings it can take and prints a
scorecard rather than failing on a miss — a gate that is red on purpose is a
gate people learn to ignore — but it <em>does</em> fail when a reading cannot
be taken, which is how a metric quietly stops being collected.</p>

<div class="bars">
"""
    + _goal("Ship a real service", "≤ 1 week, Go/TS dev", 0,
            "no users", False, "G1")
    + _goal("Geomean vs Rust", "≥ 0.95×", 100,
            "«geomean»×", True, "G2")
    + _goal("Frontend throughput", "≥ 500k LOC/s", 100,
            "«locs_low»–«locs_high»k", True, "G3")
    + _goal("Edit to diagnostic", "≤ 50 ms", 100,
            "p95 «incr_p95» ms", True, "G3, at this repo's scale")
    + _goal("Safe-subset guarantees", "100%", 100,
            "1 gap, permanent", True, "G4")
    + _goal("Hello-world binary", "≤ 300 KB", 100,
            "«hello_kb» KB", True, "G5")
    + _goal("Tasks per node", "≥ 1M", 100,
            "«tasks»", True, "G6, task count only")
    + _goal("Capability-sandboxed deps", "100%", 100,
            "refused", True, "G7")
    + _goal("Failure → deterministic replay", "≥ 99%", 100,
            "«replay_builtins» builtins", True, "G8, the % is unmeasured")
    + _goal("C ABI import overhead", "zero-cost", 100,
            "zero-cost", True, "G9")
    + _goal("Adoption", "≥ 500 companies", 0,
            "zero", False, "G10")
    + _goal("Tokens vs Python", "≤ 1.00×", 96,
            "«tokens_py»×", False, "G11")
    + _goal("Tokens vs Go", "≤ 0.60×", 98,
            "«tokens_go»×", False, "G11")
    + """
</div>
<p>Three of those rows carry a qualification that the bar cannot show, and they
are the three worth reading twice. <strong>G3's 50 ms</strong> is met at this
repository's scale — p50 «incr_p50» ms, p95 «incr_p95» ms on its largest
program — and the plan frames that goal at a million lines, which a
whole-program re-check will never reach; that needs the query engine nobody has
built. <strong>G6</strong> is met for the task count and the <em>uncolored</em>
half is still open: tasks refuse every effect. <strong>G8</strong>'s mechanism
is met on all four engines, and the ≥99% figure is unmeasurable because nobody
has run a Grasm program in production.</p>

<h2>The gates, and what each one would catch</h2>
<p>Judged by exit code alone, «gates» of them. These are the figures from the
last recorded run on this machine:</p>
<div class="scroll"><table>
<tr><th>Gate</th><th>Scope</th><th>Result</th></tr>
<tr><td>difftest / corpus</td><td>«difftest» programs</td><td><b>0 differences</b> across the engines</td></tr>
<tr><td><code>leakcheck</code></td><td>«leak_programs» programs</td><td><b>0 leaks</b> on 12 October. One was found on 15 October — <code>spec/conformance/E-VALUE-SEMANTICS.gr</code> held 16 allocations at exit, and the ratchet is at zero, so the gate was red — and on 19 October it reported 0 leaking of 579 checked. See <code>docs/known-issues.md</code>.</td></tr>
<tr><td><code>usecheck</code>, the <code>poison</code> build</td><td>«use_programs» programs</td><td><b>0 differences</b></td></tr>
<tr><td><code>crosstest</code> x86_64 under Rosetta</td><td>«cross_total» programs</td><td><b>«cross_pass» pass</b>, 0 real failures, 60 declined — <em>retaken on a quiet machine on «when_cross»: all «cross», nothing declined</em></td></tr>
<tr><td><code>clippy --all-targets</code></td><td>native and wasm32</td><td>0</td></tr>
<tr><td>unit tests</td><td>every crate</td><td><b>«unittests» pass</b></td></tr>
<tr><td><code>replaytest</code></td><td>every journalled builtin</td><td>each one refuses under an empty journal</td></tr>
<tr><td>fuzzers</td><td>«generators» generators</td><td>clean</td></tr>
<tr><td>conformance</td><td>«conformance» programs</td><td>one per normative clause</td></tr>
</table></div>
<p><code>leakcheck</code> and <code>usecheck</code> are the two no other check
replaces: a leaking program produces exactly the right output, and a premature
free makes a value <em>less</em> live rather than more, so neither shows up in a
diff of what was printed.</p>
<p class="note"><strong>One caveat on that table, stated rather than buried.</strong>
The <code>crosstest</code> figure was taken on a machine at load 38 rising to
134, where two <em>parallel</em> tests differed and then agreed on re-run, 3 of
3 and 2 of 2. They are recorded as load artefacts because that is what they
are, and the figure was taken again on a quiet machine, as the row says.</p>

<h2>The three that moved, and what moved them</h2>

<h3>G5: «hello_was» KB → «hello_kb» KB</h3>
<p>About «symbolizer_kb» KB of that binary was Rust's own backtrace symbolizer — gimli,
addr2line, rustc_demangle — reached from std's default panic hook, and nothing
in a hello-world ever called it. All four crates a compiled program links are
now <code>no_std</code>, with a new <code>grasm_sys</code> crate underneath
them for the operating system and <code>grasm_rt_abi</code> supplying the
allocator and the panic handler. <code>nm</code> shows zero symbolizer symbols.
Nightly was not needed.</p>
<p>The conversion found <strong>nine defects</strong>, and the gates would have
caught none of them — they are all below the level the corpus exercises.
Five of the nine: <code>open</code> and <code>fcntl</code> were declared
non-variadic, and arm64 passes variadic arguments on the stack, so the mode
argument was garbage; <code>RwLock::write</code> released a mutex rather than
the lock it took, so a second writer hung; an <code>exec</code> failure was
indistinguishable from exit 127, which the specification requires to be
distinguishable; <code>AF_INET6</code> was 30 on Linux, where it is 10; and
<code>thread::scope</code> let its reference escape, which needed somebody to
write the line that escapes before anything noticed.</p>
<p class="note">A figure in that story was wrong in public first. It was
reported as 68.3 KB for several commits — the branch head was
«hello_kb» KB. The
difference is one 16 KB page of <code>__TEXT</code> quantisation around 1.9 KB
of real code: on Mach-O a segment is 16 KB-aligned, so a kilobyte of code can
move a file by seventeen. <code>docs/binary-size.md</code> bisects it to the
commit.</p>

<h3>G6: «tasks_was» tasks in «tasks_was_s» s → «tasks» in «tasks_s» s</h3>
<p>The scheduler resumed every live task every round, so N tasks needed N
rounds of N resumes — quadratic, and at that rate a million tasks is hours.
The fix that looked obvious was built first and measured at nothing: a version
per channel still wakes every blocked sender when the receiver takes one value.
What worked is a wait queue <em>per channel and per side</em>, so a send wakes
a receiver rather than another sender, and a round costs what is runnable.</p>
<p>That changed an observable rule, so the specification changed with it:
<code>[E-SCHEDULE]</code> now wakes the longest-waiting sender or receiver
instead of going round-robin. It is an <em>experimental</em> clause, and all
«conformance» conformance programs produce identical output across the change.
The interpreter stops near «interp_tasks» tasks and is allowed to: an
interpreter frame costs about 10 KB where a compiled one costs 30 bytes.</p>

<h3>G2: the compiler did not change, the ruler did</h3>
<p>This row used to read "4 of 7 programs at or above Rust", and that was an
artefact. <code>bench.sh</code> was adding a constant 21 ms to every cell, and a
constant added to every measurement compresses every ratio toward 1 — a 5 ms
program and a 10 ms program read as 26 and 31, which is "about the same" if you
squint. With the timer fixed, the geomean read «geomean_was»× <em>behind</em>.</p>
<p>What closed it afterwards was real work, and the same 21 ms had been
published in two other tables: <strong>a wrong measurement does not stay where
it was made.</strong> It is «geomean»× today, or «geomean_floor»× with the
harness's own floor subtracted from both sides, with five of eight programs at
or above parity. <code>tree</code> at «tree_ratio»× is what the geomean still carries:
a box per node in tree-shaped data. Storing those inline was built, measured at
<em>1.33× slower</em>, and not kept.
<a href="performance.html">Every benchmark row, and the measurement rules each
mistake bought →</a></p>

<h2>What is still open</h2>
<div class="scroll"><table>
<tr><th>Open</th><th>What it would take</th></tr>
<tr><td><b>Tasks refuse every effect</b> — G6's uncolored half</td><td>The task count is met; the goal is not. A task that cannot do I/O is not the thing the goal asks for.</td></tr>
<tr><td><b>Sub-50 ms at a million lines</b> — G3's other half</td><td>A query engine. What exists is a batch compiler with an object cache, re-checking the whole program on every keystroke, and at this repository's size that is fast enough to hide the problem.</td></tr>
<tr><td><b>G11's last 4% and 2%</b></td><td>Priced before building: list repetition and a stepped range are what Python has and Grasm does not on the worst row. Not closable by adding library methods.</td></tr>
<tr><td><b>Linux: the Grasm compiler's command not on Linux yet</b></td><td>v1.1.1 ships the Rust toolchain for Linux, and CI holds it there. The compiler written in Grasm targets arm64 and x86-64 Linux with its own ELF linker, and its five Linux gates run on CI since 30 November 2026 (<a href="status.html">the status page</a> has the lines); its compile and link half still runs on macOS. What it would take: a <code>grasm</code> command written in Grasm that runs on Linux.</td></tr>
<tr><td><b>No remote registry</b></td><td>Path and local-registry dependencies work. Nothing fetches or publishes.</td></tr>
<tr><td><b>G1 and G10 need users</b></td><td>A week to ship a service, and 500 companies. Neither is a number this repository can produce by working harder on it.</td></tr>
</table></div>

<h2>How any of this is kept honest</h2>
<p>All «findings» findings are written down in
<code>ProjectGold/FINDINGS.md</code> — including the ones that were the test
harness's fault, the ones withdrawn as wrong, and the ones caught before they
shipped. Every gate is verified by breaking the thing it guards and confirming
it fails, because a gate nobody has broken is a gate nobody has tested. One of
them had to be: <code>replaytest</code> was matching <strong>0 of 39</strong>
builtins and exiting 0, for weeks, because its pattern expected a struct on one
line. It now asserts its own count.</p>
<p class="note"><strong>The bar for calling this finished</strong> is not on
this page, and no number here moves it: zero known defects, every gate green,
and two consecutive independent review rounds finding nothing new — each
conducted by somebody who has seen only the language pack and not this
repository's history. Those rounds have not run.</p>
""",
)


# ------------------------------------------------------------- performance

PAGES["performance.html"] = (
    "Every benchmark, the ones Grasm loses, and the measurement rules each mistake bought.",
    """
<p class="eyebrow">More</p>
<h1>Where the time goes.</h1>
<p class="lede">Grasm does not beat Rust. The geometric mean over the
microbenchmark suite is <strong>«geomean»×</strong> of it —
«geomean_floor»× with the harness's own floor taken out of both sides
— which clears the 0.95× goal and is not the same as a win, and the
systems suite below loses a benchmark by «etl_ratio»×. Both tables
here are rendered from the files the runs wrote, not copied onto the page.</p>

<h2>The microbenchmark suite</h2>
<p>Eight programs, against Rust, C, Zig and Go. Five are at or above parity:
<code>wordfreq</code> 1.67×, <code>sort</code> 1.12×, <code>sieve</code>
1.03×, <code>fib</code> 1.01× (also ahead of Zig) and
<code>parwords</code> 1.01×. <code>matmul</code> at 0.92× is behind Rust
and ahead of Zig and Go.</p>
<p><code>tree</code> at <strong>«tree_ratio»×</strong> is what the
geomean carries, and the cause is the representation rather than any operation:
a list of value structs is held as a box per node. Rust written <em>the way
Grasm represents it</em> — an <code>Rc</code> per node — runs 2.4×
slower than Grasm, so the gap to idiomatic Rust is the boxes and nothing else.
Storing those nodes inline was built and measured at <em>1.33× slower</em>:
a node's release becomes a runtime call where it was one inlined decrement,
which costs more than the box it removes. The release has to get cheaper
first.</p>
<p class="note">The eighth program, <code>parmap</code>, has no ratio here on
purpose. Parallel rows on this machine swing about ±10% run to run, so a
single number for one would be a number about the machine. A serial proxy is
used instead when a change needs measuring.</p>

<h2>The systems suite</h2>
<p>Five realistic workloads — a chat fan-out, an ECS update loop, a
pointer-heavy graph build and drop, a 1 GiB ETL decode, and a TCP proxy —
against Rust and Go. This is the recorded table:</p>
"""
    + doc_table("benchmarks/systems/RESULTS.md", "| benchmark | metric |")
    + """
<p><strong>Grasm wins memory everywhere</strong> — «chat_mem_ratio»×
on <code>chat</code>, «chat_rss» MB against Rust's
«chat_rss_rust», and <code>dirtyheap</code> now uses less than Rust's
arena while dropping faster than it. It loses <code>etl</code>,
<code>dirtyheap</code>, <code>ecs</code> and <code>chat</code> on time, and the
<code>proxy</code> tail to both.</p>
<p>What is behind each loss, measured rather than guessed. <code>etl</code>:
Grasm makes a value per string field and validates UTF-8 per slice where
Rust's decoder borrows from the line — borrowed string and bytes views are
the next lever, and that row is «etl_grasm_ms» ms against
«etl_rust_ms». <code>dirtyheap</code>: the URL is built as a string and
then copied into the field, where Rust formats it into place.
<code>ecs</code>: the update loop is at parity and the setup loop is behind on
instructions retired. The <code>proxy</code> tail is
<strong>unexplained</strong>, which is the honest state of it — see
below.</p>

<h3>Two published conclusions that a better measurement removed</h3>
<p>The <code>proxy</code> row was first taken as the median of three
<em>sequential</em> runs, and this machine drifts further than that between
them: the same binary, five times in a row, gave 52,157 down to 35,893 requests
a second. Re-run <em>interleaved</em> — grasm, go, rust, grasm, go, rust,
five rounds — two recorded conclusions did not survive:</p>
"""
    + doc_table("benchmarks/systems/RESULTS.md", "40,000 requests each, medians:")
    + """
<p>Throughput is <strong>parity</strong>, not 12% behind Go. <strong>Rust leads
the tail</strong>, where the recorded row had it behind Grasm. What stands is
that Grasm's tail is last — 1.18× Go's and 1.30× Rust's, a real gap
and a much smaller one than the 1.57× that was published.</p>
<p>And the explanation that had been given for that tail is <em>wrong</em>.
<code>proxy/README.md</code> attributed it to connection affinity: a worker
owns the clients it accepted, so a busy worker stalls them while others idle.
That predicts the tail improves as workers are added, and it is disprovable
without building a work-stealing scheduler, because <strong>one worker per
connection is perfect distribution by construction</strong>. 32 workers against
256, for 256 connections: 28.7 ms and 27.1 ms at the p99. No change. So work
stealing would have bought nothing, and the cause is now unknown rather than
known-and-unfixed — which is a worse-sounding and more useful place to
be.</p>

<h2>Compile speed</h2>
<p><strong>«locs_low»–«locs_high»k lines a second</strong>
through parse and typecheck, against a 500k goal, and
<strong>p50 «incr_p50» ms / p95 «incr_p95» ms</strong>
edit-to-diagnostic through <code>grasm lsp</code> on the largest program here.
Four things got it there, all found by measuring: three superlinear defects
(a field chain that was exponential, a method chain that was exponential, a
nested tuple literal that was cubic); memoized inference, added for those
chains and worth <strong>2.2× on ordinary code too</strong>; <em>not</em>
freeing the syntax tree at exit, which was a third of <code>grasm check</code>
walking a tree node by node immediately before the operating system reclaimed
the whole address space in one step; and a non-cryptographic hasher for tables
keyed by byte offsets in a file the compiler is already reading.</p>
<p>The incremental figure is met at this repository's scale and the goal is
written for a million lines. There is no query engine: the server re-checks the
whole program on every change, and at 3,500 lines that is fast enough to hide
the problem.</p>

<h2>Binary size and task scaling</h2>
<p>A hello-world went <strong>«hello_was» KB →
«hello_kb» KB</strong>, and the scheduler went
<strong>«tasks_was» tasks in «tasks_was_s» s →
«tasks» in «tasks_s» s</strong>.
<a href="achieved.html">Both are on the scorecard with what moved them →</a></p>

<h2>How any of this is measured</h2>
<p>Every rule below exists because of a specific mistake, and the mistake is
worth more than the rule.</p>
<div class="scroll"><table>
<tr><th>Rule</th><th>The mistake that bought it</th></tr>
<tr><td><b>Interleave the A and B runs</b></td><td>Sequential runs drift about 2% on this machine. Alternating the two binaries turned a reported 1.036× and 0.982× into 1.010× and 1.001× — both of the original readings were the drift.</td></tr>
<tr><td><b>Refuse to benchmark a busy machine</b></td><td><code>bench.sh</code> stops above a third of the cores being busy. The same build measured 478k LOC/s at load 9 and 571k at load 3; a number without its load is not a number.</td></tr>
<tr><td><b>Price the ceiling before building</b></td><td>Counting instructions overestimated three optimisations by 6–20×. The way to bound a gain is to <em>break</em> the thing — remove the work and measure what is left — not to model it.</td></tr>
<tr><td><b>A profiler's leaves lie about cost</b></td><td>A leaf worth 28% of <code>sample</code>'s samples was worth 1% of the clock, twice. Price a symbol by removing it, not by its share of samples.</td></tr>
<tr><td><b>Static frequency is not cost</b></td><td>Reference counting is 43% of every runtime call the compiler emits — 210,661 call sites to <code>grasm_val_dec</code> across 256 programs — and it does not appear in a profile at all. Those sites are cold. Allocation and thread-local lookups are the real cost, which is the same answer every measurement gives.</td></tr>
<tr><td><b>Subtract the harness</b></td><td>A constant added to every cell compresses every ratio toward 1. A 21 ms one made a losing suite read as parity, and it was published in three places before it was found in one.</td></tr>
<tr><td><b>macOS charges for a new executable</b></td><td>About 450 ms the first time a freshly built binary runs, flat with its size. Reuse the inode or measure that tax instead of the program.</td></tr>
</table></div>
<p class="note"><strong>And a load artefact looks exactly like a defect.</strong>
A native run killed under load exits <code>-9</code> with empty output, which
reads as a mismatch. Seven fuzzer disagreements, two cross-compile failures and
a hung concurrency test were all that, and all passed on re-run. The rule is to
re-run before debugging — which is also why the <code>crosstest</code> figure
on the <a href="achieved.html">scorecard</a> is annotated with the load it was
taken at.</p>
""",
)
