//! Effect-row inference: a syntactic call-graph fixpoint (module-aware).
//!
//! Every function gets an inferred effect row (set of effect names; `io` is
//! the built-in effect of `print`/fs builtins). `with E handled_by …` blocks
//! discharge effect `E` inside them. Declared rows (`/ {io, Clock}`) are
//! upper bounds; `main` and tests must end up with nothing but `io`.

use std::collections::{BTreeSet, HashMap, HashSet};

use grasm_syntax::ast::*;
use grasm_syntax::diag::Diagnostic;
use grasm_syntax::span::Span;

use crate::check::ModuleView;

pub const IO: &str = "io";
pub const UNSAFE: &str = "unsafe";
pub const ASYNC: &str = "async";
/// Network access. A capability of its own rather than part of `io`, because
/// the distinction is the whole point: [T-CAPABILITY]'s headline example is a
/// package that may read a file and may not open a socket, and folding the two
/// together would make that sentence unsayable.
pub const NET: &str = "net";

/// Raw memory ([T-MEM-UNSAFE]).
pub use crate::builtins::MEM;

/// Running another program. Strictly larger than either `io` or `net`: a
/// program that can run `curl` has the network whether or not it declared
/// `net`, and one that can run `rm` has the filesystem. Folding it into `io`
/// would make every capability claim in the language weaker than it reads.
pub use crate::builtins::PROC;

/// The capabilities the runtime discharges at `main` and in tests, and
/// that a row may name with no `effect` declaring them. One list, because it
/// was written out three times, and adding `mem` to two of them would have
/// left the third refusing a `main` that uses raw memory.
pub fn is_capability(e: &str) -> bool {
    matches!(e, IO | ASYNC | UNSAFE | NET | PROC | MEM)
}

// Which builtins perform what is **not written here**: `builtins::row_of` reads it from
// `crate::builtins`, once, with the names — because it used to be written in
// both places and the two disagreed for as long as `bytes` had existed
// (ProjectGold F35). A list that can drift from another list will.

struct Ctx<'a> {
    /// qualified name (`mod::fn`) → decl
    fns: HashMap<String, &'a FnDecl>,
    effect_names: HashSet<String>,
    /// The row an effect operation's declared *result* carries, keyed
    /// `Effect::op`. An operation answering `-> fn(i64) -> i64 / {io}` hands
    /// out a printing function, and nothing recorded that: the row travelled
    /// with the value everywhere else and stopped at the one place a handler
    /// hands one over.
    op_rows: HashMap<String, BTreeSet<String>>,
    /// What the type checker worked out, keyed by whole span. Authoritative
    /// wherever it has an entry.
    value_rows: crate::check::SpanMap<BTreeSet<String>>,
    /// The row of the function a call reaches, for calls whose callee is not
    /// an expression of its own. Keyed by the call's whole span.
    callee_rows: crate::check::SpanMap<BTreeSet<String>>,
    /// The function a method call reaches through an `impl` or an actor, by
    /// the call's whole span. A name and not a row: that function's row is
    /// itself the fixpoint's to find.
    impl_callees: crate::check::SpanMap<String>,
    /// Operation result types, held until the alias and type-row tables that
    /// resolve them are built.
    pending_op_rets: Vec<(String, TypeExpr)>,
    /// `module::name` for every declared C function.
    ///
    /// What a C function does is unknowable, so calling one performs `io`.
    /// Without that an `extern` call escaped both the capability ceiling and
    /// [T-PAR-MAP-PURE] — `par_map` accepted a function calling `getpid`, and
    /// returned different answers on different elements.
    externs: HashSet<String>,
    rows: HashMap<String, BTreeSet<String>>,
    /// module → (alias → target module)
    imports: HashMap<String, HashMap<String, String>>,
    /// field name → the union of every effect row written on a function-typed
    /// field of that name, anywhere in the program.
    ///
    /// [T-FN-TYPE-ROW-CARRIED] says a function type carries its row wherever
    /// it goes. Storing one into a field was checked; calling it back *out*
    /// was not, and inference is syntactic, so it has no type to read the row
    /// off `b.f(x)`. The declaration is where the row is written, so that is
    /// where it is harvested. Two structs with a same-named function field
    /// contribute to each other, which over-approximates — the safe direction,
    /// since under-approximating is what let a `/ {}` function print.
    field_rows: HashMap<String, BTreeSet<String>>,
    /// Every row written on a function type that is *not* a struct field: a
    /// list element, a map value, a tuple component, a generic argument. There
    /// is no name to key those on, so calling through an index or any other
    /// computed callee contributes all of them.
    elem_rows: BTreeSet<String>,
    /// `type Cb = fn(i64) -> i64 / {io}` — an alias is not a new type, and
    /// the two are interchangeable everywhere ([T-TYPE-ALIAS]). This pass
    /// reads written syntax rather than resolved types, so a row written
    /// behind a name was not there: `f: Cb` seeded an *empty* declared row,
    /// which then shadowed every fallback, and one `type` line laundered
    /// `io` past a `/ {}` row, `par_map`'s purity proof and a package's
    /// `capabilities = []`.
    type_aliases: HashMap<String, TypeExpr>,
    /// effect name → what any handler for it, written anywhere in the
    /// program, performs.
    ///
    /// [E-HANDLER-OWN-ROW] says a handler's own effects are counted where it
    /// is *installed*. They were counted where it was *constructed*, which is
    /// the same place only when the handler is written at the `with`. The
    /// moment one crossed a function boundary its effects disappeared:
    /// `fn run(h: LogHandler) / {}` installed a printing handler and the
    /// declared-empty row held. Since the handler type says nothing about
    /// what its operations do, installing one that was built elsewhere
    /// charges what *any* handler for that effect does — over-approximate,
    /// and the safe direction.
    /// What each handler literal performs, by (effect, the module it is
    /// *written in*).
    ///
    /// Installing a handler that arrived from elsewhere charges what a handler
    /// for that effect does ([E-HANDLER-OWN-ROW]) — but charging every handler
    /// in the program made a library's row a function of its *consumer's*
    /// code. A `capabilities = []` library that installs a handler its
    /// consumer passes in was charged the consumer's `io` and failed to build
    /// for a `print` written entirely in the consumer, with the help text
    /// telling the library's author to widen a manifest that had nothing wrong
    /// with it. Authority flows from whoever wrote the handler, and it is
    /// charged there.
    handler_rows: HashMap<(String, String), BTreeSet<String>>,
    /// Module names that are dependency packages, so "the same package" can be
    /// decided the way [T-CAPABILITY] counts it.
    packages: BTreeSet<String>,
    /// Every effect row reachable from a declared type's own body, by type
    /// name.
    ///
    /// A written type is read for the rows inside it, and a *name* stood for
    /// nothing: `type V = | Hold(f: fn(i64) -> i64 / {io})` as a parameter
    /// contributed no row, so a `match` payload bound from it called a
    /// printing function inside a `/ {}` body, on `par_map`'s workers, and in
    /// a package declaring `capabilities = []`.
    type_rows: HashMap<String, BTreeSet<String>>,
}

impl Ctx<'_> {
    fn resolve_call(&self, current: &str, name: &str) -> Option<String> {
        let qual = format!("{current}::{name}");
        if self.fns.contains_key(&qual) {
            Some(qual)
        } else {
            None
        }
    }

    fn resolve_qualified(&self, current: &str, alias: &str, name: &str) -> Option<String> {
        let target = self.imports.get(current)?.get(alias)?;
        let qual = format!("{target}::{name}");
        if self.fns.contains_key(&qual) {
            Some(qual)
        } else {
            None
        }
    }
}

/// Single-module compatibility wrapper.
pub fn check_effects(module: &Module) -> Vec<Diagnostic> {
    let files = vec![ModuleView {
        name: "main".to_string(),
        module,
        imports: HashMap::new(),
    }];
    check_effects_multi(&files)
}

/// The union of every effect performed by a program's functions, ignoring
/// declared rows. Used by the package manager to check a dependency against
/// its manifest's capability ceiling.
/// Every effect name a program declares, plus the built-in rows.
///
/// A package manifest names capabilities as plain strings, so this is what
/// makes them checkable: a ceiling that mentions an effect nobody declared is
/// a typo or a fiction, and either way the manifest is claiming something the
/// code cannot mean.
pub fn effect_vocabulary(program: &crate::loader::Program) -> BTreeSet<String> {
    let mut names: BTreeSet<String> = [
        IO.to_string(),
        ASYNC.to_string(),
        NET.to_string(),
        PROC.to_string(),
        UNSAFE.to_string(),
        MEM.to_string(),
    ]
    .into();
    for file in &program.files {
        for decl in &file.module.decls {
            if let Decl::Effect(e) = decl {
                names.insert(e.name.name.clone());
            }
        }
    }
    names
}

/// What each *package* in a program performs, by the prefix its modules carry
/// (the entry package answers to `""`).
///
/// A package's ceiling is otherwise computed from that package alone, and a
/// library that installs a handler it did not construct performs nothing on
/// its own: `pub fn run(h: LogHandler) { with Log handled_by h { … } }` in a
/// `capabilities = []` package printed through a handler the consumer passed
/// it, and every command reported the library as performing nothing. In a
/// whole program the handler exists, so this is what the consumer's build
/// holds each dependency to ([E-HANDLER-OWN-ROW]).
pub fn effects_by_package(
    program: &crate::loader::Program,
) -> std::collections::BTreeMap<String, BTreeSet<String>> {
    let views: Vec<ModuleView> = program
        .files
        .iter()
        .map(|f| ModuleView {
            name: f.name.clone(),
            module: &f.module,
            imports: f.imports.clone(),
        })
        .collect();
    let mut ctx = build_ctx_in(&views, &program.deps.iter().cloned().collect());
    // The rows the checker worked out. Without them this path is back to
    // guessing where a function value came from, and a `capabilities = []`
    // library taking a `[fn(i64) -> i64 / {io, unsafe}]` and calling one
    // element was certified as performing nothing.
    let (value_rows, callee_rows, impl_callees) = crate::check::value_tables(program);
    ctx.value_rows = value_rows;
    ctx.callee_rows = callee_rows;
    ctx.impl_callees = impl_callees;
    solve_rows(&mut ctx);
    let mut out: std::collections::BTreeMap<String, BTreeSet<String>> =
        std::collections::BTreeMap::new();
    // Which package owns each module, worked out once per module rather than
    // once per row. Scanning every dependency for every row — and building a
    // `"{d}."` string to test each one — was quadratic in the size of the
    // graph: five hundred packages spent most of `grasm check` here.
    let mut owner_of: HashMap<&str, String> = HashMap::new();
    for (key, row) in &ctx.rows {
        let Some((module, name)) = key.rsplit_once("::") else {
            continue;
        };
        // Only what *escapes* the package, as `effects_of_program` counts it:
        // a `pub` row a consumer has to handle, or the entry point. A private
        // helper's effect that the package handles three lines later is not a
        // capability, and charging it demanded one named after an internal
        // effect nobody outside can see.
        let escapes = ctx.fns[key].is_pub || name == "main";
        if !escapes {
            continue;
        }
        // The package a module belongs to is the longest declared prefix.
        let owner = owner_of.entry(module).or_insert_with(|| {
            program
                .deps
                .iter()
                .filter(|d| is_prefix_module(module, d))
                .max_by_key(|d| d.len())
                .cloned()
                .unwrap_or_default()
        });
        out.entry(owner.clone())
            .or_default()
            .extend(row.iter().cloned());
    }
    out
}

/// Whether `module` is `pkg` itself or a module inside it.
///
/// Written without building the `"{pkg}."` string it compares against: that
/// allocation ran once per (row, dependency) pair.
fn is_prefix_module(module: &str, pkg: &str) -> bool {
    module == pkg
        || (module.len() > pkg.len()
            && module.as_bytes()[pkg.len()] == b'.'
            && module.starts_with(pkg))
}

pub fn effects_of_program(program: &crate::loader::Program) -> BTreeSet<String> {
    let views: Vec<ModuleView> = program
        .files
        .iter()
        .map(|f| ModuleView {
            name: f.name.clone(),
            module: &f.module,
            imports: f.imports.clone(),
        })
        .collect();
    let mut ctx = Ctx {
        fns: HashMap::new(),
        effect_names: HashSet::new(),
        op_rows: HashMap::new(),
        value_rows: Default::default(),
        callee_rows: Default::default(),
        impl_callees: Default::default(),
        pending_op_rets: Vec::new(),
        externs: HashSet::new(),
        rows: HashMap::new(),
        imports: HashMap::new(),
        field_rows: HashMap::new(),
        elem_rows: BTreeSet::new(),
        type_aliases: HashMap::new(),
        handler_rows: HashMap::new(),
        packages: program.deps.iter().cloned().collect(),
        type_rows: HashMap::new(),
    };
    for f in &views {
        ctx.imports.insert(f.name.clone(), f.imports.clone());
        for d in &f.module.decls {
            match d {
                Decl::Fn(fd) => {
                    ctx.fns.insert(format!("{}::{}", f.name, fd.name.name), fd);
                }
                Decl::Effect(e) => {
                    ctx.effect_names.insert(e.name.name.clone());
                    for op in &e.ops {
                        if let Some(ret) = &op.ret {
                            ctx.pending_op_rets
                                .push((format!("{}::{}", e.name.name, op.name.name), ret.clone()));
                        }
                    }
                }
                Decl::Extern(x) => {
                    ctx.externs.insert(format!("{}::{}", f.name, x.name.name));
                }
                _ => {}
            }
        }
    }
    for f in &views {
        collect_type_aliases(f.module, &mut ctx.type_aliases);
    }
    ctx.type_rows = collect_type_rows(&views, &ctx.type_aliases);
    settle_op_rows(&mut ctx);
    for f in &views {
        harvest_module(
            f.module,
            &ctx.type_aliases,
            &mut ctx.field_rows,
            &mut ctx.elem_rows,
        );
    }
    // As in `effects_by_package`: the rows the checker worked out, so a call
    // through a value this pass cannot see the origin of is still charged.
    let (value_rows, callee_rows, impl_callees) = crate::check::value_tables(program);
    ctx.value_rows = value_rows;
    ctx.callee_rows = callee_rows;
    ctx.impl_callees = impl_callees;
    ctx.rows = ctx
        .fns
        .keys()
        .map(|k| (k.clone(), BTreeSet::new()))
        .collect();
    loop {
        let mut changed = false;
        let keys: Vec<String> = ctx.fns.keys().cloned().collect();
        for key in keys {
            let f = ctx.fns[&key];
            let current = key
                .rsplit_once("::")
                .map(|(m, _)| m)
                .unwrap_or("main")
                .to_string();
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            seed_params(&f.params, &mut fnb);
            collect_fn_bindings(&f.body, &ctx, &current, &mut fnb);
            walk_block(&f.body, &current, &mut active, &ctx, &fnb, &mut row);
            let entry = ctx.rows.get_mut(&key).unwrap();
            if &row != entry {
                *entry = row;
                changed = true;
            }
        }
        if !changed {
            break;
        }
    }
    // What the package needs from *outside* itself: the entry point's row,
    // which is what running it takes from the environment, and every `pub`
    // item's row, which is what a consumer has to supply. A private function's
    // effects are not skipped — rows are transitive, so they already appear in
    // whatever calls it — but they stop counting once something in between
    // *handles* them, which is the point.
    //
    // The union over every function counted a handled effect anyway. A package
    // that declared `effect Cfg`, performed it in a private helper, handled it
    // three lines later in `main` and never let it out of its own source
    // failed to build against `capabilities = ["io"]`, demanding a capability
    // named `Cfg`. The only way through was to publish an internal name in the
    // manifest. An effect that never escapes is not a capability; one that
    // does — `pub fn grab(u) -> str / {Network}` — still is.
    let entry_module = program
        .files
        .first()
        .map(|f| f.name.as_str())
        .unwrap_or("main");
    // A dependency's modules are loaded into the same program, and its
    // ceiling is its own business. Counting its `pub` rows here charged this
    // package for effects it never names: an app whose `main` calls one pure
    // function from a library was charged for a *different* `pub` function in
    // that library it does not use, at a source location it cannot fix. What
    // the consumer actually calls still counts — rows are transitive, so it
    // is already in the row of whatever calls it.
    let foreign = |module: &str| {
        program
            .deps
            .iter()
            .any(|d| module == d || module.starts_with(&format!("{d}.")))
    };
    let mut all = BTreeSet::new();
    for (key, row) in &ctx.rows {
        let Some((module, name)) = key.rsplit_once("::") else {
            continue;
        };
        if foreign(module) {
            continue;
        }
        let escapes = ctx.fns[key].is_pub || (module == entry_module && name == "main");
        if escapes || ctx.fns[key].is_export {
            all.extend(row.iter().cloned());
        }
        // C may call an export with anything, from anywhere, any number of
        // times: declaring one is Tier 3, whatever its body does ([T-EXPORT]).
        if ctx.fns[key].is_export {
            all.insert(UNSAFE.to_string());
        }
    }
    // Doc examples count, for the same reason and more sharply. `grasm test`
    // runs the examples of every imported module, so a dependency's `///`
    // block executes in the consumer's process — and unlike a test body it is
    // *documentation*, which nobody reads as code that runs. A
    // `capabilities = []` package could put `write_file` and
    // `unsafe { getpid() }` in one and `grasm deps` reported `performs []`,
    // manifest and lockfile agreeing that it did nothing.
    //
    // An example is parsed here on its own, so nothing the checker found
    // belongs to its places. One that needs a type to say what it calls -- a
    // method, a field, a value -- is checked as the program `grasm test` makes
    // of it, unless that program is refused, which never runs.
    let names = names_called_by_type(program);
    let tables = (
        std::mem::take(&mut ctx.value_rows),
        std::mem::take(&mut ctx.callee_rows),
        std::mem::take(&mut ctx.impl_callees),
    );
    for ex in crate::docs::examples(program) {
        let module = ex.owner.rsplit_once("::").map(|(m, _)| m).unwrap_or("main");
        let module = module.split(" #").next().unwrap_or(module).to_string();
        // A dependency's examples are the dependency's, exactly as its
        // functions, tests and benchmarks are — every other loop here says so
        // and this one did not, so a consumer that performs nothing at all was
        // charged for a `print` in a `///` block in someone else's package.
        // The diagnostic carried no location, so its author had no pointer to
        // a file they did not write.
        if foreign(&module) {
            continue;
        }
        let wrapped = format!("fn __doc_example() {{\n{}\n}}\n", ex.source);
        let parsed = grasm_syntax::parse(&wrapped);
        if !parsed.diagnostics.is_empty() {
            continue;
        }
        for d in &parsed.module.decls {
            let Decl::Fn(f) = d else { continue };
            if calls_by_type(&ex.source, f, &module, &names, &ctx) {
                if let Some(row) = example_row(program, &ex) {
                    all.extend(row);
                    continue;
                }
            }
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            collect_fn_bindings(&f.body, &ctx, &module, &mut fnb);
            walk_block(&f.body, &module, &mut active, &ctx, &fnb, &mut row);
            all.extend(row);
        }
    }
    (ctx.value_rows, ctx.callee_rows, ctx.impl_callees) = tables;

    // Tests and benchmarks count. They are not part of the package's
    // interface, and a reader reasonably expects the ceiling to be about what
    // *escapes* — but `grasm test` runs the tests of every imported module,
    // including a dependency's, so a test body really does execute in a
    // consumer's process. A `capabilities = []` package that printed from a
    // test would print in someone else's test run.
    //
    // The cost is real: such a package cannot `print` from a test at all,
    // which is the one place a careful library most wants to. That is a
    // restriction to lift by making the ceiling distinguish "runs when a
    // consumer builds" from "runs when a consumer tests", not by dropping the
    // check.
    for f in &views {
        if foreign(&f.name) {
            continue;
        }
        for d in &f.module.decls {
            let body = match d {
                Decl::Test(t) => &t.body,
                Decl::Bench(b) => &b.body,
                _ => continue,
            };
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            collect_fn_bindings(body, &ctx, &f.name, &mut fnb);
            walk_block(body, &f.name, &mut active, &ctx, &fnb, &mut row);
            all.extend(row);
        }
    }
    all
}

/// The names a `.name` may reach only through its receiver's type: a method
/// of an `impl` or an actor, and a field.
fn names_called_by_type(program: &crate::loader::Program) -> BTreeSet<&str> {
    let mut names = BTreeSet::new();
    for d in program.files.iter().flat_map(|f| &f.module.decls) {
        match d {
            Decl::Impl(im) => names.extend(im.methods.iter().map(|(n, _)| n.name.as_str())),
            Decl::Type(t) => {
                if let TypeBody::Struct(fields) = &t.body {
                    names.extend(fields.iter().map(|f| f.name.name.as_str()));
                }
            }
            _ => {}
        }
    }
    names
}

/// Whether an example may call something only its type can name.
fn calls_by_type(
    source: &str,
    parsed: &FnDecl,
    module: &str,
    names: &BTreeSet<&str>,
    ctx: &Ctx,
) -> bool {
    // An element called where it is read, and a call's answer.
    if source.contains("](") || source.contains(")(") {
        return true;
    }
    if source.split('.').skip(1).any(|rest| {
        let end = rest
            .find(|c: char| !(c.is_alphanumeric() || c == '_'))
            .unwrap_or(rest.len());
        names.contains(&rest[..end])
    }) {
        return true;
    }
    let mut calls = Vec::new();
    collect_calls_block(&parsed.body, &mut calls);
    calls.iter().any(|(name, _, _)| {
        !name.contains('.')
            && !name.starts_with(char::is_uppercase)
            && !crate::check::BUILTIN_FREE_FNS.contains(&name.as_str())
            && ctx.resolve_call(module, name).is_none()
            && !ctx.externs.contains(&format!("{module}::{name}"))
    })
}

/// What a doc example performs, as the program `grasm test` runs it in; none
/// if that program is refused.
fn example_row(
    program: &crate::loader::Program,
    ex: &crate::docs::Example,
) -> Option<BTreeSet<String>> {
    let made = crate::docs::example_program(program, ex);
    if !made.diagnostics.is_empty() {
        return None;
    }
    let found = crate::check::check_program(&made);
    if !found.diagnostics.is_empty() {
        return None;
    }
    let views: Vec<ModuleView> = made
        .files
        .iter()
        .map(|f| ModuleView {
            name: f.name.clone(),
            module: &f.module,
            imports: f.imports.clone(),
        })
        .collect();
    let Solved(ctx) = solve(
        &views,
        &made.deps.iter().cloned().collect(),
        &found.value_rows,
        &found.callee_rows,
        &found.impl_callees,
    );
    let name = ex.owner.replace('"', "'");
    let mut row = BTreeSet::new();
    for f in views.iter().filter(|f| f.name == "main") {
        for d in &f.module.decls {
            let Decl::Test(t) = d else { continue };
            if t.name != name {
                continue;
            }
            let mut fnb = FnBindings::default();
            collect_fn_bindings(&t.body, &ctx, &f.name, &mut fnb);
            walk_block(&t.body, &f.name, &mut Vec::new(), &ctx, &fnb, &mut row);
        }
    }
    Some(row)
}

/// Does this expression take a reference anywhere inside it?
fn makes_ref(e: &Expr) -> bool {
    let mut found = false;
    let mut idents = Vec::new();
    collect_calls_expr(e, &mut idents);
    for (name, _, _) in &idents {
        if *name == "ref" {
            found = true;
        }
    }
    found
}

/// The shared context both effect passes work from.
fn build_ctx<'a>(files: &'a [ModuleView<'a>]) -> Ctx<'a> {
    build_ctx_in(files, &BTreeSet::new())
}

/// `build_ctx`, told which module names are dependency packages.
///
/// Only the capability pass needs this: it decides where a handler's effects
/// are charged, and a handler written by a consumer runs on the consumer's
/// authority.
fn build_ctx_in<'a>(files: &'a [ModuleView<'a>], packages: &BTreeSet<String>) -> Ctx<'a> {
    let mut ctx = Ctx {
        fns: HashMap::new(),
        effect_names: HashSet::new(),
        op_rows: HashMap::new(),
        value_rows: Default::default(),
        callee_rows: Default::default(),
        impl_callees: Default::default(),
        pending_op_rets: Vec::new(),
        externs: HashSet::new(),
        rows: HashMap::new(),
        imports: HashMap::new(),
        field_rows: HashMap::new(),
        elem_rows: BTreeSet::new(),
        type_aliases: HashMap::new(),
        handler_rows: HashMap::new(),
        packages: packages.clone(),
        type_rows: HashMap::new(),
    };
    for f in files {
        ctx.imports.insert(f.name.clone(), f.imports.clone());
        for d in &f.module.decls {
            match d {
                Decl::Fn(fd) => {
                    ctx.fns.insert(format!("{}::{}", f.name, fd.name.name), fd);
                }
                Decl::Effect(e) => {
                    ctx.effect_names.insert(e.name.name.clone());
                    for op in &e.ops {
                        if let Some(ret) = &op.ret {
                            ctx.pending_op_rets
                                .push((format!("{}::{}", e.name.name, op.name.name), ret.clone()));
                        }
                    }
                }
                Decl::Extern(x) => {
                    ctx.externs.insert(format!("{}::{}", f.name, x.name.name));
                }
                _ => {}
            }
        }
    }
    for f in files {
        collect_type_aliases(f.module, &mut ctx.type_aliases);
    }
    ctx.type_rows = collect_type_rows(files, &ctx.type_aliases);
    settle_op_rows(&mut ctx);
    for f in files {
        harvest_module(
            f.module,
            &ctx.type_aliases,
            &mut ctx.field_rows,
            &mut ctx.elem_rows,
        );
    }
    ctx.rows = ctx
        .fns
        .keys()
        .map(|k| (k.clone(), BTreeSet::new()))
        .collect();
    ctx
}

/// Runs the row fixpoint to completion.
fn solve_rows(ctx: &mut Ctx) {
    // Two interlocking fixpoints: a function's row depends on what the
    // handlers it installs do, and a handler's operations are code whose row
    // depends on the functions it calls. The outer loop runs until neither
    // moves.
    loop {
        solve_fn_rows(ctx);
        let found = compute_handler_rows(ctx);
        if found == ctx.handler_rows {
            break;
        }
        ctx.handler_rows = found;
        for v in ctx.rows.values_mut() {
            v.clear();
        }
    }
}

/// What every handler literal in the program performs, keyed by its effect.
impl Ctx<'_> {
    /// Which package a module belongs to: the longest declared prefix, the
    /// same way `effects_by_package` counts it. The entry package's own
    /// modules answer with the empty string.
    fn package_of(&self, module: &str) -> String {
        self.packages
            .iter()
            .filter(|d| is_prefix_module(module, d))
            .max_by_key(|d| d.len())
            .cloned()
            .unwrap_or_default()
    }
}

fn compute_handler_rows(ctx: &Ctx) -> HashMap<(String, String), BTreeSet<String>> {
    let mut out: HashMap<(String, String), BTreeSet<String>> = HashMap::new();
    let keys: Vec<String> = ctx.fns.keys().cloned().collect();
    for key in keys {
        let f = ctx.fns[&key];
        let current = key
            .rsplit_once("::")
            .map(|(m, _)| m)
            .unwrap_or("main")
            .to_string();
        let mut lits: Vec<&Expr> = Vec::new();
        collect_handler_lits_block(&f.body, &mut lits);
        for lit in lits {
            let Expr::StructLit { name, .. } = lit else {
                continue;
            };
            let tname = name.segments.last().unwrap().name.clone();
            let Some(effect) = tname.strip_suffix("Handler") else {
                continue;
            };
            if !ctx.effect_names.contains(effect) {
                continue;
            }
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            seed_params(&f.params, &mut fnb);
            collect_fn_bindings(&f.body, ctx, &current, &mut fnb);
            walk_expr(lit, &current, &mut active, ctx, &fnb, &mut row);
            out.entry((effect.to_string(), current.clone()))
                .or_default()
                .extend(row);
        }
    }
    out
}

/// Every `EHandler{ … }` literal reachable from a block.
fn collect_handler_lits_block<'e>(b: &'e Block, out: &mut Vec<&'e Expr>) {
    for st in &b.stmts {
        match st {
            Stmt::Let { init, .. } => collect_handler_lits(init, out),
            Stmt::Assign { value, .. } => collect_handler_lits(value, out),
            Stmt::Return(Some(e), _) | Stmt::Expr(e) => collect_handler_lits(e, out),
            Stmt::While { cond, body, .. } => {
                collect_handler_lits(cond, out);
                collect_handler_lits_block(body, out);
            }
            Stmt::For { iter, body, .. } => {
                collect_handler_lits(iter, out);
                collect_handler_lits_block(body, out);
            }
            Stmt::With { handler, body, .. } => {
                collect_handler_lits(handler, out);
                collect_handler_lits_block(body, out);
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                collect_handler_lits_block(body, out)
            }
            _ => {}
        }
    }
}

fn collect_handler_lits<'e>(e: &'e Expr, out: &mut Vec<&'e Expr>) {
    match e {
        Expr::StructLit { fields, base, .. } => {
            out.push(e);
            if let Some(b) = base {
                collect_handler_lits(b, out);
            }
            for (_, v) in fields {
                collect_handler_lits(v, out);
            }
        }
        Expr::Call { callee, args, .. } => {
            collect_handler_lits(callee, out);
            for a in args {
                collect_handler_lits(a, out);
            }
        }
        Expr::MethodCall { recv, args, .. } => {
            collect_handler_lits(recv, out);
            for a in args {
                collect_handler_lits(a, out);
            }
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                collect_handler_lits(i, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                collect_handler_lits(k, out);
                collect_handler_lits(v, out);
            }
        }
        Expr::Binary { lhs, rhs, .. } => {
            collect_handler_lits(lhs, out);
            collect_handler_lits(rhs, out);
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => collect_handler_lits(expr, out),
        Expr::Field { recv, .. } => collect_handler_lits(recv, out),
        Expr::Index { recv, index, .. } => {
            collect_handler_lits(recv, out);
            collect_handler_lits(index, out);
        }
        Expr::Closure { body, .. } => collect_handler_lits(body, out),
        Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) => collect_handler_lits_block(b, out),
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            collect_handler_lits(cond, out);
            collect_handler_lits_block(then_block, out);
            match else_branch.as_deref() {
                Some(ElseBranch::Else(b)) => collect_handler_lits_block(b, out),
                Some(ElseBranch::ElseIf(inner)) => collect_handler_lits(inner, out),
                None => {}
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            collect_handler_lits(scrutinee, out);
            for a in arms {
                collect_handler_lits(&a.body, out);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(i) = p {
                    collect_handler_lits(i, out);
                }
            }
        }
        _ => {}
    }
}

fn solve_fn_rows(ctx: &mut Ctx) {
    loop {
        let mut changed = false;
        let keys: Vec<String> = ctx.fns.keys().cloned().collect();
        for key in keys {
            let f = ctx.fns[&key];
            let current = key
                .rsplit_once("::")
                .map(|(m, _)| m)
                .unwrap_or("main")
                .to_string();
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            seed_params(&f.params, &mut fnb);
            collect_fn_bindings(&f.body, ctx, &current, &mut fnb);
            walk_block(&f.body, &current, &mut active, ctx, &fnb, &mut row);
            let entry = ctx.rows.get_mut(&key).unwrap();
            if &row != entry {
                *entry = row;
                changed = true;
            }
        }
        if !changed {
            break;
        }
    }
}

/// Every function's inferred effect row, keyed `module::name`.
///
/// The checker needs this *before* it types anything, because a function's row
/// is part of its type: `fn(i64) -> i64` and `fn(i64) -> i64 / {io}` are
/// different types, and without the rows there is nothing to compare
/// ([T-FN-TYPE-ROW]). It is the same fixpoint `check_effects_multi` runs, with
/// no diagnostics — those stay in one place, reported once.
pub fn rows_of_modules(files: &[ModuleView]) -> HashMap<String, BTreeSet<String>> {
    rows_and_closures(files).0
}

/// The row of every function, by qualified name, and of every closure
/// literal, by where it starts.
pub type Rows = (
    HashMap<String, BTreeSet<String>>,
    HashMap<u32, BTreeSet<String>>,
);

/// Function rows, and the row of every closure *literal* in the program.
///
/// A closure's row is part of its type just as a named function's is
/// ([T-FN-TYPE-ROW]), and the checker needs it to compare against the type a
/// closure is being stored into. Without it, `Box{ f: |n| noisy(n) }` went
/// into a `fn(i64) -> i64` — a written *empty* row — and everything
/// downstream believed the field performed nothing: a `/ {}` function
/// printed, `par_map`'s purity proof passed, a C function reached libc, and a
/// closure carrying a handled effect left its `with` block inside a list.
/// A named function was checked on every route; only closures leaked.
pub fn rows_and_closures(
    files: &[ModuleView],
) -> Rows {
    let mut ctx = build_ctx(files);
    solve_rows(&mut ctx);
    let closures = compute_closure_rows(&ctx);
    (ctx.rows, closures)
}

/// The row of every closure literal, keyed by its span.
fn compute_closure_rows(ctx: &Ctx) -> HashMap<u32, BTreeSet<String>> {
    let mut out = HashMap::new();
    let keys: Vec<String> = ctx.fns.keys().cloned().collect();
    for key in keys {
        let f = ctx.fns[&key];
        let current = key
            .rsplit_once("::")
            .map(|(m, _)| m)
            .unwrap_or("main")
            .to_string();
        let mut lits: Vec<&Expr> = Vec::new();
        collect_closure_lits_inner(&f.body, &mut lits);
        for lit in lits {
            let Expr::Closure { body, span, .. } = lit else {
                continue;
            };
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let mut fnb = FnBindings::default();
            seed_params(&f.params, &mut fnb);
            collect_fn_bindings(&f.body, ctx, &current, &mut fnb);
            walk_expr(body, &current, &mut active, ctx, &fnb, &mut row);
            out.insert(span.start, row);
        }
    }
    out
}

/// Every closure literal reachable from a block.
fn collect_closure_lits_inner<'e>(b: &'e Block, out: &mut Vec<&'e Expr>) {
    for st in &b.stmts {
        match st {
            Stmt::Let { init, .. } => collect_closure_lits(init, out),
            Stmt::Assign { value, target, .. } => {
                collect_closure_lits(value, out);
                collect_closure_lits(target, out);
            }
            Stmt::Return(Some(e), _) | Stmt::Expr(e) => collect_closure_lits(e, out),
            Stmt::While { cond, body, .. } => {
                collect_closure_lits(cond, out);
                collect_closure_lits_inner(body, out);
            }
            Stmt::For { iter, body, .. } => {
                collect_closure_lits(iter, out);
                collect_closure_lits_inner(body, out);
            }
            Stmt::With { handler, body, .. } => {
                collect_closure_lits(handler, out);
                collect_closure_lits_inner(body, out);
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                collect_closure_lits_inner(body, out)
            }
            _ => {}
        }
    }
}

fn collect_closure_lits<'e>(e: &'e Expr, out: &mut Vec<&'e Expr>) {
    match e {
        Expr::Closure { body, .. } => {
            out.push(e);
            collect_closure_lits(body, out);
        }
        Expr::StructLit { fields, base, .. } => {
            if let Some(b) = base {
                collect_closure_lits(b, out);
            }
            for (_, v) in fields {
                collect_closure_lits(v, out);
            }
        }
        Expr::Call { callee, args, .. } => {
            collect_closure_lits(callee, out);
            for a in args {
                collect_closure_lits(a, out);
            }
        }
        Expr::MethodCall { recv, args, .. } => {
            collect_closure_lits(recv, out);
            for a in args {
                collect_closure_lits(a, out);
            }
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                collect_closure_lits(i, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                collect_closure_lits(k, out);
                collect_closure_lits(v, out);
            }
        }
        Expr::Binary { lhs, rhs, .. } => {
            collect_closure_lits(lhs, out);
            collect_closure_lits(rhs, out);
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => collect_closure_lits(expr, out),
        Expr::Field { recv, .. } => collect_closure_lits(recv, out),
        Expr::Index { recv, index, .. } => {
            collect_closure_lits(recv, out);
            collect_closure_lits(index, out);
        }
        Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) => collect_closure_lits_inner(b, out),
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            collect_closure_lits(cond, out);
            collect_closure_lits_inner(then_block, out);
            match else_branch.as_deref() {
                Some(ElseBranch::Else(b)) => collect_closure_lits_inner(b, out),
                Some(ElseBranch::ElseIf(inner)) => collect_closure_lits(inner, out),
                None => {}
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            collect_closure_lits(scrutinee, out);
            for a in arms {
                collect_closure_lits(&a.body, out);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(i) = p {
                    collect_closure_lits(i, out);
                }
            }
        }
        _ => {}
    }
}

pub fn check_effects_multi(files: &[ModuleView]) -> Vec<Diagnostic> {
    check_effects_multi_in(files, &BTreeSet::new())
}

/// `check_effects_multi`, told which module names are dependency packages, so
/// a handler written by a consumer is charged to the consumer.
pub fn check_effects_multi_in(
    files: &[ModuleView],
    packages: &BTreeSet<String>,
) -> Vec<Diagnostic> {
    report(
        files,
        &solve(
            files,
            packages,
            &Default::default(),
            &Default::default(),
            &Default::default(),
        ),
    )
}

/// As above, given the rows the *type checker* worked out for every
/// function-valued expression.
///
/// The checker already carries a function's own row in its type and
/// propagates it through every carrier by unification. This pass used to
/// derive the same fact a second time, syntactically, by guessing which
/// binder a value came out of — and that guess is where nearly every defect
/// of the last two weeks lived. Where the table has an answer it is *the*
/// answer; the syntactic path remains only for what the checker could not
/// type.
pub fn solve<'a>(
    files: &'a [ModuleView<'a>],
    packages: &BTreeSet<String>,
    value_rows: &crate::check::SpanMap<BTreeSet<String>>,
    callee_rows: &crate::check::SpanMap<BTreeSet<String>>,
    impl_callees: &crate::check::SpanMap<String>,
) -> Solved<'a> {
    let mut ctx = build_ctx_in(files, packages);
    ctx.value_rows = value_rows.clone();
    ctx.callee_rows = callee_rows.clone();
    ctx.impl_callees = impl_callees.clone();
    solve_rows(&mut ctx);
    Solved(ctx)
}

/// The program's rows, found with what the checker knows.
pub struct Solved<'a>(Ctx<'a>);

impl Solved<'_> {
    /// Adds to `rows`, which the types were made from, every effect found
    /// since. Whether there was one: a type that lacks an effect lets the
    /// function go where it may not.
    pub fn adds_to(&self, rows: &mut Rows) -> bool {
        let mut grew = false;
        for (key, row) in &self.0.rows {
            let had = rows.0.entry(key.clone()).or_default();
            for e in row {
                grew |= had.insert(e.clone());
            }
        }
        for (at, row) in compute_closure_rows(&self.0) {
            let had = rows.1.entry(at).or_default();
            for e in row {
                grew |= had.insert(e);
            }
        }
        grew
    }
}

/// What the rows refuse.
pub fn report(files: &[ModuleView], solved: &Solved) -> Vec<Diagnostic> {
    let ctx = &solved.0;

    let mut diags = Vec::new();

    // A module-level constant is evaluated wherever its name is used, so an
    // initializer with effects would run once per use — which is not what
    // anybody writing `let WIDTH = ...` means, and makes the number of times
    // an effect happens a property of how often a name is mentioned.
    for f in files {
        let current = f.name.clone();
        for d in &f.module.decls {
            let Decl::Const(c) = d else { continue };
            // Taking a reference in a constant has the same problem an effect
            // does, for the same reason: a constant is evaluated at every
            // mention, so each mention allocates a *different* slot. `ROOT`
            // printed as two different references on one line, `release(ROOT)`
            // released a slot nothing else would ever name, `alive(ROOT)` was
            // then true — and a loop reading it allocated a slot per
            // iteration. It followed from [E-CONST] and nothing said so.
            if makes_ref(&c.init) {
                diags.push(
                    Diagnostic::error(
                        c.init.span(),
                        "a constant's value cannot take a reference".to_string(),
                    )
                    .with_help(
                        "a constant is evaluated wherever its name is used, so every mention \
would allocate a different slot — make it a function, or take the reference \
once inside `main`",
                    ),
                );
            }
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            let fnb = FnBindings::default();
            walk_expr(&c.init, &current, &mut active, ctx, &fnb, &mut row);
            if !row.is_empty() {
                let names: Vec<String> = row.iter().cloned().collect();
                diags.push(
                    Diagnostic::error(
                        c.init.span(),
                        format!(
                            "a constant's value cannot perform effects, and this performs `{}`",
                            names.join("`, `")
                        ),
                    )
                    .with_help(
                        "a constant is evaluated wherever its name is used, so this would happen once per mention — make it a function instead",
                    ),
                );
            }
        }
    }

    // An actor's method runs to its end before another task can run
    // ([E-ACTOR]): that is what makes the actor exclusive without a lock, and
    // it holds only while the method cannot wait. So it may not perform
    // `async` -- not wait on a channel, not start tasks.
    for f in files {
        for d in &f.module.decls {
            let Decl::Impl(im) = d else { continue };
            if im.iface.segments.last().map(|s| s.name.as_str()) != Some("\u{a7}actor") {
                continue;
            }
            for (m, lowered) in &im.methods {
                let key = format!("{}::{lowered}", f.name);
                if ctx.rows.get(&key).is_some_and(|r| r.contains(ASYNC)) {
                    diags.push(
                        Diagnostic::error(
                            m.span,
                            format!(
                                "`{}` of actor `{}` performs `async`, and an actor's method runs to its end before any other task does",
                                m.name, im.type_name
                            ),
                        )
                        .with_help(
                            "waiting inside a method would let another task call the actor halfway through -- do the channel work in the caller ([E-ACTOR])",
                        ),
                    );
                }
            }
        }
    }

    // Declared rows are upper bounds.
    for (key, f) in &ctx.fns {
        if let Some(declared) = &f.effects {
            let declared_set: BTreeSet<String> = declared.iter().map(|p| p.dotted()).collect();
            for d in &declared_set {
                let base = d.split('.').next().unwrap_or(d);
                if !is_capability(base) && !ctx.effect_names.contains(base) {
                    diags.push(Diagnostic::error(
                        f.name.span,
                        format!("function `{}` declares unknown effect `{d}`", f.name.name),
                    ));
                }
            }
            let inferred = &ctx.rows[key];
            let missing: Vec<&String> = inferred
                .iter()
                .filter(|e| {
                    !declared_set.contains(*e)
                        && !declared_set
                            .iter()
                            .any(|d| d.split('.').next() == Some(e.as_str()))
                })
                .collect();
            if !missing.is_empty() {
                let list = missing
                    .iter()
                    .map(|m| format!("`{m}`"))
                    .collect::<Vec<_>>()
                    .join(", ");
                // An `impl` method, lowered to `method@Type`: said in the
                // words the source used ([T-INTERFACE-EFFECTS]).
                // A contract, lowered to `f@requiresN` / `f@ensuresN` with the
                // empty row ([T-CONTRACT-PURE]).
                if let Some((owner, kind)) = f.name.name.split_once('@') {
                    if kind.starts_with("requires") || kind.starts_with("ensures") {
                        diags.push(
                            Diagnostic::error(
                                f.name.span,
                                format!(
                                    "a contract performs no effects, and this one on `{owner}` performs {list}"
                                ),
                            )
                            .with_help("a contract states a fact; compute anything effectful before the call"),
                        );
                        continue;
                    }
                    // A function with contracts keeps its row on its body.
                    if kind == "body" {
                        diags.push(
                            Diagnostic::error(
                                f.name.span,
                                format!(
                                    "function `{owner}` performs effect(s) {list} not in its declared row"
                                ),
                            )
                            .with_help("add them to the `/ { ... }` clause or handle them inside"),
                        );
                        continue;
                    }
                }
                if let Some((method, ty)) = f.name.name.split_once('@') {
                    diags.push(
                        Diagnostic::error(
                            f.name.span,
                            format!(
                                "`{method}` for `{ty}` performs {list}, and an interface method performs nothing"
                            ),
                        )
                        .with_help(
                            "declare it on the interface's method, move it to the caller, or handle it inside ([T-INTERFACE-EFFECTS])",
                        ),
                    );
                    continue;
                }
                diags.push(
                    Diagnostic::error(
                        f.name.span,
                        format!(
                            "function `{}` performs effect(s) {list} not in its declared row",
                            f.name.name
                        ),
                    )
                    .with_help("add them to the `/ { ... }` clause or handle them inside"),
                );
            }
        }
    }

    // main (entry module only): only `io` may remain unhandled.
    if let Some(main) = ctx.fns.get("main::main") {
        let leftover: Vec<&String> = ctx.rows["main::main"]
            .iter()
            .filter(|e| !is_capability(e))
            .collect();
        if !leftover.is_empty() {
            let list = leftover
                .iter()
                .map(|m| format!("`{m}`"))
                .collect::<Vec<_>>()
                .join(", ");
            diags.push(
                Diagnostic::error(
                    main.name.span,
                    format!("`main` has unhandled effect(s) {list}"),
                )
                .with_help(
                    "wrap the calls in `with <Effect> handled_by <handler> { ... }` — and \
if the effect comes from a *handler's own body*, the `with` goes around where that handler \
is installed, not around the calls to it ([E-HANDLER-OWN-ROW])",
                ),
            );
        }
    }

    // Tests and benchmarks: same rule as main.
    for f in files {
        for d in &f.module.decls {
            if let Decl::Test(_) | Decl::Bench(_) = d {
                let (kind, name, body, span) = match d {
                    Decl::Test(t) => ("test", &t.name, &t.body, t.span),
                    Decl::Bench(b) => ("bench", &b.name, &b.body, b.span),
                    _ => unreachable!(),
                };
                let mut row = BTreeSet::new();
                let mut active = Vec::new();
                let mut fnb = FnBindings::default();
                collect_fn_bindings(body, ctx, &f.name, &mut fnb);
                walk_block(body, &f.name, &mut active, ctx, &fnb, &mut row);
                let leftover: Vec<&String> = row.iter().filter(|e| !is_capability(e)).collect();
                if !leftover.is_empty() {
                    let list = leftover
                        .iter()
                        .map(|m| format!("`{m}`"))
                        .collect::<Vec<_>>()
                        .join(", ");
                    diags.push(
                        Diagnostic::error(
                            span,
                            format!("{kind} \"{name}\" has unhandled effect(s) {list}"),
                        )
                        .with_help("install a test handler with `with <Effect> handled_by ...`"),
                    );
                }
            }
        }
    }

    for f in files {
        for d in &f.module.decls {
            let (body, params): (&Block, &[Param]) = match d {
                Decl::Fn(fd) => (&fd.body, &fd.params),
                Decl::Test(t) => (&t.body, &[]),
                Decl::Bench(b) => (&b.body, &[]),
                _ => continue,
            };
            let mut fnb = FnBindings::default();
            seed_params(params, &mut fnb);
            collect_fn_bindings(body, ctx, &f.name, &mut fnb);
            check_par_map_block(body, &f.name, ctx, &fnb, &mut diags);
            check_fn_args_block(body, &f.name, ctx, &fnb, &mut diags);
            let mut declared_bindings = HashMap::new();
            check_declared_rows_block(
                body,
                &f.name,
                ctx,
                &fnb,
                &mut declared_bindings,
                &mut diags,
            );
        }
    }

    diags
}

/// The effect row of the function handed to a parallel operation.
///
/// Walking the argument as an ordinary expression is not enough, and getting
/// this wrong is not a missed diagnostic — it is the safety claim failing
/// silently. An identifier contributes no effects *as an expression*, because
/// naming a value does not perform anything. But here the identifier **is** the
/// function that is about to run on several cores, so what counts is its row,
/// not the row of the mention.
///
/// Before this, only a closure written inline at the call site was checked.
/// `xs.par_map(announce)` compiled and ran a printing function across threads —
/// even with `/ {io}` declared on it in plain sight.
fn par_fn_row(
    func: &Expr,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    active: &mut Vec<String>,
    out: &mut BTreeSet<String>,
) {
    // What the type checker worked out for this very expression, if it could
    // type it. That answer already went through every carrier by unification,
    // so it needs no binder to be modelled here.
    if let Some(row) = ctx.value_row_of(func) {
        out.extend(row.iter().filter(|e| !active.contains(e)).cloned());
        return;
    }
    if let Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) = func {
        if let Some(Stmt::Expr(t)) = b.stmts.last() {
            par_fn_row(t, current, ctx, fnb, active, out);
        }
        return;
    }
    if let Expr::Ident(id) = func {
        // A local of that name is a different thing, scope decides, and a
        // parameter spelled like a private helper failed this purity proof
        // over its spelling ([T-FN-VALUE-ROW]).
        let shadowed = fnb.shadowed(&id.name, id.span.start);
        // `xs.par_map(sqrt)` where `sqrt` is a C function. Naming one is
        // handing over the right to call it, so it carries the same `io` a
        // call does — otherwise the row was empty and the purity proof, the
        // effect row and the capability ceiling all passed something that
        // reaches libc.
        if !shadowed && ctx.externs.contains(&format!("{current}::{}", id.name)) {
            out.insert(IO.to_string());
            return;
        }
        if let (false, Some(qual)) = (shadowed, ctx.resolve_call(current, &id.name)) {
            if let Some(row) = ctx.rows.get(&qual) {
                out.extend(row.iter().cloned());
            }
            return;
        }
        return;
    }
    // `xs.par_map(lib.shout)` — the same function a call would reach, named
    // through its module. Only the bare spelling was recognised, so one
    // `import` emptied the row: a printing function reached `par_map`, a
    // `/ {}` row, a region and a `capabilities = []` package, and every one of
    // those refusals is the same refusal one word longer.
    if let Expr::Field { recv, name, .. } = func {
        if let Expr::Ident(alias) = &**recv {
            let shadowed = fnb.shadowed(&alias.name, alias.span.start);
            if let Some(target) = (!shadowed)
                .then(|| ctx.imports.get(current).and_then(|m| m.get(&alias.name)))
                .flatten()
            {
                if ctx.externs.contains(&format!("{target}::{}", name.name)) {
                    out.insert(IO.to_string());
                    return;
                }
                if let Some(qual) = ctx.resolve_qualified(current, &alias.name, &name.name) {
                    if let Some(row) = ctx.rows.get(&qual) {
                        out.extend(row.iter().cloned());
                    }
                    return;
                }
            }
        }
    }
    // `xs.par_map(o ?? dflt)` — each side is a candidate function value, and
    // walking the expression as an ordinary one reached neither: the left is a
    // name whose *type* carries the row, and the right is a pure default that
    // explained nothing.
    if let Expr::Binary { lhs, rhs, .. } = func {
        par_fn_row(lhs, current, ctx, fnb, active, out);
        par_fn_row(rhs, current, ctx, fnb, active, out);
        return;
    }
    walk_expr(func, current, active, ctx, fnb, out);
}

/// `par_map` runs its function on several cores at once, so an effect inside
/// it would interleave unpredictably between runs. Requiring the row to be
/// empty is exactly what makes the parallelism deterministic — and because
/// effects are inferred, this is a compile error rather than a race nobody can
/// reproduce ([T-PAR-MAP-PURE]).
/// A function passed where a function *type* is expected must fit that type's
/// declared row.
///
/// This is the only place the row can be checked. A function type is written,
/// not inferred, so nothing else compares what the caller hands over against
/// what the callee promised — and without it `fn(i64) -> i64`, which says it
/// performs nothing, would accept a function that prints.
/// A value put in a binding whose written type names a row must fit it.
///
/// The argument check below covers a function *passed* to a declared
/// parameter. Nothing covered a function *stored*: `let f: fn() -> i64 =
/// id(closure_that_prints)` and `keep = [1].map(|_| || Cfg.value())` both
/// promised an empty row and kept a value that had one, and the second
/// carried a handler's discharge out of its `with` block
/// ([T-FN-TYPE-ROW-CARRIED], [E-HANDLER-MISSING]).
fn check_declared_rows_block(
    b: &Block,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    declared: &mut HashMap<String, BTreeSet<String>>,
    diags: &mut Vec<Diagnostic>,
) {
    for stmt in &b.stmts {
        match stmt {
            Stmt::Let {
                name,
                ty: Some(t),
                init,
                ..
            } => {
                if let Some(allowed) = declared_row_within(t, &ctx.type_aliases, &ctx.type_rows) {
                    declared.insert(name.name.clone(), allowed.clone());
                    report_row_over(init, current, ctx, fnb, &allowed, diags);
                }
            }
            Stmt::Assign {
                target: Expr::Ident(id),
                value,
                ..
            } => {
                if let Some(allowed) = declared.get(&id.name).cloned() {
                    report_row_over(value, current, ctx, fnb, &allowed, diags);
                }
            }
            Stmt::While { body, .. }
            | Stmt::For { body, .. }
            | Stmt::With { body, .. }
            | Stmt::Parallel { body, .. }
            | Stmt::Spawn { body, .. } => {
                check_declared_rows_block(body, current, ctx, fnb, declared, diags)
            }
            _ => {}
        }
    }
}

fn report_row_over(
    e: &Expr,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    allowed: &BTreeSet<String>,
    diags: &mut Vec<Diagnostic>,
) {
    let mut row = BTreeSet::new();
    carried_row(e, current, ctx, fnb, 0, &mut row);
    let over: Vec<&String> = row.difference(allowed).collect();
    if over.is_empty() {
        return;
    }
    let list = over
        .iter()
        .map(|x| format!("`{x}`"))
        .collect::<Vec<_>>()
        .join(", ");
    let shown = if allowed.is_empty() {
        "performs nothing".to_string()
    } else {
        format!(
            "performs only {}",
            allowed
                .iter()
                .map(|x| format!("`{x}`"))
                .collect::<Vec<_>>()
                .join(", ")
        )
    };
    diags.push(
        Diagnostic::error(
            e.span(),
            format!(
                "this type says the function {shown}, but the value performs {list}"
            ),
        )
        .with_help(
            "widen the written type — `fn(..) -> .. / {io}` — or hand over a function that does not perform it",
        ),
    );
}

fn check_fn_args_block(
    b: &Block,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    diags: &mut Vec<Diagnostic>,
) {
    let mut calls = Vec::new();
    collect_calls_block(b, &mut calls);
    for (callee, args, _) in calls {
        // `helper.run(f)` is the same call as `run(f)` next door, and the
        // declared row on its parameter is the same promise. Only the bare
        // spelling was collected, so a function value crossing a module
        // boundary was never held to what it was handed to.
        let qual = match callee.split_once('.') {
            Some((alias, name)) => ctx.resolve_qualified(current, alias, name),
            None => ctx.resolve_call(current, &callee),
        };
        let Some(qual) = qual else {
            continue;
        };
        let decl = ctx.fns[&qual];
        for (arg, param) in args.iter().zip(&decl.params) {
            let Some(allowed) = declared_row(&param.ty, &ctx.type_aliases) else {
                continue;
            };
            let mut row = BTreeSet::new();
            let mut active = Vec::new();
            par_fn_row(arg, current, ctx, fnb, &mut active, &mut row);
            let over: Vec<&String> = row.difference(&allowed).collect();
            if over.is_empty() {
                continue;
            }
            let list = over
                .iter()
                .map(|e| format!("`{e}`"))
                .collect::<Vec<_>>()
                .join(", ");
            let shown = if allowed.is_empty() {
                "performs nothing".to_string()
            } else {
                format!(
                    "performs only {}",
                    allowed
                        .iter()
                        .map(|e| format!("`{e}`"))
                        .collect::<Vec<_>>()
                        .join(", ")
                )
            };
            diags.push(
                Diagnostic::error(
                    arg.span(),
                    format!(
                        "`{}` expects a function that {shown}, but this one performs {list}",
                        param.name.name
                    ),
                )
                .with_help(
                    "widen the parameter's type — `fn(..) -> .. / {io}` — or pass a function that does not perform it",
                ),
            );
        }
    }
}

/// Every direct call in a block, as (callee name, args, span).
fn collect_calls_block<'e>(b: &'e Block, out: &mut Vec<(String, &'e [Expr], Span)>) {
    for s in &b.stmts {
        collect_calls_stmt(s, out);
    }
}

fn collect_calls_stmt<'e>(s: &'e Stmt, out: &mut Vec<(String, &'e [Expr], Span)>) {
    match s {
        Stmt::Let { init, .. } => collect_calls_expr(init, out),
        Stmt::Assign { target, value, .. } => {
            collect_calls_expr(target, out);
            collect_calls_expr(value, out);
        }
        Stmt::Return(Some(e), _) | Stmt::Expr(e) => collect_calls_expr(e, out),
        Stmt::While { cond, body, .. } => {
            collect_calls_expr(cond, out);
            collect_calls_block(body, out);
        }
        Stmt::For { iter, body, .. } => {
            collect_calls_expr(iter, out);
            collect_calls_block(body, out);
        }
        Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => collect_calls_block(body, out),
        Stmt::With { handler, body, .. } => {
            collect_calls_expr(handler, out);
            collect_calls_block(body, out);
        }
        _ => {}
    }
}

fn collect_calls_expr<'e>(e: &'e Expr, out: &mut Vec<(String, &'e [Expr], Span)>) {
    match e {
        Expr::Call { callee, args, span } => {
            match &**callee {
                Expr::Ident(id) => out.push((id.name.clone(), args.as_slice(), *span)),
                // `helper.run(f)` parses as a call on a field of the module
                // alias, and is the same call as the bare spelling.
                Expr::Field { recv, name, .. } => {
                    if let Expr::Ident(alias) = &**recv {
                        out.push((
                            format!("{}.{}", alias.name, name.name),
                            args.as_slice(),
                            *span,
                        ));
                    }
                }
                _ => {}
            }
            for a in args {
                collect_calls_expr(a, out);
            }
        }
        // And the method-call spelling of the same thing.
        Expr::MethodCall {
            recv,
            name,
            args,
            span,
        } => {
            if let Expr::Ident(alias) = &**recv {
                out.push((
                    format!("{}.{}", alias.name, name.name),
                    args.as_slice(),
                    *span,
                ));
            }
            collect_calls_expr(recv, out);
            for a in args {
                collect_calls_expr(a, out);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(i) = p {
                    collect_calls_expr(i, out);
                }
            }
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                collect_calls_expr(i, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                collect_calls_expr(k, out);
                collect_calls_expr(v, out);
            }
        }
        Expr::Binary { lhs, rhs, .. } => {
            collect_calls_expr(lhs, out);
            collect_calls_expr(rhs, out);
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => collect_calls_expr(expr, out),
        Expr::Index { recv, index, .. } => {
            collect_calls_expr(recv, out);
            collect_calls_expr(index, out);
        }
        Expr::Field { recv, .. } => collect_calls_expr(recv, out),
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            collect_calls_expr(cond, out);
            collect_calls_block(then_block, out);
            match else_branch.as_deref() {
                Some(ElseBranch::Else(b)) => collect_calls_block(b, out),
                Some(ElseBranch::ElseIf(inner)) => collect_calls_expr(inner, out),
                None => {}
            }
        }
        Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) => collect_calls_block(b, out),
        Expr::Match {
            scrutinee, arms, ..
        } => {
            collect_calls_expr(scrutinee, out);
            for a in arms {
                collect_calls_expr(&a.body, out);
            }
        }
        Expr::Closure { body, .. } => collect_calls_expr(body, out),
        _ => {}
    }
}

fn check_par_map_block(
    b: &Block,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    diags: &mut Vec<Diagnostic>,
) {
    let mut calls = Vec::new();
    collect_par_maps_block(b, &mut calls);
    for (func, span, allowed) in calls {
        let mut row = BTreeSet::new();
        let mut active = Vec::new();
        par_fn_row(func, current, ctx, fnb, &mut active, &mut row);
        row.retain(|e| !allowed.contains(&e.as_str()));
        if row.is_empty() {
            continue;
        }
        if !allowed.is_empty() {
            let list = row
                .iter()
                .map(|e| format!("`{e}`"))
                .collect::<Vec<_>>()
                .join(", ");
            diags.push(
                Diagnostic::error(
                    span,
                    format!("`net_workers` runs a function that may perform only `net`, but the one given performs {list}"),
                )
                .with_help(
                    "the workers run at once on separate threads, so anything but the \
network would interleave differently between runs — return what the worker found and \
act on it after `net_workers` answers",
                ),
            );
            continue;
        }
        let list = row
            .iter()
            .map(|e| format!("`{e}`"))
            .collect::<Vec<_>>()
            .join(", ");
        diags.push(
            Diagnostic::error(
                span,
                format!("this parallel operation needs an effect-free function, but the one given performs {list}"),
            )
            .with_help(
                "elements are processed on several cores, so an effect would \
interleave differently between runs — use `map` for effectful work",
            ),
        );
    }
}

/// A parallel operation's function, where it was handed over, and the effects
/// it may perform anyway: none for `par_map` and `par_filter`, `net` for
/// `net_workers` ([L-LIB-NET-WORKERS]).
type ParCall<'e> = (&'e Expr, Span, &'static [&'static str]);

fn collect_par_maps_block<'e>(b: &'e Block, out: &mut Vec<ParCall<'e>>) {
    for s in &b.stmts {
        match s {
            Stmt::Let { init, .. } => collect_par_maps_expr(init, out),
            Stmt::Assign { target, value, .. } => {
                collect_par_maps_expr(target, out);
                collect_par_maps_expr(value, out);
            }
            Stmt::Return(Some(e), _) | Stmt::Expr(e) => collect_par_maps_expr(e, out),
            Stmt::While { cond, body, .. } => {
                collect_par_maps_expr(cond, out);
                collect_par_maps_block(body, out);
            }
            Stmt::For { iter, body, .. } => {
                collect_par_maps_expr(iter, out);
                collect_par_maps_block(body, out);
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                collect_par_maps_block(body, out)
            }
            Stmt::With { handler, body, .. } => {
                collect_par_maps_expr(handler, out);
                collect_par_maps_block(body, out);
            }
            _ => {}
        }
    }
}

fn collect_par_maps_expr<'e>(e: &'e Expr, out: &mut Vec<ParCall<'e>>) {
    if let Expr::MethodCall {
        name, args, span, ..
    } = e
    {
        if name.name == "par_map" || name.name == "par_filter" {
            if let Some(f) = args.first() {
                out.push((f, *span, &[]));
            }
        }
    }
    // The network is outside the program's control already, so it is the one
    // thing workers may do concurrently without making the output depend on
    // the schedule.
    if let Expr::Call { callee, args, span } = e {
        if matches!(&**callee, Expr::Ident(id) if id.name == "net_workers") {
            if let Some(f) = args.get(1) {
                out.push((f, *span, &[crate::builtins::NET]));
            }
        }
    }
    match e {
        Expr::MethodCall { recv, args, .. } => {
            collect_par_maps_expr(recv, out);
            for a in args {
                collect_par_maps_expr(a, out);
            }
        }
        Expr::Call { callee, args, .. } => {
            collect_par_maps_expr(callee, out);
            for a in args {
                collect_par_maps_expr(a, out);
            }
        }
        Expr::Binary { lhs, rhs, .. } => {
            collect_par_maps_expr(lhs, out);
            collect_par_maps_expr(rhs, out);
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => collect_par_maps_expr(expr, out),
        Expr::Field { recv, .. } => collect_par_maps_expr(recv, out),
        Expr::Index { recv, index, .. } => {
            collect_par_maps_expr(recv, out);
            collect_par_maps_expr(index, out);
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                collect_par_maps_expr(i, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                collect_par_maps_expr(k, out);
                collect_par_maps_expr(v, out);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(inner) = p {
                    collect_par_maps_expr(inner, out);
                }
            }
        }
        Expr::Closure { body, .. } => collect_par_maps_expr(body, out),
        Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) => collect_par_maps_block(b, out),
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            collect_par_maps_expr(cond, out);
            collect_par_maps_block(then_block, out);
            match else_branch.as_deref() {
                Some(grasm_syntax::ast::ElseBranch::Else(b)) => collect_par_maps_block(b, out),
                Some(grasm_syntax::ast::ElseBranch::ElseIf(inner)) => {
                    collect_par_maps_expr(inner, out)
                }
                None => {}
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            collect_par_maps_expr(scrutinee, out);
            for arm in arms {
                if let Some(g) = &arm.guard {
                    collect_par_maps_expr(g, out);
                }
                collect_par_maps_expr(&arm.body, out);
            }
        }
        _ => {}
    }
}

/// The names a body binds, and where each comes into scope.
///
/// All that is left of a much larger structure. This pass used to track *where
/// every function value came from* — a map of name to sources, a pool of every
/// value the body mentions, the rows a signature writes at nameless positions
/// — so that it could work out the row of a call through a local. The type
/// checker already knew: a function's row is part of its type and travels
/// through every carrier by unification, so the answer is a lookup rather than
/// a reconstruction, and the reconstruction is where nearly every defect of
/// the last two weeks lived.
///
/// What remains is scope. A local shadows a function, an effect and a module
/// alias of the same name, and only this pass disagreed: `fn bump(shout: i64)`
/// was charged the row of a same-module `fn shout` it never mentions, which
/// broke a `capabilities = []` package in every consumer over one parameter's
/// spelling ([T-FN-VALUE-ROW]).
#[derive(Default)]
struct FnBindings<'a> {
    /// Every name the body binds, and the offset it comes into scope at.
    /// Parameters are in scope for the whole body, so they are recorded at 0;
    /// a `let` shadows only what follows it, which is why the offset is kept
    /// rather than a bare set.
    bound_at: HashMap<String, u32>,
    _marker: std::marker::PhantomData<&'a ()>,
}

impl FnBindings<'_> {
    /// Whether a mention at this offset is inside a local of that name.
    fn shadowed(&self, name: &str, at: u32) -> bool {
        self.bound_at.get(name).is_some_and(|from| at >= *from)
    }

    fn bind_name(&mut self, name: &str, at: u32) {
        let slot = self.bound_at.entry(name.to_string()).or_insert(at);
        if at < *slot {
            *slot = at;
        }
    }
}

fn declared_row(te: &TypeExpr, aliases: &HashMap<String, TypeExpr>) -> Option<BTreeSet<String>> {
    match resolve_alias(te, aliases, 0) {
        TypeExpr::Fn { effects, .. } => Some(effects.iter().map(|p| p.dotted()).collect()),
        _ => None,
    }
}

/// How many `type` names one written type may hide behind.
///
/// A bound rather than a cycle check: `type A = B` and `type B = A` is
/// refused elsewhere, and this pass must not be the thing that loops.
const MAX_ALIAS_DEPTH: usize = 32;

/// A written type with its leading alias names resolved.
///
/// Returns a clone rather than a borrow because an alias body lives in
/// another declaration; the types involved are small and this runs once per
/// binding.
fn resolve_alias(te: &TypeExpr, aliases: &HashMap<String, TypeExpr>, depth: usize) -> TypeExpr {
    if depth > MAX_ALIAS_DEPTH {
        return te.clone();
    }
    if let TypeExpr::Name { path, args, .. } = te {
        if args.is_empty() && path.segments.len() == 1 {
            if let Some(body) = aliases.get(&path.segments[0].name) {
                return resolve_alias(body, aliases, depth + 1);
            }
        }
    }
    te.clone()
}

/// The row written on a function type *anywhere inside* a written type.
///
/// `[fn() -> i64]` promises its elements perform nothing just as
/// `fn() -> i64` does, and a value put in one has to keep that promise —
/// otherwise a `with` block's closure was stored in an outer list, called
/// afterwards, and reached the runtime's missing-handler panic that
/// [E-HANDLER-MISSING] says a well-typed program never reaches.
fn declared_row_within(
    te: &TypeExpr,
    aliases: &HashMap<String, TypeExpr>,
    type_rows: &HashMap<String, BTreeSet<String>>,
) -> Option<BTreeSet<String>> {
    declared_row_within_at(te, aliases, type_rows, 0)
}

fn declared_row_within_at(
    te: &TypeExpr,
    aliases: &HashMap<String, TypeExpr>,
    type_rows: &HashMap<String, BTreeSet<String>>,
    depth: usize,
) -> Option<BTreeSet<String>> {
    // Bounded for the same reason as `collect_type_names`.
    if depth > MAX_ALIAS_DEPTH {
        return None;
    }
    match &resolve_alias(te, aliases, 0) {
        TypeExpr::Fn { effects, .. } => Some(effects.iter().map(|p| p.dotted()).collect()),
        TypeExpr::List(inner, _) | TypeExpr::Ref(inner, _) => {
            declared_row_within_at(inner, aliases, type_rows, depth + 1)
        }
        TypeExpr::Fallible(a, b, _) => union_rows(
            declared_row_within_at(a, aliases, type_rows, depth + 1),
            declared_row_within_at(b, aliases, type_rows, depth + 1),
        ),
        // `Option[T]`, `Map[K, V]` and any other named generic — and a
        // declared type, whose own fields may hold a row. A name stood for
        // nothing here, so `fn pure(v: V) -> i64 / {}` where
        // `type V = | Hold(f: fn(i64) -> i64 / {io})` had an empty signature
        // pool and the payload it bound called a printing function.
        TypeExpr::Name { path, args, .. } => {
            let mut found: Option<BTreeSet<String>> = None;
            if let Some(seg) = path.segments.last() {
                // A declared type has an entry whether or not it holds a row,
                // and the empty one is an answer: "this type carries no
                // effects" is what lets a read out of it be charged by its own
                // type rather than by the pool. Treating empty as *unknown*
                // sent `b.f(1)` for a pure `type B = { f: fn(i64) -> i64 }`
                // to the program-wide field table, where an unrelated type's
                // field of the same name charged `io`.
                if let Some(r) = type_rows.get(&seg.name) {
                    found = Some(r.clone());
                }
            }
            for a in args {
                found = union_rows(
                    found,
                    declared_row_within_at(a, aliases, type_rows, depth + 1),
                );
            }
            found
        }
        TypeExpr::Union(items, _) | TypeExpr::Tuple(items, _) => {
            let mut found: Option<BTreeSet<String>> = None;
            for i in items {
                if let Some(r) = declared_row_within_at(i, aliases, type_rows, depth + 1) {
                    found = Some(match found {
                        None => r,
                        Some(prev) => prev.union(&r).cloned().collect(),
                    });
                }
            }
            found
        }
    }
}

fn union_rows(
    a: Option<BTreeSet<String>>,
    b: Option<BTreeSet<String>>,
) -> Option<BTreeSet<String>> {
    match (a, b) {
        (Some(x), Some(y)) => Some(x.union(&y).cloned().collect()),
        (Some(x), None) => Some(x),
        (None, y) => y,
    }
}

/// The row carried by the *value* an expression produces.
///
/// Not what evaluating it performs — what calling the function it hands over
/// would. A generic that passes its argument through, a builtin that maps a
/// closure over a list, a `??` between two candidates: each is a hop the row
/// has to survive, and each was one it did not ([T-FN-TYPE-ROW-CARRIED]).
fn carried_row(
    e: &Expr,
    current: &str,
    ctx: &Ctx,
    fnb: &FnBindings,
    depth: usize,
    out: &mut BTreeSet<String>,
) {
    if depth > 16 {
        return;
    }
    match e {
        Expr::Closure { body, .. } => {
            let mut active = Vec::new();
            walk_expr(body, current, &mut active, ctx, fnb, out);
        }
        Expr::Ident(id) => {
            let mut active = Vec::new();
            par_fn_row(e, current, ctx, fnb, &mut active, out);
            let _ = id;
        }
        // `id(f)` — a generic that hands its argument back, and any call
        // whose arguments include function values.
        Expr::Call { callee, args, .. } => {
            if let Expr::Ident(id) = &**callee {
                if matches!(id.name.as_str(), "Some" | "Ok" | "Err") {
                    for a in args {
                        carried_row(a, current, ctx, fnb, depth + 1, out);
                    }
                    return;
                }
                // A function that can only return what it was given.
                if let Some(qual) = ctx.resolve_call(current, &id.name) {
                    if ctx.fns.get(&qual).is_some_and(|d| !d.generics.is_empty()) {
                        for a in args {
                            carried_row(a, current, ctx, fnb, depth + 1, out);
                        }
                    }
                }
            }
        }
        // `xs.map(|x| || ...)` — the elements are what the closure returns.
        Expr::MethodCall { name, args, .. } => {
            if matches!(
                name.name.as_str(),
                "map" | "par_map" | "filter" | "par_filter" | "fold" | "find"
            ) {
                for a in args {
                    if let Expr::Closure { body, .. } = a {
                        carried_row(body, current, ctx, fnb, depth + 1, out);
                    }
                }
            }
        }
        Expr::Binary { lhs, rhs, .. } => {
            carried_row(lhs, current, ctx, fnb, depth + 1, out);
            carried_row(rhs, current, ctx, fnb, depth + 1, out);
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                carried_row(i, current, ctx, fnb, depth + 1, out);
            }
        }
        Expr::Map(entries, _) => {
            for (_, v) in entries {
                carried_row(v, current, ctx, fnb, depth + 1, out);
            }
        }
        Expr::If {
            then_block,
            else_branch,
            ..
        } => {
            if let Some(Stmt::Expr(t)) = then_block.stmts.last() {
                carried_row(t, current, ctx, fnb, depth + 1, out);
            }
            match else_branch.as_deref() {
                Some(ElseBranch::Else(b)) => {
                    if let Some(Stmt::Expr(t)) = b.stmts.last() {
                        carried_row(t, current, ctx, fnb, depth + 1, out);
                    }
                }
                Some(ElseBranch::ElseIf(inner)) => {
                    carried_row(inner, current, ctx, fnb, depth + 1, out)
                }
                None => {}
            }
        }
        Expr::Match { arms, .. } => {
            for a in arms {
                carried_row(&a.body, current, ctx, fnb, depth + 1, out);
            }
        }
        Expr::Block(b) | Expr::Unsafe(b) | Expr::Region(b) => {
            if let Some(Stmt::Expr(t)) = b.stmts.last() {
                carried_row(t, current, ctx, fnb, depth + 1, out);
            }
        }
        _ => {}
    }
}

/// A parameter is in scope for the whole body, so it shadows a function, an
/// effect or a module alias of the same name everywhere in it.
fn seed_params(params: &[Param], fnb: &mut FnBindings<'_>) {
    for p in params {
        fnb.bind_name(&p.name.name, 0);
    }
}

/// Every closure parameter in an expression, so a closure's own parameter
/// shadows a function of that name inside it.
///
/// `[1, 2].par_map(|shout| shout * 2)` was charged the row of a same-module
/// `fn shout` the closure never mentions, and the purity proof failed over
/// one parameter's spelling.
fn seed_closure_params(e: &Expr, fnb: &mut FnBindings<'_>) {
    if let Expr::Closure { params, body, .. } = e {
        for p in params {
            fnb.bind_name(&p.name, body.span().start);
        }
    }
    walk_exprs_shallow(e, &mut |inner| seed_closure_params(inner, fnb));
}

/// Every direct subexpression of `e`.
fn walk_exprs_shallow(e: &Expr, f: &mut impl FnMut(&Expr)) {
    match e {
        Expr::Closure { body, .. }
        | Expr::Unary { expr: body, .. }
        | Expr::Try { expr: body, .. } => f(body),
        Expr::Binary { lhs, rhs, .. } => {
            f(lhs);
            f(rhs);
        }
        Expr::Call { callee, args, .. } => {
            f(callee);
            for a in args {
                f(a);
            }
        }
        Expr::MethodCall { recv, args, .. } => {
            f(recv);
            for a in args {
                f(a);
            }
        }
        Expr::Field { recv, .. } => f(recv),
        Expr::Index { recv, index, .. } => {
            f(recv);
            f(index);
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                f(i);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                f(k);
                f(v);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(i) = p {
                    f(i);
                }
            }
        }
        _ => {}
    }
}

/// Every name a body binds, and where each comes into scope.
///
/// Only the names and the offsets: what a name *holds* is the type checker's
/// question, and asking it twice is what this pass used to do.
fn collect_fn_bindings<'a>(b: &'a Block, ctx: &Ctx, current: &str, fnb: &mut FnBindings<'a>) {
    let _ = (ctx, current);
    for stmt in &b.stmts {
        match stmt {
            Stmt::Let { name, init, .. } => {
                fnb.bind_name(&name.name, name.span.start);
                seed_closure_params(init, fnb);
            }
            Stmt::For { var, body, .. } => {
                fnb.bind_name(&var.name, var.span.start);
                collect_fn_bindings(body, ctx, current, fnb);
            }
            Stmt::While { body, .. }
            | Stmt::Parallel { body, .. }
            | Stmt::Spawn { body, .. }
            | Stmt::With { body, .. } => collect_fn_bindings(body, ctx, current, fnb),
            Stmt::Expr(e) | Stmt::Return(Some(e), _) => seed_closure_params(e, fnb),
            _ => {}
        }
    }
}

fn harvest_rows_at(
    t: &TypeExpr,
    field: Option<&str>,
    aliases: &HashMap<String, TypeExpr>,
    field_rows: &mut HashMap<String, BTreeSet<String>>,
    elem_rows: &mut BTreeSet<String>,
    depth: usize,
) {
    // `type A = [A]` resolves one alias and finds the shape holding it again,
    // so an unbounded walk here overflowed the process stack and aborted the
    // whole toolchain with exit 134 and no diagnostic — including a
    // consumer's, when the line was in a dependency. [G-NEST-LIMIT]: exceeding
    // a cap is a diagnostic, never a crash. The declaration is refused
    // elsewhere; this pass only has to stop.
    if depth > MAX_ALIAS_DEPTH {
        return;
    }
    // A `type` name stands for what it names, here as everywhere: a field
    // whose type was written as an alias contributed no row at all, so the
    // same program was refused with the row inline and accepted behind a name.
    match &resolve_alias(t, aliases, 0) {
        TypeExpr::Fn {
            params,
            ret,
            effects,
            ..
        } => {
            let row: BTreeSet<String> = effects
                .iter()
                .map(|p| p.segments.last().unwrap().name.clone())
                .collect();
            if !row.is_empty() {
                match field {
                    Some(name) => field_rows.entry(name.to_string()).or_default().extend(row),
                    None => elem_rows.extend(row),
                }
            }
            for p in params {
                harvest_rows_at(p, None, aliases, field_rows, elem_rows, depth + 1);
            }
            harvest_rows_at(ret, None, aliases, field_rows, elem_rows, depth + 1);
        }
        // Inside any other type constructor the function type has lost its
        // field name, so what it carries joins the nameless pool.
        TypeExpr::List(inner, _) | TypeExpr::Ref(inner, _) => {
            harvest_rows_at(inner, None, aliases, field_rows, elem_rows, depth + 1)
        }
        TypeExpr::Fallible(a, b, _) => {
            harvest_rows_at(a, None, aliases, field_rows, elem_rows, depth + 1);
            harvest_rows_at(b, None, aliases, field_rows, elem_rows, depth + 1);
        }
        TypeExpr::Tuple(items, _) | TypeExpr::Union(items, _) => {
            for i in items {
                harvest_rows_at(i, None, aliases, field_rows, elem_rows, depth + 1);
            }
        }
        TypeExpr::Name { args, .. } => {
            for a in args {
                harvest_rows_at(a, None, aliases, field_rows, elem_rows, depth + 1);
            }
        }
    }
}

/// Every `type N = ...` alias in one module, by name.
///
/// Types share one namespace across the program ([T-MODULE-NS]), so one map
/// over every module is the right shape.
fn collect_type_aliases(m: &grasm_syntax::ast::Module, out: &mut HashMap<String, TypeExpr>) {
    use grasm_syntax::ast::TypeBody;
    for d in &m.decls {
        if let Decl::Type(td) = d {
            if let TypeBody::Alias(t) = &td.body {
                out.insert(td.name.name.clone(), t.clone());
            }
        }
    }
}

/// Every effect row reachable from each declared type's own body.
///
/// Two passes, because a type may name another: the first reads the rows
/// written *directly* in each declaration, the second propagates along the
/// names they mention until nothing changes. A fixpoint rather than recursion,
/// so a self-referential type — `type Node = { next: Option[Node] }`, the
/// ordinary shape — terminates.
/// Resolves each effect operation's declared result into the row it carries.
///
/// Deferred until the alias and type-row tables exist, since a result written
/// `-> Cb` or `-> Box[Cb]` says nothing until those are built.
fn settle_op_rows(ctx: &mut Ctx) {
    let pending = std::mem::take(&mut ctx.pending_op_rets);
    for (key, ret) in pending {
        if let Some(row) = declared_row_within(&ret, &ctx.type_aliases, &ctx.type_rows) {
            ctx.op_rows.insert(key, row);
        }
    }
}

fn collect_type_rows(
    files: &[ModuleView],
    aliases: &HashMap<String, TypeExpr>,
) -> HashMap<String, BTreeSet<String>> {
    use grasm_syntax::ast::TypeBody;
    let mut own: HashMap<String, BTreeSet<String>> = HashMap::new();
    let mut mentions: HashMap<String, BTreeSet<String>> = HashMap::new();
    for f in files {
        for d in &f.module.decls {
            let Decl::Type(td) = d else {
                continue;
            };
            let parts: Vec<&TypeExpr> = match &td.body {
                TypeBody::Struct(fields) => fields.iter().map(|f| &f.ty).collect(),
                TypeBody::Sum(variants) => variants
                    .iter()
                    .flat_map(|v| v.fields.iter().map(|f| &f.ty))
                    .collect(),
                TypeBody::Alias(t) => vec![t],
            };
            let e_own = own.entry(td.name.name.clone()).or_default();
            for t in &parts {
                if let Some(r) = declared_row_shallow(t, aliases, 0) {
                    e_own.extend(r);
                }
            }
            let e_names = mentions.entry(td.name.name.clone()).or_default();
            for t in &parts {
                collect_type_names(t, aliases, e_names, 0);
            }
        }
    }
    // Propagate. Bounded by the number of declarations, since each round that
    // changes nothing stops the loop and each name can only be added once.
    for _ in 0..own.len() + 1 {
        let mut changed = false;
        let names: Vec<String> = own.keys().cloned().collect();
        for n in names {
            let from: BTreeSet<String> = mentions
                .get(&n)
                .into_iter()
                .flatten()
                .filter(|m| **m != n)
                .filter_map(|m| own.get(m).cloned())
                .flatten()
                .collect();
            let e = own.entry(n).or_default();
            let before = e.len();
            e.extend(from);
            changed |= e.len() != before;
        }
        if !changed {
            break;
        }
    }
    own
}

/// Every declared type name a written type mentions, aliases followed.
fn collect_type_names(
    te: &TypeExpr,
    aliases: &HashMap<String, TypeExpr>,
    out: &mut BTreeSet<String>,
    depth: usize,
) {
    // `type A = [A]` is a name that stands for a shape holding itself. Each
    // step through it resolves one alias and finds another, so an unbounded
    // walk here overflowed the process stack and aborted the whole toolchain
    // with exit 134 and no diagnostic — including a consumer's, when the line
    // was in a dependency. [G-NEST-LIMIT]: exceeding a cap is a diagnostic,
    // never a crash. The declaration is refused elsewhere; this pass only has
    // to stop.
    if depth > MAX_ALIAS_DEPTH {
        return;
    }
    match &resolve_alias(te, aliases, 0) {
        TypeExpr::Fn { params, ret, .. } => {
            for p in params {
                collect_type_names(p, aliases, out, depth + 1);
            }
            collect_type_names(ret, aliases, out, depth + 1);
        }
        TypeExpr::List(inner, _) | TypeExpr::Ref(inner, _) => {
            collect_type_names(inner, aliases, out, depth + 1)
        }
        TypeExpr::Fallible(a, b, _) => {
            collect_type_names(a, aliases, out, depth + 1);
            collect_type_names(b, aliases, out, depth + 1);
        }
        TypeExpr::Tuple(items, _) | TypeExpr::Union(items, _) => {
            for i in items {
                collect_type_names(i, aliases, out, depth + 1);
            }
        }
        TypeExpr::Name { path, args, .. } => {
            if let Some(seg) = path.segments.last() {
                out.insert(seg.name.clone());
            }
            for a in args {
                collect_type_names(a, aliases, out, depth + 1);
            }
        }
    }
}

/// The rows written *directly* inside a type, without following a name to
/// another declaration. Used to seed the fixpoint above.
fn declared_row_shallow(
    te: &TypeExpr,
    aliases: &HashMap<String, TypeExpr>,
    depth: usize,
) -> Option<BTreeSet<String>> {
    // Bounded for the same reason as `collect_type_names`.
    if depth > MAX_ALIAS_DEPTH {
        return None;
    }
    match &resolve_alias(te, aliases, 0) {
        TypeExpr::Fn { effects, .. } => Some(effects.iter().map(|p| p.dotted()).collect()),
        TypeExpr::List(inner, _) | TypeExpr::Ref(inner, _) => {
            declared_row_shallow(inner, aliases, depth + 1)
        }
        TypeExpr::Fallible(a, b, _) => union_rows(
            declared_row_shallow(a, aliases, depth + 1),
            declared_row_shallow(b, aliases, depth + 1),
        ),
        TypeExpr::Tuple(items, _) | TypeExpr::Union(items, _) => {
            let mut found: Option<BTreeSet<String>> = None;
            for i in items {
                found = union_rows(found, declared_row_shallow(i, aliases, depth + 1));
            }
            found
        }
        TypeExpr::Name { args, .. } => {
            let mut found: Option<BTreeSet<String>> = None;
            for a in args {
                found = union_rows(found, declared_row_shallow(a, aliases, depth + 1));
            }
            found
        }
    }
}

/// Harvests the rows every function type in one module declares.
fn harvest_module(
    m: &grasm_syntax::ast::Module,
    aliases: &HashMap<String, TypeExpr>,
    field_rows: &mut HashMap<String, BTreeSet<String>>,
    elem_rows: &mut BTreeSet<String>,
) {
    use grasm_syntax::ast::TypeBody;
    for d in &m.decls {
        match d {
            Decl::Type(td) => match &td.body {
                TypeBody::Struct(fields) => {
                    for f in fields {
                        harvest_rows_at(
                            &f.ty,
                            Some(&f.name.name),
                            aliases,
                            field_rows,
                            elem_rows,
                            0,
                        );
                    }
                }
                TypeBody::Sum(variants) => {
                    for v in variants {
                        for f in &v.fields {
                            harvest_rows_at(
                                &f.ty,
                                Some(&f.name.name),
                                aliases,
                                field_rows,
                                elem_rows,
                                0,
                            );
                        }
                    }
                }
                TypeBody::Alias(t) => harvest_rows_at(t, None, aliases, field_rows, elem_rows, 0),
            },
            Decl::Fn(fd) => {
                for p in &fd.params {
                    harvest_rows_at(&p.ty, None, aliases, field_rows, elem_rows, 0);
                }
                if let Some(r) = &fd.ret {
                    harvest_rows_at(r, None, aliases, field_rows, elem_rows, 0);
                }
            }
            _ => {}
        }
    }
}

impl Ctx<'_> {
    /// The row the type checker gave this expression, when it is a function
    /// value it could type.
    fn value_row_of(&self, e: &Expr) -> Option<&BTreeSet<String>> {
        let span = e.span();
        self.value_rows.get(&(span.start, span.end))
    }
}

fn contribute(qual: &str, active: &[String], ctx: &Ctx, out: &mut BTreeSet<String>) {
    if let Some(row) = ctx.rows.get(qual) {
        for e in row {
            if !active.contains(e) {
                out.insert(e.clone());
            }
        }
    }
}

fn walk_block(
    b: &Block,
    current: &str,
    active: &mut Vec<String>,
    ctx: &Ctx,
    fnb: &FnBindings,
    out: &mut BTreeSet<String>,
) {
    for s in &b.stmts {
        walk_stmt(s, current, active, ctx, fnb, out);
    }
}

fn walk_stmt(
    s: &Stmt,
    current: &str,
    active: &mut Vec<String>,
    ctx: &Ctx,
    fnb: &FnBindings,
    out: &mut BTreeSet<String>,
) {
    match s {
        Stmt::Let { init, .. } | Stmt::LetTuple { init, .. } => {
            walk_expr(init, current, active, ctx, fnb, out)
        }
        Stmt::Assign { target, value, .. } => {
            walk_expr(target, current, active, ctx, fnb, out);
            walk_expr(value, current, active, ctx, fnb, out);
        }
        Stmt::Expr(e) => walk_expr(e, current, active, ctx, fnb, out),
        Stmt::Return(v, _) => {
            if let Some(e) = v {
                walk_expr(e, current, active, ctx, fnb, out);
            }
        }
        Stmt::Break(_) | Stmt::Continue(_) => {}
        Stmt::While { cond, body, .. } => {
            walk_expr(cond, current, active, ctx, fnb, out);
            walk_block(body, current, active, ctx, fnb, out);
        }
        Stmt::For { iter, body, .. } => {
            walk_expr(iter, current, active, ctx, fnb, out);
            walk_block(body, current, active, ctx, fnb, out);
        }
        Stmt::Parallel { body, .. } => {
            // Structured concurrency is the `async` effect.
            if !active.iter().any(|a| a == ASYNC) {
                out.insert(ASYNC.to_string());
            }
            walk_block(body, current, active, ctx, fnb, out);
        }
        Stmt::Spawn { body, .. } => {
            if !active.iter().any(|a| a == ASYNC) {
                out.insert(ASYNC.to_string());
            }
            walk_block(body, current, active, ctx, fnb, out);
        }
        Stmt::With {
            effect,
            handler,
            body,
            ..
        } => {
            walk_expr(handler, current, active, ctx, fnb, out);
            // A handler written right here has just been walked. One that
            // arrived from somewhere else — a parameter, a variable, a list
            // element — has not, and its operations run *here*.
            if !matches!(handler, Expr::StructLit { .. }) {
                // Handlers written in *this* package. One written by a
                // consumer runs on the consumer's authority — it is charged
                // where it was written, and charging it here as well made a
                // library's ceiling a statement about somebody else's code.
                let here = ctx.package_of(current);
                for ((eff, module), row) in &ctx.handler_rows {
                    if eff != &effect.dotted() || ctx.package_of(module) != here {
                        continue;
                    }
                    for e in row {
                        if !active.contains(e) {
                            out.insert(e.clone());
                        }
                    }
                }
            }
            active.push(effect.dotted());
            walk_block(body, current, active, ctx, fnb, out);
            active.pop();
        }
    }
}

fn walk_expr(
    e: &Expr,
    current: &str,
    active: &mut Vec<String>,
    ctx: &Ctx,
    fnb: &FnBindings,
    out: &mut BTreeSet<String>,
) {
    // A *value* of function type is the permission to call it
    // ([T-FN-VALUE-ROW]), and the checker knows the row of every one it typed
    // — including the ones that are not names: `o ?? dflt`, a block's tail, a
    // branch that merges two. A closure literal is excluded: its own body is
    // walked where it is written, and a handler's operations are charged to
    // whoever wrote the handler ([E-HANDLER-OWN-ROW]), not to whoever installs
    // it.
    if !matches!(e, Expr::Closure { .. }) {
        if let Some(row) = ctx.value_row_of(e) {
            out.extend(row.iter().filter(|x| !active.contains(x)).cloned());
        }
    }
    match e {
        Expr::Int(..) | Expr::Float(..) | Expr::Bool(..) => {}
        // A bare mention of a C function is a reference to it, and holding one
        // is the same permission as calling it.
        Expr::Ident(id) => {
            if ctx.externs.contains(&format!("{current}::{}", id.name))
                && !active.iter().any(|a| a == IO)
            {
                out.insert(IO.to_string());
            }
            // A named function mentioned as a *value* carries its own row.
            //
            // This is the rule already applied to a declared C function —
            // holding one is the permission to call it — and it has to hold
            // for every function, because handing one to something that will
            // call it is how the effect actually happens. Without it,
            // `[1, 2].map(shout)` inside a `/ {}` function typechecked and
            // printed: `map`'s parameter is unconstrained by design, so the
            // row had nowhere else to come from. That defeated the declared
            // row, [T-PAR-MAP-PURE] one hop away from `par_map`'s own check,
            // [E-HANDLER-MISSING]'s "well-typed programs never reach" backstop,
            // and a package's `capabilities = []` ceiling.
            if !fnb.shadowed(&id.name, id.span.start) {
                if let Some(qual) = ctx.resolve_call(current, &id.name) {
                    contribute(&qual, active, ctx, out);
                }
            }
            if let Some(row) = ctx.value_row_of(e) {
                out.extend(row.iter().filter(|x| !active.contains(x)).cloned());
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(inner) = p {
                    walk_expr(inner, current, active, ctx, fnb, out);
                }
            }
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                walk_expr(i, current, active, ctx, fnb, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                walk_expr(k, current, active, ctx, fnb, out);
                walk_expr(v, current, active, ctx, fnb, out);
            }
        }
        Expr::StructLit { base, fields, .. } => {
            if let Some(b) = base {
                walk_expr(b, current, active, ctx, fnb, out);
            }
            for (_, v) in fields {
                walk_expr(v, current, active, ctx, fnb, out);
            }
        }
        Expr::Call { callee, args, .. } => {
            if let Expr::Ident(id) = &**callee {
                // Every effect in the builtin's row. This named `io`, `net`
                // and `proc` one by one, so a row the table gave `async` was
                // dropped here -- a second place that knew about effects.
                for effect in crate::builtins::row_of(&id.name) {
                    if !active.iter().any(|a| a == effect) {
                        out.insert((*effect).to_string());
                    }
                }
                // A C function's effects are unknowable, so it performs `io`.
                if ctx.externs.contains(&format!("{current}::{}", id.name))
                    && !active.iter().any(|a| a == IO)
                {
                    out.insert(IO.to_string());
                }
                // A local of that name is a different thing, and scope
                // decides — the mention arm has always said so and the call
                // arm did not, so a *parameter* spelled like a private helper
                // was charged that helper's row: a `capabilities = []`
                // package broke in every consumer, and `par_map`'s purity
                // proof failed, over one parameter's spelling
                // ([T-FN-VALUE-ROW]).
                let shadowed = fnb.shadowed(&id.name, id.span.start);
                if let (false, Some(qual)) = (shadowed, ctx.resolve_call(current, &id.name)) {
                    contribute(&qual, active, ctx, out);
                } else if let Some(row) = ctx.value_row_of(callee) {
                    // The checker typed the callee, so the row is on its type
                    // and no binder has to be modelled: a `match` payload, a
                    // tuple destructuring and a closure parameter all arrive
                    // here already carrying it.
                    out.extend(row.iter().filter(|x| !active.contains(x)).cloned());
                }
            } else if let Some(row) = ctx.value_row_of(callee) {
                out.extend(row.iter().filter(|e| !active.contains(e)).cloned());
                walk_expr(callee, current, active, ctx, fnb, out);
            } else {
                walk_expr(callee, current, active, ctx, fnb, out);
            }
            for a in args {
                walk_expr(a, current, active, ctx, fnb, out);
            }
        }
        Expr::MethodCall {
            recv, name, args, ..
        } => {
            // What the checker says this call reaches, where the callee is not
            // an expression of its own: `t.0(1)`, `b.f(1)`.
            if let Some(row) = ctx.callee_rows.get(&(e.span().start, e.span().end)) {
                out.extend(row.iter().filter(|x| !active.contains(x)).cloned());
                walk_expr(recv, current, active, ctx, fnb, out);
                for a in args {
                    walk_expr(a, current, active, ctx, fnb, out);
                }
                return;
            }
            // A method an `impl` or an actor provides is a function like any
            // other, and the caller performs what it performs. Nothing said
            // which one the call reached: `t.told()` was charged nothing, and
            // an effect nobody handles stopped the program as it ran
            // ([T-EFFECT-ROW], [T-EFFECT-DISCHARGE]).
            if let Some(qual) = ctx.impl_callees.get(&(e.span().start, e.span().end)) {
                contribute(qual, active, ctx, out);
                walk_expr(recv, current, active, ctx, fnb, out);
                for a in args {
                    walk_expr(a, current, active, ctx, fnb, out);
                }
                return;
            }
            // Whether the receiver named a *module* and this was therefore
            // already charged as a cross-module call. `tr.finish(s)` is one
            // call, and the UFCS branch below must not charge it a second time
            // against a local function that merely shares the bare name —
            // which made `only_trace`, calling the pure `tr.finish`, perform
            // whatever a local `finish` performed (F83).
            let mut resolved_qualified = false;
            if let Expr::Ident(tid) = &**recv {
                // A binding of that name is a different thing, and scope
                // decides — the rule [T-FN-VALUE-ROW] already states for a
                // function name, which an effect name and a module alias need
                // for the same reason. A parameter spelled like an imported
                // module took the *module function's* row at
                // `binding.field(x)`: an `io` field looked pure inside a
                // `capabilities = []` package, and a pure one was charged an
                // unreachable private helper's `io` and failed the build.
                // A parameter spelled like an effect demanded a handler for
                // an effect the body never performs.
                let shadowed = fnb.shadowed(&tid.name, tid.span.start);
                if !shadowed && ctx.effect_names.contains(&tid.name) {
                    let ename = tid.name.clone();
                    if !active.contains(&ename) {
                        out.insert(ename);
                    }
                } else if let (false, Some(qual)) = (
                    shadowed,
                    ctx.resolve_qualified(current, &tid.name, &name.name),
                ) {
                    // Cross-module call `utils.helper(...)`.
                    contribute(&qual, active, ctx, out);
                    resolved_qualified = true;
                } else {
                    walk_expr(recv, current, active, ctx, fnb, out);
                }
            } else {
                walk_expr(recv, current, active, ctx, fnb, out);
            }
            // UFCS / callback-taking builtin: same-module named fn contributes.
            //
            // A C function reached this way is the same call ([L-UFCS]), and
            // it is not in `rows` — so `n.labs()` charged nothing while
            // `labs(n)` charged `io`, and a package declaring
            // `capabilities = ["unsafe"]` was reported as reaching no `io`
            // while its binary called libc. The `unsafe` half of
            // [T-UNSAFE-UFCS] was gated; the `io` half was not.
            if resolved_qualified {
                // Already charged, to the function the module actually names.
            } else if ctx.externs.contains(&format!("{current}::{}", name.name)) {
                out.insert(IO.to_string());
                out.insert(UNSAFE.to_string());
            } else if let Some(qual) = ctx.resolve_call(current, &name.name) {
                contribute(&qual, active, ctx, out);
            }
            // A call of a function held in a field of that name
            // ([T-FIELD-CALL]) is answered by `callee_rows` at the top of this
            // arm: the checker resolved the field's type, which is keyed to
            // *this* struct rather than to every type with a field of the same
            // name.
            for a in args {
                walk_expr(a, current, active, ctx, fnb, out);
            }
        }
        // Reading a function out of a field or a tuple component is the same
        // permission as naming one ([T-FN-VALUE-ROW]) — `xs.map(p.0)` hands
        // it to something that will call it.
        Expr::Field { recv, name, .. } => {
            // `lib.shout` as a value is the same permission as naming it
            // unqualified: whoever receives it can call it. Charged only for
            // the bare spelling, one `import` emptied the row, and with it
            // the `/ {}` check, [T-PAR-MAP-PURE], [T-REGION-FOREIGN] and the
            // capability ceiling.
            let mut qualified = false;
            if let Expr::Ident(alias) = &**recv {
                let shadowed = fnb.shadowed(&alias.name, alias.span.start);
                if let Some(target) = (!shadowed)
                    .then(|| ctx.imports.get(current).and_then(|m| m.get(&alias.name)))
                    .flatten()
                {
                    if ctx.externs.contains(&format!("{target}::{}", name.name)) {
                        out.insert(IO.to_string());
                        out.insert(UNSAFE.to_string());
                        qualified = true;
                    } else if let Some(qual) =
                        ctx.resolve_qualified(current, &alias.name, &name.name)
                    {
                        contribute(&qual, active, ctx, out);
                        qualified = true;
                    }
                }
            }
            if !qualified {
                walk_expr(recv, current, active, ctx, fnb, out);
            }
        }
        Expr::Index { recv, index, .. } => {
            walk_expr(recv, current, active, ctx, fnb, out);
            walk_expr(index, current, active, ctx, fnb, out);
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => {
            walk_expr(expr, current, active, ctx, fnb, out)
        }
        Expr::Binary { lhs, rhs, .. } => {
            walk_expr(lhs, current, active, ctx, fnb, out);
            walk_expr(rhs, current, active, ctx, fnb, out);
        }
        Expr::Range { start, end, .. } => {
            walk_expr(start, current, active, ctx, fnb, out);
            walk_expr(end, current, active, ctx, fnb, out);
        }
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            walk_expr(cond, current, active, ctx, fnb, out);
            walk_block(then_block, current, active, ctx, fnb, out);
            if let Some(eb) = else_branch {
                match &**eb {
                    ElseBranch::Else(b) => walk_block(b, current, active, ctx, fnb, out),
                    ElseBranch::ElseIf(e) => walk_expr(e, current, active, ctx, fnb, out),
                }
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            walk_expr(scrutinee, current, active, ctx, fnb, out);
            for arm in arms {
                if let Some(g) = &arm.guard {
                    walk_expr(g, current, active, ctx, fnb, out);
                }
                walk_expr(&arm.body, current, active, ctx, fnb, out);
            }
        }
        Expr::Block(b) => walk_block(b, current, active, ctx, fnb, out),
        // Tier 3 is a capability, not just a syntax. A package containing an
        // `unsafe` block declares `unsafe` in its manifest or fails to build,
        // which is what makes it visible to — and refusable by — everyone
        // downstream: your JSON parser cannot quietly contain one.
        // A region performs whatever its body performs; it is a scope, not
        // a capability.
        Expr::Region(b) => walk_block(b, current, active, ctx, fnb, out),
        Expr::Unsafe(b) => {
            out.insert(UNSAFE.to_string());
            walk_block(b, current, active, ctx, fnb, out);
        }
        Expr::Closure { body, .. } => walk_expr(body, current, active, ctx, fnb, out),
    }
}

/// Where each effect is *directly* performed, one representative site each.
///
/// The capability ceiling reports which effects a package exceeds and used to
/// stop there — so a `capabilities = []` package that printed somewhere told
/// you only that it printed. Finding the `print` was then a manual search of
/// the package. This answers "where", for the effects that have a syntactic
/// site: an `io` builtin, a C function, an `unsafe` block, an effect
/// operation. An effect reaching a package only through a call it makes has
/// no site of its own and is left out; the message falls back to naming it.
pub fn effect_sites(program: &crate::loader::Program) -> HashMap<String, String> {
    let mut out: HashMap<String, String> = HashMap::new();
    for file in &program.files {
        let externs: HashSet<String> = file
            .module
            .decls
            .iter()
            .filter_map(|d| match d {
                Decl::Extern(x) => Some(x.name.name.clone()),
                _ => None,
            })
            .collect();
        let effect_names: HashSet<String> = file
            .module
            .decls
            .iter()
            .filter_map(|d| match d {
                Decl::Effect(e) => Some(e.name.name.clone()),
                _ => None,
            })
            .collect();
        // Rendered the same way every other diagnostic is: a path, a line,
        // and a column. A byte offset into a virtual span space is not a
        // place anyone can go and look at.
        let mut note = |name: &str, span: Span| {
            out.entry(name.to_string()).or_insert_with(|| {
                let off = span.start.saturating_sub(file.base) as usize;
                let upto = &file.src[..off.min(file.src.len())];
                let line = upto.matches('\n').count() + 1;
                let col = upto
                    .rsplit('\n')
                    .next()
                    .map_or(1, |l| l.chars().count() + 1);
                format!("{}:{line}:{col}", file.path)
            });
        };
        for decl in &file.module.decls {
            let Decl::Fn(f) = decl else { continue };
            if f.is_export {
                note(UNSAFE, f.name.span);
            }
            let mut sites: Vec<(String, Span)> = Vec::new();
            site_block(&f.body, &externs, &effect_names, &mut sites);
            for (n, sp) in sites {
                note(&n, sp);
            }
        }
    }
    out
}

fn site_block(
    b: &Block,
    externs: &HashSet<String>,
    effects: &HashSet<String>,
    out: &mut Vec<(String, Span)>,
) {
    for s in &b.stmts {
        match s {
            Stmt::Let { init, .. } => site_expr(init, externs, effects, out),
            Stmt::Assign { value, .. } => site_expr(value, externs, effects, out),
            Stmt::Return(Some(e), _) | Stmt::Expr(e) => site_expr(e, externs, effects, out),
            Stmt::While { body, cond, .. } => {
                site_expr(cond, externs, effects, out);
                site_block(body, externs, effects, out);
            }
            Stmt::For { body, iter, .. } => {
                site_expr(iter, externs, effects, out);
                site_block(body, externs, effects, out);
            }
            Stmt::With { body, .. } => site_block(body, externs, effects, out),
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                site_block(body, externs, effects, out)
            }
            _ => {}
        }
    }
}

fn site_expr(
    e: &Expr,
    externs: &HashSet<String>,
    effects: &HashSet<String>,
    out: &mut Vec<(String, Span)>,
) {
    match e {
        Expr::Call { callee, args, span } => {
            if let Expr::Ident(id) = &**callee {
                // Every row, not just `io`. This recorded only `io` sites, so a
                // package refused for performing `net` was told *that* and not
                // *where* — the diagnostic lost its one actionable line. Same
                // root cause as F35: a second place that knew about effects.
                for effect in crate::builtins::row_of(&id.name) {
                    out.push(((*effect).to_string(), *span));
                }
                if externs.contains(&id.name) {
                    out.push((IO.to_string(), *span));
                    out.push((UNSAFE.to_string(), *span));
                }
            }
            site_expr(callee, externs, effects, out);
            for a in args {
                site_expr(a, externs, effects, out);
            }
        }
        Expr::MethodCall {
            recv,
            name,
            args,
            span,
        } => {
            if let Expr::Ident(tid) = &**recv {
                if effects.contains(&tid.name) {
                    out.push((tid.name.clone(), *span));
                }
            }
            // A load, store or atomic on an address. Only for *where* the
            // ceiling message points, so the names alone are enough: the
            // checker charges the row, at the call, by the receiver's type.
            if ["load_", "store_", "atomic_"]
                .iter()
                .any(|p| name.name.starts_with(p))
                && crate::mem::method(&name.name).is_some()
            {
                out.push((MEM.to_string(), *span));
            }
            site_expr(recv, externs, effects, out);
            for a in args {
                site_expr(a, externs, effects, out);
            }
        }
        Expr::Unsafe(b) => {
            out.push((UNSAFE.to_string(), b.span));
            site_block(b, externs, effects, out);
        }
        Expr::Block(b) | Expr::Region(b) => site_block(b, externs, effects, out),
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            site_expr(cond, externs, effects, out);
            site_block(then_block, externs, effects, out);
            if let Some(eb) = else_branch {
                match &**eb {
                    ElseBranch::Else(b) => site_block(b, externs, effects, out),
                    ElseBranch::ElseIf(inner) => site_expr(inner, externs, effects, out),
                }
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            site_expr(scrutinee, externs, effects, out);
            for a in arms {
                site_expr(&a.body, externs, effects, out);
            }
        }
        Expr::Closure { body, .. } => site_expr(body, externs, effects, out),
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => site_expr(expr, externs, effects, out),
        Expr::Field { recv, .. } => site_expr(recv, externs, effects, out),
        Expr::Binary { lhs, rhs, .. } => {
            site_expr(lhs, externs, effects, out);
            site_expr(rhs, externs, effects, out);
        }
        Expr::Index { recv, index, .. } => {
            site_expr(recv, externs, effects, out);
            site_expr(index, externs, effects, out);
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for i in items {
                site_expr(i, externs, effects, out);
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                site_expr(k, externs, effects, out);
                site_expr(v, externs, effects, out);
            }
        }
        Expr::Str(pieces, _) => {
            for p in pieces {
                if let StrPiece::Expr(inner) = p {
                    site_expr(inner, externs, effects, out);
                }
            }
        }
        _ => {}
    }
}
