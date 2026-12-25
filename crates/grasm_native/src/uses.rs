//! What a piece of syntax does with the variables it names.
//!
//! Several of this backend's optimisations hold something about a variable
//! for a whole loop -- that an index stays inside a buffer, a pointer to a
//! list's elements, the open buffer of a list or a string being filled. Each
//! is sound only while the loop does nothing else with that variable, and each
//! used to find out by a walk of its own that ended in `_ => {}`: what the
//! walk had not been told of -- a map literal, a tuple `let`, a match guard, a
//! range, an `unsafe` block, an `inout` argument, an inner variable of the
//! same name -- it passed over in silence, and the program read a stale
//! length, changed a copy, or read and wrote outside the buffer
//! (docs/known-issues.md).
//!
//! So there is one walk, `expr_parts` and `stmt_parts`, with no wildcard arm:
//! a new kind of node does not compile until it is listed here. And every
//! question is put the other way round: the forms a variable may appear in
//! are named, and any other mention, at any depth, is a refusal.

use grasm_syntax::ast::{Block, ElseBranch, Expr, Ident, Pattern, Stmt, StrPiece};
use std::collections::{BTreeSet, HashMap, HashSet};

/// One thing directly inside an expression or a statement.
#[derive(Clone, Copy)]
pub(crate) enum Part<'a> {
    Expr(&'a Expr),
    Stmt(&'a Stmt),
    /// A name bound here: a `let`, a `for` variable, a pattern, a parameter.
    /// The optimisations look a variable up by its name, so an inner variable
    /// of the same name is one more thing they must not meet.
    Binds(&'a Ident),
}

fn block_parts<'a>(b: &'a Block, f: &mut dyn FnMut(Part<'a>)) {
    for st in &b.stmts {
        f(Part::Stmt(st));
    }
}

fn pattern_parts<'a>(p: &'a Pattern, f: &mut dyn FnMut(Part<'a>)) {
    match p {
        Pattern::Wildcard(_) | Pattern::Int(..) | Pattern::Bool(..) | Pattern::Str(..) => {}
        // Also a variant without fields, which binds nothing: refused with
        // the rest, since the syntax alone does not tell them apart.
        Pattern::Bind(id) => f(Part::Binds(id)),
        Pattern::Variant { fields, .. } => {
            for p in fields {
                pattern_parts(p, f);
            }
        }
        Pattern::Tuple(ps, _) | Pattern::Or(ps, _) => {
            for p in ps {
                pattern_parts(p, f);
            }
        }
    }
}

/// The names a pattern binds, and the variants without fields it names.
pub(crate) fn pattern_names(p: &Pattern) -> Vec<String> {
    let mut out = Vec::new();
    pattern_parts(p, &mut |q| bound(q, &mut out));
    out
}

/// Everything directly inside `e`, in the order it is written.
pub(crate) fn expr_parts<'a>(e: &'a Expr, f: &mut dyn FnMut(Part<'a>)) {
    match e {
        Expr::Int(..) | Expr::Float(..) | Expr::Bool(..) | Expr::Ident(_) => {}
        Expr::Str(pieces, _) => {
            for p in pieces {
                match p {
                    StrPiece::Text(_) => {}
                    StrPiece::Expr(x) => f(Part::Expr(x)),
                }
            }
        }
        Expr::List(items, _) | Expr::Tuple(items, _) => {
            for x in items {
                f(Part::Expr(x));
            }
        }
        Expr::Map(entries, _) => {
            for (k, v) in entries {
                f(Part::Expr(k));
                f(Part::Expr(v));
            }
        }
        Expr::StructLit { base, fields, .. } => {
            if let Some(b) = base {
                f(Part::Expr(b));
            }
            for (_, v) in fields {
                f(Part::Expr(v));
            }
        }
        Expr::Call { callee, args, .. } => {
            f(Part::Expr(callee));
            for a in args {
                f(Part::Expr(a));
            }
        }
        Expr::MethodCall { recv, args, .. } => {
            f(Part::Expr(recv));
            for a in args {
                f(Part::Expr(a));
            }
        }
        Expr::Field { recv, .. } => f(Part::Expr(recv)),
        Expr::Index { recv, index, .. } => {
            f(Part::Expr(recv));
            f(Part::Expr(index));
        }
        Expr::Unary { expr, .. } | Expr::Try { expr, .. } => f(Part::Expr(expr)),
        Expr::Binary { lhs, rhs, .. } => {
            f(Part::Expr(lhs));
            f(Part::Expr(rhs));
        }
        Expr::Range { start, end, .. } => {
            f(Part::Expr(start));
            f(Part::Expr(end));
        }
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            f(Part::Expr(cond));
            block_parts(then_block, f);
            match else_branch.as_deref() {
                Some(ElseBranch::Else(b)) => block_parts(b, f),
                Some(ElseBranch::ElseIf(x)) => f(Part::Expr(x)),
                None => {}
            }
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            f(Part::Expr(scrutinee));
            for a in arms {
                pattern_parts(&a.pattern, f);
                if let Some(g) = &a.guard {
                    f(Part::Expr(g));
                }
                f(Part::Expr(&a.body));
            }
        }
        Expr::Block(b) | Expr::Region(b) | Expr::Unsafe(b) => block_parts(b, f),
        Expr::Closure { params, body, .. } => {
            for p in params {
                f(Part::Binds(p));
            }
            f(Part::Expr(body));
        }
    }
}

/// Everything directly inside `st`, in the order it is written.
pub(crate) fn stmt_parts<'a>(st: &'a Stmt, f: &mut dyn FnMut(Part<'a>)) {
    match st {
        Stmt::Let { name, init, .. } => {
            f(Part::Binds(name));
            f(Part::Expr(init));
        }
        Stmt::LetTuple { names, init, .. } => {
            for n in names {
                f(Part::Binds(n));
            }
            f(Part::Expr(init));
        }
        Stmt::Assign { target, value, .. } => {
            f(Part::Expr(target));
            f(Part::Expr(value));
        }
        Stmt::Expr(e) | Stmt::Return(Some(e), _) => f(Part::Expr(e)),
        Stmt::Return(None, _) | Stmt::Break(_) | Stmt::Continue(_) => {}
        Stmt::While { cond, body, .. } => {
            f(Part::Expr(cond));
            block_parts(body, f);
        }
        Stmt::For {
            var, iter, body, ..
        } => {
            f(Part::Binds(var));
            f(Part::Expr(iter));
            block_parts(body, f);
        }
        Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => block_parts(body, f),
        Stmt::With { handler, body, .. } => {
            f(Part::Expr(handler));
            block_parts(body, f);
        }
    }
}

fn parts<'a>(p: Part<'a>, f: &mut dyn FnMut(Part<'a>)) {
    match p {
        Part::Expr(e) => expr_parts(e, f),
        Part::Stmt(s) => stmt_parts(s, f),
        Part::Binds(_) => {}
    }
}

/// Every name in `p`, read, written or bound, at any depth, closures' bodies
/// included.
pub(crate) fn each_name<'a>(p: Part<'a>, f: &mut dyn FnMut(&'a str)) {
    match p {
        Part::Expr(Expr::Ident(id)) => f(&id.name),
        Part::Binds(id) => f(&id.name),
        Part::Expr(_) | Part::Stmt(_) => {}
    }
    parts(p, &mut |q| each_name(q, f));
}

/// Every name `p` mentions, in order, and not the ones it binds.
pub(crate) fn idents(p: Part<'_>, out: &mut Vec<String>) {
    if let Part::Expr(Expr::Ident(id)) = p {
        out.push(id.name.clone());
    }
    parts(p, &mut |q| idents(q, out));
}

/// Every method `p` calls by name, at any depth, and the place of the call.
pub(crate) fn methods(p: Part<'_>, out: &mut Vec<(String, (u32, u32))>) {
    if let Part::Expr(Expr::MethodCall { name, span, .. }) = p {
        out.push((name.name.clone(), (span.start, span.end)));
    }
    parts(p, &mut |q| methods(q, out));
}

/// Every name `p` binds, at any depth.
pub(crate) fn bound(p: Part<'_>, out: &mut Vec<String>) {
    if let Part::Binds(n) = p {
        out.push(n.name.clone());
    }
    parts(p, &mut |q| bound(q, out));
}

/// Every binding in `p`, at any depth, and the variants without fields its
/// patterns name.
pub(crate) fn each_binding<'a>(p: Part<'a>, f: &mut dyn FnMut(&'a Ident)) {
    if let Part::Binds(id) = p {
        f(id);
    }
    parts(p, &mut |q| each_binding(q, f));
}

/// Every name read or written in `p`, at any depth, and not those it binds.
pub(crate) fn each_ident<'a>(p: Part<'a>, f: &mut dyn FnMut(&'a Ident)) {
    if let Part::Expr(Expr::Ident(id)) = p {
        f(id);
    }
    parts(p, &mut |q| each_ident(q, f));
}

/// Whether `p` names `name` anywhere inside it.
pub(crate) fn mentions(p: Part<'_>, name: &str) -> bool {
    let mut found = false;
    each_name(p, &mut |n| found |= n == name);
    found
}

/// The variable a place starts from: `xs` for `xs`, `xs.f` and `xs[i].f[j]`.
fn root(e: &Expr) -> Option<&str> {
    let mut e = e;
    loop {
        match e {
            Expr::Ident(id) => return Some(&id.name),
            Expr::Field { recv, .. } | Expr::Index { recv, .. } => e = recv,
            _ => return None,
        }
    }
}

fn is_ident(e: &Expr, name: &str) -> bool {
    matches!(e, Expr::Ident(id) if id.name == name)
}

/// What the program's own functions may do to what they are handed.
pub(crate) struct Calls<'c> {
    /// Whether the function called by this name may write its argument at this
    /// position. True of any function not known.
    pub writes_arg: &'c dyn Fn(&str, usize) -> bool,
    /// Whether a method by this name only reads its receiver and its
    /// arguments: a built-in that is not one of `MUTATING_METHODS`, in a
    /// program that declares no function of that name.
    pub reads_only: &'c dyn Fn(&str) -> bool,
}

/// Whether no call in `e` itself, apart from what is inside it, may write a
/// place that starts from `name`.
fn call_keeps(e: &Expr, name: &str, calls: &Calls<'_>) -> bool {
    let at_name = |a: &Expr| root(a) == Some(name);
    match e {
        Expr::Call { callee, args, .. } => args.iter().enumerate().all(|(i, a)| {
            !at_name(a) || matches!(&**callee, Expr::Ident(f) if !(calls.writes_arg)(&f.name, i))
        }),
        Expr::MethodCall {
            recv,
            name: m,
            args,
            ..
        } => {
            (!at_name(recv) && !args.iter().any(at_name))
                || (calls.reads_only)(&m.name)
                // `out.push(i)`: the built-in writes its receiver alone. A
                // program's own `push` is met only on a type that has none.
                || (m.name == "push" && !at_name(recv) && args.len() == 1)
        }
        _ => true,
    }
}

/// Whether `p` leaves the variable `name` with the value it has.
///
/// It may be read, anywhere but in a closure, a `spawn`, a `parallel` or a
/// `with`; it may be handed to a call that does not take it `inout`, and be
/// the receiver of a method that only reads. An assignment to it or into it,
/// any other call, and another variable of the same name are refusals.
pub(crate) fn keeps_value(p: Part<'_>, name: &str, calls: &Calls<'_>) -> bool {
    if !mentions(p, name) {
        return true;
    }
    let here = match p {
        Part::Binds(_) => false,
        Part::Stmt(Stmt::Assign { target, .. }) => root(target) != Some(name),
        Part::Stmt(Stmt::Spawn { .. } | Stmt::Parallel { .. } | Stmt::With { .. }) => false,
        Part::Expr(Expr::Closure { .. }) => false,
        Part::Expr(e) => call_keeps(e, name, calls),
        Part::Stmt(_) => true,
    };
    let mut ok = here;
    parts(p, &mut |q| ok = ok && keeps_value(q, name, calls));
    ok
}

/// Every name `p` might change: assigned to or into, bound, the receiver of a
/// method that may write, or an argument (which could be `inout`). A name not
/// in it is left alone for the whole of `p`.
pub(crate) fn changed(p: Part<'_>, reads_only: &dyn Fn(&str) -> bool, out: &mut HashSet<String>) {
    let mut add = |e: &Expr| {
        if let Some(r) = root(e) {
            out.insert(r.to_string());
        }
    };
    match p {
        Part::Binds(n) => {
            out.insert(n.name.clone());
        }
        Part::Stmt(Stmt::Assign { target, .. }) => add(target),
        Part::Expr(Expr::Call { args, .. }) => args.iter().for_each(add),
        Part::Expr(Expr::MethodCall { recv, name, .. }) if !reads_only(&name.name) => add(recv),
        Part::Expr(_) | Part::Stmt(_) => {}
    }
    parts(p, &mut |q| changed(q, reads_only, out));
}

/// Whether evaluating `e` leaves the list bound to `list` as it was, by the
/// forms this names: every part of `e` that mentions it is a plain read or its
/// own `len()`.
pub(crate) fn keeps_list(e: &Expr, list: &str) -> bool {
    if !mentions(Part::Expr(e), list) {
        return true;
    }
    match e {
        Expr::Ident(_) => true,
        Expr::Field { recv, .. } => keeps_list(recv, list),
        Expr::Index { recv, index, .. } => keeps_list(recv, list) && keeps_list(index, list),
        Expr::Binary { lhs, rhs, .. } => keeps_list(lhs, list) && keeps_list(rhs, list),
        Expr::Unary { expr, .. } => keeps_list(expr, list),
        Expr::MethodCall { .. } => own_len(e, list),
        _ => false,
    }
}

/// `list.len()`. A list's own `len` is the built-in, whatever the program
/// declares.
fn own_len(e: &Expr, list: &str) -> bool {
    matches!(e, Expr::MethodCall { recv, name, args, .. }
        if name.name == "len" && args.is_empty() && is_ident(recv, list))
}

/// The lists a loop may hold a pointer into, and what each does.
#[derive(Default)]
pub(crate) struct ListUses {
    /// Read or written by an index somewhere.
    pub indexed: BTreeSet<String>,
    /// Of those, the ones an element of is written.
    pub written: BTreeSet<String>,
    /// Named in any way but `xs[i]`, `xs[i] = v` and `xs.len()`.
    pub refused: BTreeSet<String>,
}

impl ListUses {
    pub fn scan(&mut self, p: Part<'_>, calls: &Calls<'_>) {
        match p {
            Part::Binds(n) => {
                self.refused.insert(n.name.clone());
                return;
            }
            // What a closure or a task holds is a reference of its own, and
            // the loop's writes would go to it too.
            Part::Expr(Expr::Closure { .. }) | Part::Stmt(Stmt::Spawn { .. }) => {
                each_name(p, &mut |n| {
                    self.refused.insert(n.to_string());
                });
                return;
            }
            Part::Expr(Expr::Ident(id)) => {
                self.refused.insert(id.name.clone());
                return;
            }
            Part::Expr(Expr::Index { recv, index, .. }) => {
                if let Expr::Ident(id) = &**recv {
                    self.indexed.insert(id.name.clone());
                    // `v[{ v[1] = 9 1 }]` reads the list as it was before the
                    // index ran; written in place, that is gone.
                    if !keeps_list(index, &id.name) {
                        self.refused.insert(id.name.clone());
                    }
                    self.scan(Part::Expr(index), calls);
                    return;
                }
            }
            Part::Expr(e @ Expr::MethodCall { recv, .. }) => {
                if let Expr::Ident(id) = &**recv {
                    if own_len(e, &id.name) {
                        return;
                    }
                }
            }
            Part::Stmt(Stmt::Assign { target, .. }) => {
                if let (Some(r), false) = (root(target), matches!(target, Expr::Ident(_))) {
                    self.written.insert(r.to_string());
                }
            }
            Part::Expr(_) | Part::Stmt(_) => {}
        }
        // An element handed to a call that may write it: `bump(xs[i])`, or
        // `xs[i].names.push(n)`.
        if let Part::Expr(e) = p {
            let (first, rest): (Option<&Expr>, &[Expr]) = match e {
                Expr::Call { args, .. } => (None, args),
                Expr::MethodCall { recv, args, .. } => (Some(recv), args),
                _ => (None, &[]),
            };
            for a in first.into_iter().chain(rest) {
                if let Some(r) = root(a) {
                    if !call_keeps(e, r, calls) {
                        self.refused.insert(r.to_string());
                    }
                }
            }
        }
        parts(p, &mut |q| self.scan(q, calls));
    }
}

/// The lists a loop only pushes to: `xs.push(v)`, `v` not naming `xs`, and
/// nothing else.
#[derive(Default)]
pub(crate) struct PushUses {
    pub pushed: BTreeSet<String>,
    pub refused: BTreeSet<String>,
}

impl PushUses {
    pub fn scan(&mut self, p: Part<'_>) {
        match p {
            Part::Expr(Expr::MethodCall {
                recv, name, args, ..
            }) if name.name == "push" && args.len() == 1 => {
                if let Expr::Ident(id) = &**recv {
                    self.pushed.insert(id.name.clone());
                    self.scan(Part::Expr(&args[0]));
                    return;
                }
            }
            Part::Expr(Expr::Closure { .. }) | Part::Stmt(Stmt::Spawn { .. }) => {
                each_name(p, &mut |n| {
                    self.refused.insert(n.to_string());
                });
                return;
            }
            Part::Expr(Expr::Ident(id)) => {
                self.refused.insert(id.name.clone());
            }
            Part::Binds(n) => {
                self.refused.insert(n.name.clone());
            }
            Part::Expr(_) | Part::Stmt(_) => {}
        }
        parts(p, &mut |q| self.scan(q));
    }
}

/// The strings a loop does nothing to but append to: `s = s + ..` and
/// `s += ..`, the right side not naming `s`, as statements of the loop or of a
/// loop inside it. An append anywhere else refuses the name with the rest.
#[derive(Default)]
pub(crate) struct AppendUses {
    pub appended: BTreeSet<String>,
    pub refused: BTreeSet<String>,
}

impl AppendUses {
    fn refuse(&mut self, p: Part<'_>) {
        each_name(p, &mut |n| {
            self.refused.insert(n.to_string());
        });
    }

    /// `pieces` is what an assignment appends, if it is an append.
    pub fn scan<'a>(
        &mut self,
        b: &'a Block,
        pieces: &dyn Fn(&'a Stmt) -> Option<(&'a str, Vec<&'a Expr>)>,
    ) {
        for st in &b.stmts {
            match st {
                Stmt::While { cond, body, .. } => {
                    self.refuse(Part::Expr(cond));
                    self.scan(body, pieces);
                }
                Stmt::For {
                    var, iter, body, ..
                } => {
                    self.refuse(Part::Binds(var));
                    self.refuse(Part::Expr(iter));
                    self.scan(body, pieces);
                }
                _ => match pieces(st) {
                    Some((name, rest)) => {
                        self.appended.insert(name.to_string());
                        for e in rest {
                            self.refuse(Part::Expr(e));
                        }
                    }
                    None => self.refuse(Part::Stmt(st)),
                },
            }
        }
    }
}

/// What a name means at one place: where the binding it reads is, and the
/// value that binding was given, when it was a `let` and the value was one
/// asked for. `None` is a name nothing in the function binds.
type Meaning<'a> = Option<(u32, Option<&'a Expr>)>;

/// Which of a function's names stand, where they are read, for a value `want`
/// accepts, bound by `let`: the place and name of each, with that value.
///
/// A table from a name to the value would answer for the whole program: a
/// second `let h` anywhere, in another function or an inner block, and the
/// parameter `h` of a third, all read as the last one written.
///
/// An error names a place that would mean two things, which a name read twice
/// at one place could; nothing is guessed then.
pub(crate) fn let_bound(
    params: &[&Ident],
    body: &Block,
    want: &dyn Fn(&Expr) -> bool,
) -> Result<HashMap<(u32, String), Expr>, u32> {
    let body: Vec<Part<'_>> = body.stmts.iter().map(Part::Stmt).collect();
    let found = meanings(params, &body, want, &|_| true)?;
    Ok(found
        .into_iter()
        .filter_map(|(k, m)| Some((k, m?.1?.clone())))
        .collect())
}

/// For every name read in a function, by its place: where the binding it
/// reads is, or `None` for a name no variable has there. `binds` tells a
/// pattern's variable from a variant without fields.
pub(crate) fn resolved(
    params: &[&Ident],
    body: &[Part<'_>],
    binds: &dyn Fn(&Ident) -> bool,
) -> Result<HashMap<(u32, String), Option<u32>>, u32> {
    let found = meanings(params, body, &|_| false, binds)?;
    Ok(found
        .into_iter()
        .map(|(k, m)| (k, m.map(|(at, _)| at)))
        .collect())
}

fn meanings<'a>(
    params: &[&'a Ident],
    body: &[Part<'a>],
    want: &dyn Fn(&Expr) -> bool,
    binds: &dyn Fn(&Ident) -> bool,
) -> Result<HashMap<(u32, String), Meaning<'a>>, u32> {
    let mut w = Scoped {
        want,
        binds,
        scopes: vec![Vec::new()],
        out: HashMap::new(),
        clash: None,
    };
    for p in params {
        w.bind(p, None);
    }
    w.scoped(|w| {
        for p in body {
            w.part(*p);
        }
    });
    match w.clash {
        Some(at) => Err(at),
        None => Ok(w.out),
    }
}

struct Scoped<'a, 'w> {
    want: &'w dyn Fn(&Expr) -> bool,
    binds: &'w dyn Fn(&Ident) -> bool,
    scopes: Vec<Vec<(&'a str, Meaning<'a>)>>,
    out: HashMap<(u32, String), Meaning<'a>>,
    clash: Option<u32>,
}

impl<'a> Scoped<'a, '_> {
    fn bind(&mut self, id: &'a Ident, init: Option<&'a Expr>) {
        if let Some(scope) = self.scopes.last_mut() {
            scope.push((&id.name, Some((id.span.start, init))));
        }
    }

    fn scoped(&mut self, f: impl FnOnce(&mut Self)) {
        self.scopes.push(Vec::new());
        f(self);
        self.scopes.pop();
    }

    fn block(&mut self, b: &'a Block) {
        self.scoped(|w| {
            for st in &b.stmts {
                w.stmt(st);
            }
        });
    }

    fn rest(&mut self, p: Part<'a>) {
        let mut inside = Vec::new();
        parts(p, &mut |q| inside.push(q));
        for q in inside {
            self.part(q);
        }
    }

    fn part(&mut self, p: Part<'a>) {
        match p {
            Part::Expr(e) => self.expr(e),
            Part::Stmt(s) => self.stmt(s),
            Part::Binds(id) => self.bind(id, None),
        }
    }

    fn stmt(&mut self, st: &'a Stmt) {
        match st {
            // The value first: `let h = f(h)` reads the outer one.
            Stmt::Let { name, init, .. } => {
                self.expr(init);
                let to = (self.want)(init).then_some(init);
                self.bind(name, to);
            }
            Stmt::LetTuple { names, init, .. } => {
                self.expr(init);
                for n in names {
                    self.bind(n, None);
                }
            }
            Stmt::While { cond, body, .. } => {
                self.expr(cond);
                self.block(body);
            }
            Stmt::For {
                var, iter, body, ..
            } => {
                self.expr(iter);
                self.scoped(|w| {
                    w.bind(var, None);
                    w.block(body);
                });
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => self.block(body),
            Stmt::With { handler, body, .. } => {
                self.expr(handler);
                self.block(body);
            }
            Stmt::Assign { .. }
            | Stmt::Expr(_)
            | Stmt::Return(..)
            | Stmt::Break(_)
            | Stmt::Continue(_) => self.rest(Part::Stmt(st)),
        }
    }

    fn expr(&mut self, e: &'a Expr) {
        match e {
            Expr::Ident(id) => {
                let to = self
                    .scopes
                    .iter()
                    .rev()
                    .find_map(|s| s.iter().rev().find(|(n, _)| *n == id.name))
                    .and_then(|(_, to)| *to);
                let at = (id.span.start, id.name.clone());
                if let Some(before) = self.out.insert(at, to) {
                    let place = |m: Meaning<'_>| m.map(|(at, _)| at);
                    if place(before) != place(to) {
                        self.clash = Some(id.span.start);
                    }
                }
            }
            Expr::Block(b) | Expr::Region(b) | Expr::Unsafe(b) => self.block(b),
            Expr::If {
                cond,
                then_block,
                else_branch,
                ..
            } => {
                self.expr(cond);
                self.block(then_block);
                match else_branch.as_deref() {
                    Some(ElseBranch::Else(b)) => self.block(b),
                    Some(ElseBranch::ElseIf(x)) => self.expr(x),
                    None => {}
                }
            }
            Expr::Match {
                scrutinee, arms, ..
            } => {
                self.expr(scrutinee);
                for a in arms {
                    self.scoped(|w| {
                        pattern_parts(&a.pattern, &mut |q| {
                            if let Part::Binds(id) = q {
                                if (w.binds)(id) {
                                    w.bind(id, None);
                                }
                            }
                        });
                        if let Some(g) = &a.guard {
                            w.expr(g);
                        }
                        w.expr(&a.body);
                    });
                }
            }
            Expr::Closure { params, body, .. } => self.scoped(|w| {
                for p in params {
                    w.bind(p, None);
                }
                w.expr(body);
            }),
            Expr::Int(..)
            | Expr::Float(..)
            | Expr::Bool(..)
            | Expr::Str(..)
            | Expr::List(..)
            | Expr::Tuple(..)
            | Expr::Map(..)
            | Expr::StructLit { .. }
            | Expr::Call { .. }
            | Expr::MethodCall { .. }
            | Expr::Field { .. }
            | Expr::Index { .. }
            | Expr::Unary { .. }
            | Expr::Try { .. }
            | Expr::Binary { .. }
            | Expr::Range { .. } => self.rest(Part::Expr(e)),
        }
    }
}
