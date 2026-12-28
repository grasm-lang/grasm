//! One name for one variable.
//!
//! This backend finds a variable by its name: in its scopes, and in every
//! table it keeps about a block, a loop or a program -- a pinned list, the
//! arguments a closure is called with, the literal a handler was bound to, the
//! builder a map's key was written into. Source reuses names freely, so each
//! of those tables was one more place where an inner variable, another
//! function's or a spliced body's was taken for the one meant, and each such
//! place was found by a wrong answer (docs/known-issues.md).
//!
//! So a program is renamed before anything looks at it. Every `let`, tuple
//! `let`, `for`, pattern, closure parameter and function parameter gets a name
//! nothing else in the program has, and each use the name of the binding it
//! resolves to. From there on a name is a variable, and a lookup by name
//! cannot meet another one. Functions, constants, types, variants, effects,
//! fields and modules keep their names, and a variable can no longer meet any
//! of those either.
//!
//! `x` becomes `x#0000012`. Source cannot spell it, so it collides with
//! nothing; the digits are padded, so that names sorted for a fixed order sort
//! by the order they were made. `shown` cuts them off where a refusal reaches
//! the reader. Spans stay, and with them every table of the checker's.
//!
//! `renamed` checks its own work against two other readings of the program:
//! `uses::resolved`, a walk that shares nothing with this one but the syntax
//! tree, and what the checker recorded for each name as it checked it. A
//! disagreement is an error, never a guess. `Names::fresh_fn` and `fresh_expr`
//! do the same for each copy the backend makes of a body, as it is made.
//!
//! A generic parameter is a name of the same kind: `T` of one function is not
//! `T` of another, nor the type `T` the program may have. It gets a number
//! where it is declared and wherever its declaration writes it, so the `T` of
//! a constant or a body put inside `fn show[T]` still means the type.
//!
//! The variables the backend makes for itself have numbers too (`Names::own`).
//! `(0..4).map(f)` fills a list the source never named; while every such list
//! had one name, one inside another was taken for it.

use crate::uses::{self, Part};
use grasm_sema::tirfacts::{NameRes, TirFacts};
use grasm_syntax::ast::{
    Block, Decl, ElseBranch, Expr, FnDecl, Ident, Module, Pattern, Stmt, StrPiece, TypeBody,
    TypeExpr,
};
use grasm_syntax::span::Span;
use std::collections::{HashMap, HashSet};

/// What stands between a name and its number.
const MARK: char = '#';
/// How many digits a number has at least.
const DIGITS: usize = 7;

/// The name the source gave.
pub(crate) fn plain(name: &str) -> &str {
    match name.rsplit_once(MARK) {
        Some((before, n)) if n.len() >= DIGITS && n.bytes().all(|b| b.is_ascii_digit()) => before,
        _ => name,
    }
}

/// `text` with every name in it as the source gave it.
pub(crate) fn shown(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(at) = rest.find(MARK) {
        let after = &rest[at + MARK.len_utf8()..];
        let digits = after.bytes().take_while(u8::is_ascii_digit).count();
        out.push_str(&rest[..at]);
        if digits < DIGITS {
            out.push(MARK);
            rest = after;
        } else {
            rest = &after[digits..];
        }
    }
    out.push_str(rest);
    out
}

/// Makes names, each once.
#[derive(Default)]
pub(crate) struct Names {
    made: u32,
    /// Every name a binding was found to have, in the program and in the
    /// copies of its bodies, and where that binding is written.
    given: HashMap<String, Span>,
    /// The first place where a copy was not what it should be, or where two
    /// variables in scope had one name. The program is refused for it, though
    /// who asked for the copy may have gone on without.
    pub(crate) wrong: Option<Span>,
    /// For a `let` of a name that its own block has bound already: the
    /// variable nothing can name from there on. Not one that a closure, a
    /// task, a `parallel`, a `with` or an `unsafe` mentions.
    replaced: HashMap<String, String>,
}

impl Names {
    /// `f` with new names of its own, for one more copy of a body that has
    /// been renamed already. An error is the place where the copy is not that.
    pub(crate) fn fresh_fn(&mut self, f: &FnDecl) -> Result<FnDecl, Span> {
        let mut out = f.clone();
        self.walk(&renamed_before).function(&mut out);
        self.sure(whole(f), whole(&out))?;
        Ok(out)
    }

    /// The same for a constant's initializer, pasted where it is used.
    pub(crate) fn fresh_expr(&mut self, e: &Expr) -> Result<Expr, Span> {
        let mut out = e.clone();
        self.walk(&renamed_before).expr(&mut out);
        self.sure(
            (Vec::new(), vec![Part::Expr(e)]),
            (Vec::new(), vec![Part::Expr(&out)]),
        )?;
        Ok(out)
    }

    /// The variable that the binding of `name` leaves without a name.
    pub(crate) fn replaced_by(&self, name: &str) -> Option<&str> {
        self.replaced.get(name).map(String::as_str)
    }

    fn sure(&mut self, old: Inside<'_>, new: Inside<'_>) -> Result<(), Span> {
        let found = self.copied(old, new);
        if let Err(at) = found {
            self.wrong = self.wrong.or(Some(at));
        }
        found
    }

    /// Notes that a variable got the name of another that is still in scope.
    pub(crate) fn met(&mut self, name: &str) {
        let at = self.given.get(name).copied();
        self.wrong = self.wrong.or(at);
    }

    /// Whether `new` is `old` with a name of its own for every binding, given
    /// to no other in the program or in another copy, and with every use the
    /// name of the binding that `uses::resolved` finds for it in `old`. A name
    /// no binding in `old` has must be one the program gave: a function's or a
    /// constant's, not a variable's of the body's surroundings.
    fn copied(&mut self, old: Inside<'_>, new: Inside<'_>) -> Result<(), Span> {
        let to =
            uses::resolved(&old.0, &old.1, &renamed_before).map_err(|at| Span::new(at, at + 1))?;
        let (before, after) = (bindings(&old), bindings(&new));
        let mut named: HashMap<(u32, &str), &str> = HashMap::new();
        for (was, id) in same_places(&before, &after)? {
            if !renamed_before(was) && was.name == id.name {
                continue; // A variant without fields, in a pattern.
            }
            if !renamed_before(was)
                || !renamed_before(id)
                || plain(&was.name) != plain(&id.name)
                || self.given.insert(id.name.clone(), id.span).is_some()
            {
                return Err(id.span);
            }
            named.insert((was.span.start, &was.name), &id.name);
        }
        let (before, after) = (used(&old.1), used(&new.1));
        for (was, id) in same_places(&before, &after)? {
            let right = match to.get(&(was.span.start, was.name.clone())) {
                Some(Some(at)) => named.get(&(*at, was.name.as_str())) == Some(&id.name.as_str()),
                Some(None) => !renamed_before(was) && was.name == id.name,
                None => false,
            };
            if !right {
                return Err(id.span);
            }
        }
        Ok(())
    }

    /// A name for a variable the backend makes for itself: the list a range's
    /// `map` fills, an argument held until its call.
    pub(crate) fn own(&mut self, what: &str, at: Span) -> String {
        self.made += 1;
        let name = format!("{what}{MARK}{:0DIGITS$}", self.made);
        self.given.insert(name.clone(), at);
        name
    }

    /// Names each generic parameter of a declaration, old name to new.
    fn generics(&mut self, d: &mut Decl) -> HashMap<String, String> {
        let of = match d {
            Decl::Fn(f) => &mut f.generics,
            Decl::Type(t) => &mut t.generics,
            _ => return HashMap::new(),
        };
        let mut new = HashMap::new();
        for g in of {
            let name = self.own(&g.name, g.span);
            new.insert(std::mem::replace(&mut g.name, name.clone()), name);
        }
        new
    }

    fn walk<'n>(&'n mut self, binds: &'n dyn Fn(&Ident) -> bool) -> Walk<'n> {
        Walk {
            names: self,
            binds,
            now: HashMap::new(),
            scopes: vec![Vec::new()],
            nest: 0,
            depth: HashMap::new(),
            taken: HashSet::new(),
            generics: HashMap::new(),
        }
    }
}

/// Whether `id` has a name this pass gave: in a copy, a pattern's name that
/// has none is a variant.
fn renamed_before(id: &Ident) -> bool {
    plain(&id.name) != id.name
}

/// Every type directly inside `te`.
pub(crate) fn inner_types(te: &mut TypeExpr, f: &mut dyn FnMut(&mut TypeExpr)) {
    match te {
        TypeExpr::Name { args, .. } => args.iter_mut().for_each(f),
        TypeExpr::List(t, _) | TypeExpr::Ref(t, _) => f(t),
        TypeExpr::Fallible(ok, err, _) => {
            f(ok);
            f(err);
        }
        TypeExpr::Tuple(ts, _) | TypeExpr::Union(ts, _) => ts.iter_mut().for_each(f),
        TypeExpr::Fn { params, ret, .. } => {
            params.iter_mut().for_each(&mut *f);
            f(ret);
        }
    }
}

/// Writes each generic parameter in `te` by its new name.
fn put_generics(te: &mut TypeExpr, new: &HashMap<String, String>) {
    if let TypeExpr::Name { path, args, .. } = te {
        if let ([only], true) = (&mut path.segments[..], args.is_empty()) {
            if let Some(name) = new.get(&only.name) {
                only.name.clone_from(name);
            }
        }
    }
    inner_types(te, &mut |t| put_generics(t, new));
}

/// Every outermost type a declaration writes, its body's `let`s left out.
fn each_type(d: &mut Decl, f: &mut dyn FnMut(&mut TypeExpr)) {
    match d {
        Decl::Fn(d) => {
            for p in &mut d.params {
                f(&mut p.ty);
            }
            d.ret.iter_mut().chain(&mut d.err).for_each(f);
        }
        Decl::Type(t) => match &mut t.body {
            TypeBody::Struct(fields) => fields.iter_mut().for_each(|x| f(&mut x.ty)),
            TypeBody::Sum(vs) => {
                for v in vs {
                    v.fields.iter_mut().for_each(|x| f(&mut x.ty));
                }
            }
            TypeBody::Alias(t) => f(t),
        },
        _ => {}
    }
}

/// The parameters of a body and what is directly in it.
type Inside<'a> = (Vec<&'a Ident>, Vec<Part<'a>>);

fn whole(f: &FnDecl) -> Inside<'_> {
    (
        f.params.iter().map(|p| &p.name).collect(),
        f.body.stmts.iter().map(Part::Stmt).collect(),
    )
}

/// Every name that is bound in it, a variant in a pattern among them.
fn bindings<'a>(of: &Inside<'a>) -> Vec<&'a Ident> {
    let mut out = of.0.clone();
    for p in &of.1 {
        uses::each_binding(*p, &mut |id| out.push(id));
    }
    out
}

/// Every name that is read in it.
fn used<'a>(parts: &[Part<'a>]) -> Vec<&'a Ident> {
    let mut out = Vec::new();
    for p in parts {
        uses::each_ident(*p, &mut |id| out.push(id));
    }
    out
}

/// The names of a body and of its copy, in pairs.
fn same_places<'a, 'b>(
    old: &[&'a Ident],
    new: &[&'b Ident],
) -> Result<Vec<(&'a Ident, &'b Ident)>, Span> {
    let pairs: Vec<_> = old.iter().copied().zip(new.iter().copied()).collect();
    if let Some((_, id)) = pairs.iter().find(|(a, b)| a.span != b.span) {
        return Err(id.span);
    }
    if old.len() != new.len() {
        return Err(old
            .first()
            .or(new.first())
            .map_or(Span::new(0, 0), |id| id.span));
    }
    Ok(pairs)
}

struct Walk<'n> {
    names: &'n mut Names,
    /// Whether a bare name in a pattern binds a variable; the other reading is
    /// a variant without fields, and the syntax alone does not tell.
    binds: &'n dyn Fn(&Ident) -> bool,
    /// What each name of the source means here: the last one stands.
    now: HashMap<String, Vec<String>>,
    /// The names each open scope has bound.
    scopes: Vec<Vec<String>>,
    /// How many closures, tasks, `parallel`s, `with`s and `unsafe`s are open.
    nest: u32,
    /// How many were where each variable was bound.
    depth: HashMap<String, u32>,
    /// The variables that one opened since mentions.
    taken: HashSet<String>,
    /// The generic parameters of the declaration, old name to new.
    generics: HashMap<String, String>,
}

impl Walk<'_> {
    fn bind(&mut self, id: &mut Ident) {
        self.names.made += 1;
        let new = format!("{}{MARK}{:0DIGITS$}", plain(&id.name), self.names.made);
        let old = std::mem::replace(&mut id.name, new.clone());
        // In a copy, what the program's own names were.
        let gone = self.names.replaced.get(&old);
        if let Some(gone) = gone.and_then(|g| self.now.get(g)?.last()).cloned() {
            self.names.replaced.insert(new.clone(), gone);
        }
        self.depth.insert(new.clone(), self.nest);
        self.now.entry(old.clone()).or_default().push(new);
        if let Some(scope) = self.scopes.last_mut() {
            scope.push(old);
        }
    }

    /// A `let`, which may be the second of its name in its block.
    fn bind_let(&mut self, id: &mut Ident) {
        let here = self.scopes.last().is_some_and(|s| s.contains(&id.name));
        let gone = self.now.get(&id.name).and_then(|s| s.last()).cloned();
        self.bind(id);
        if let Some(gone) = gone.filter(|g| here && !self.taken.contains(g)) {
            self.names.replaced.insert(id.name.clone(), gone);
        }
    }

    fn nested(&mut self, f: impl FnOnce(&mut Self)) {
        self.nest += 1;
        f(self);
        self.nest -= 1;
    }

    fn scoped(&mut self, f: impl FnOnce(&mut Self)) {
        self.scopes.push(Vec::new());
        f(self);
        for old in self.scopes.pop().unwrap_or_default() {
            if let Some(stack) = self.now.get_mut(&old) {
                stack.pop();
            }
        }
    }

    fn function(&mut self, f: &mut FnDecl) {
        self.scoped(|w| {
            for p in &mut f.params {
                w.bind(&mut p.name);
            }
            w.block(&mut f.body);
        });
    }

    fn block(&mut self, b: &mut Block) {
        self.scoped(|w| {
            for st in &mut b.stmts {
                w.stmt(st);
            }
        });
    }

    fn stmt(&mut self, st: &mut Stmt) {
        match st {
            // The value before the name: `let x = x + 1` reads the outer one.
            Stmt::Let { name, ty, init, .. } => {
                if let Some(t) = ty {
                    put_generics(t, &self.generics);
                }
                self.expr(init);
                self.bind_let(name);
            }
            Stmt::LetTuple { names, init, .. } => {
                self.expr(init);
                for n in names {
                    self.bind(n);
                }
            }
            Stmt::Assign { target, value, .. } => {
                self.expr(target);
                self.expr(value);
            }
            Stmt::Expr(e) | Stmt::Return(Some(e), _) => self.expr(e),
            Stmt::Return(None, _) | Stmt::Break(_) | Stmt::Continue(_) => {}
            Stmt::While { cond, body, .. } => {
                self.expr(cond);
                self.block(body);
            }
            Stmt::For {
                var, iter, body, ..
            } => {
                self.expr(iter);
                self.scoped(|w| {
                    w.bind(var);
                    w.block(body);
                });
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                self.nested(|w| w.block(body));
            }
            Stmt::With { handler, body, .. } => self.nested(|w| {
                w.expr(handler);
                w.block(body);
            }),
        }
    }

    fn exprs(&mut self, es: &mut [Expr]) {
        for e in es {
            self.expr(e);
        }
    }

    fn expr(&mut self, e: &mut Expr) {
        match e {
            Expr::Int(..) | Expr::Float(..) | Expr::Bool(..) => {}
            Expr::Ident(id) => {
                if let Some(new) = self.now.get(&id.name).and_then(|s| s.last()) {
                    id.name.clone_from(new);
                    if self.depth.get(new).is_some_and(|d| *d < self.nest) {
                        self.taken.insert(new.clone());
                    }
                }
            }
            Expr::Str(pieces, _) => {
                for p in pieces {
                    match p {
                        StrPiece::Text(_) => {}
                        StrPiece::Expr(x) => self.expr(x),
                    }
                }
            }
            Expr::List(items, _) | Expr::Tuple(items, _) => self.exprs(items),
            Expr::Map(entries, _) => {
                for (k, v) in entries {
                    self.expr(k);
                    self.expr(v);
                }
            }
            Expr::StructLit { base, fields, .. } => {
                if let Some(b) = base {
                    self.expr(b);
                }
                for (_, v) in fields {
                    self.expr(v);
                }
            }
            Expr::Call { callee, args, .. } => {
                self.expr(callee);
                self.exprs(args);
            }
            Expr::MethodCall { recv, args, .. } => {
                self.expr(recv);
                self.exprs(args);
            }
            Expr::Field { recv, .. } => self.expr(recv),
            Expr::Index { recv, index, .. } => {
                self.expr(recv);
                self.expr(index);
            }
            Expr::Unary { expr, .. } | Expr::Try { expr, .. } => self.expr(expr),
            Expr::Binary { lhs, rhs, .. } => {
                self.expr(lhs);
                self.expr(rhs);
            }
            Expr::Range { start, end, .. } => {
                self.expr(start);
                self.expr(end);
            }
            Expr::If {
                cond,
                then_block,
                else_branch,
                ..
            } => {
                self.expr(cond);
                self.block(then_block);
                match else_branch.as_deref_mut() {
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
                        w.pattern(&mut a.pattern);
                        if let Some(g) = &mut a.guard {
                            w.expr(g);
                        }
                        w.expr(&mut a.body);
                    });
                }
            }
            Expr::Block(b) | Expr::Region(b) => self.block(b),
            // Where an address can be taken, which holds nothing.
            Expr::Unsafe(b) => self.nested(|w| w.block(b)),
            Expr::Closure { params, body, .. } => self.nested(|w| {
                w.scoped(|w| {
                    for p in params {
                        w.bind(p);
                    }
                    w.expr(body);
                });
            }),
        }
    }

    fn pattern(&mut self, p: &mut Pattern) {
        match p {
            Pattern::Wildcard(_) | Pattern::Int(..) | Pattern::Bool(..) | Pattern::Str(..) => {}
            Pattern::Bind(id) => {
                if (self.binds)(id) {
                    self.bind(id);
                }
            }
            Pattern::Variant { fields, .. } => {
                for p in fields {
                    self.pattern(p);
                }
            }
            Pattern::Tuple(ps, _) | Pattern::Or(ps, _) => {
                for p in ps {
                    self.pattern(p);
                }
            }
        }
    }
}

/// The program's modules with one name for one variable, and what makes more
/// names for the copies the backend makes. `facts` is the checker's record of
/// the same modules. An error is the place where the readings disagree.
pub(crate) fn renamed(modules: &[&Module], facts: &TirFacts) -> Result<(Vec<Module>, Names), Span> {
    let binds = |id: &Ident| facts.binds.contains_key(&(id.span.start, id.span.end));
    let mut names = Names::default();
    let mut given = HashMap::new();
    let mut out = Vec::with_capacity(modules.len());
    for m in modules {
        let mut new = (*m).clone();
        for (old, d) in m.decls.iter().zip(&mut new.decls) {
            let generics = names.generics(d);
            each_type(d, &mut |t| put_generics(t, &generics));
            let mut w = names.walk(&binds);
            w.generics.clone_from(&generics);
            match d {
                Decl::Fn(f) => w.function(f),
                Decl::Const(c) => w.expr(&mut c.init),
                Decl::Test(t) => w.scoped(|w| {
                    for p in &mut t.params {
                        w.bind(&mut p.name);
                    }
                    w.block(&mut t.body);
                }),
                Decl::Bench(b) => w.block(&mut b.body),
                Decl::Extern(_)
                | Decl::ThreadLocal(_)
                | Decl::ProcessLocal(_)
                | Decl::Type(_)
                | Decl::Effect(_)
                | Decl::Import(_)
                | Decl::Interface(_)
                | Decl::Impl(_) => {
                    parameters_agree(old, d, &generics)?;
                    continue;
                }
            }
            parameters_agree(old, d, &generics)?;
            agree(old, d, &binds, facts, &mut given)?;
        }
        out.push(new);
    }
    names.given = given;
    Ok((out, names))
}

fn inside(d: &Decl) -> Inside<'_> {
    match d {
        Decl::Fn(f) => whole(f),
        Decl::Test(t) => (
            t.params.iter().map(|p| &p.name).collect(),
            t.body.stmts.iter().map(Part::Stmt).collect(),
        ),
        Decl::Bench(b) => (Vec::new(), b.body.stmts.iter().map(Part::Stmt).collect()),
        Decl::Const(c) => (Vec::new(), vec![Part::Expr(&c.init)]),
        Decl::Extern(_)
        | Decl::ThreadLocal(_)
        | Decl::ProcessLocal(_)
        | Decl::Type(_)
        | Decl::Effect(_)
        | Decl::Import(_)
        | Decl::Interface(_)
        | Decl::Impl(_) => (Vec::new(), Vec::new()),
    }
}

/// Whether each type `new` writes is the one `old` does, with a parameter's
/// new name wherever that is what the word means. Read off the whole
/// declaration as text, so that no place where a type may stand is forgotten.
fn parameters_agree(old: &Decl, new: &Decl, given: &HashMap<String, String>) -> Result<(), Span> {
    if given.is_empty() {
        return Ok(());
    }
    let at = match old {
        Decl::Fn(f) => f.span,
        Decl::Type(t) => t.span,
        _ => return Ok(()),
    };
    let text = format!("{new:?}");
    let missed = given.keys().any(|g| {
        let bare = format!("Name {{ path: Path {{ segments: [Ident {{ name: {g:?},");
        text.contains(&bare)
    });
    if missed || shown(&text) != format!("{old:?}") {
        return Err(at);
    }
    Ok(())
}

/// Whether `new` is `old` renamed as it should be: every binding has a name no
/// other has, and every use the name of the binding that a second reading of
/// the scopes finds for it, and is a variable where the checker found one.
fn agree(
    old: &Decl,
    new: &Decl,
    binds: &dyn Fn(&Ident) -> bool,
    facts: &TirFacts,
    given: &mut HashMap<String, Span>,
) -> Result<(), Span> {
    let now = inside(new);
    // Where each binding is, and the name it has now.
    let mut named: HashMap<(u32, &str), &str> = HashMap::new();
    for id in bindings(&now) {
        // A variant without fields, in a pattern.
        if !binds(id) && plain(&id.name) == id.name {
            continue;
        }
        if plain(&id.name) == id.name || given.insert(id.name.clone(), id.span).is_some() {
            return Err(id.span);
        }
        named.insert((id.span.start, plain(&id.name)), &id.name);
    }
    let (params, before) = inside(old);
    let to = uses::resolved(&params, &before, binds).map_err(|at| Span::new(at, at + 1))?;
    let mut wrong = None;
    for p in &now.1 {
        uses::each_ident(*p, &mut |id| {
            let source = plain(&id.name);
            let right = match to.get(&(id.span.start, source.to_string())) {
                Some(Some(at)) => named.get(&(*at, source)) == Some(&id.name.as_str()),
                Some(None) => source == id.name,
                None => false,
            };
            // The checker records what it reads as a value. A function that is
            // called, or a type handed to `mem_size_of`, has no record.
            let local = facts
                .names
                .get(&(id.span.start, id.span.end))
                .map(|r| matches!(r, NameRes::Local));
            if !right || local.is_some_and(|l| l != (source != id.name)) {
                wrong = wrong.or(Some(id.span));
            }
        });
    }
    wrong.map_or(Ok(()), Err)
}

#[cfg(test)]
mod tests {
    use super::{agree, bindings, parameters_agree, plain};
    use super::{each_type, inner_types, renamed, renamed_before, shown, whole, Names};
    use crate::uses;
    use grasm_syntax::ast::{Decl, Expr, FnDecl, Ident, Module, Stmt, TypeExpr};
    use std::collections::{HashMap, HashSet};

    /// Every way of binding a name, all of them `x`, which is a constant, a
    /// function, a field and an effect's operation too.
    const SRC: &str = "type P = { x: i64 }
type S = | Has(x: i64) | None2
effect E {
    fn x() -> i64
}
let x = 41
fn two(x: i64) -> i64 {
    let x = x + 1
    x * 2
}
fn g[T](x: T) -> str {
    let f = |x| \"{x}\"
    f(x)
}
fn main() {
    print(\"{x} {two(x)}\")
    var x = [x, 2]
    for x in x {
        print(\"{x}\")
    }
    x.push(x.len())
    let (x, y) = (P{ x: x[0] }, x)
    match Has(x.x) {
        Has(x) if x > 3 -> print(\"{x}\")
        None2 -> print(\"none\")
        _ -> print(\"{x.x}\")
    }
    let x = EHandler{ x: || x.x }
    with E handled_by x {
        let x = E.x()
        print(\"{x} {y} {[1].map(|x| x + two(x)).sum()} {g(\"t\")}\")
    }
}
";

    fn program(src: &str) -> (Vec<Module>, grasm_sema::tirfacts::TirFacts) {
        let main = src.to_string();
        let source = move |name: &str| (name == "main").then(|| main.clone());
        let program = grasm_sema::loader::load_with("main", "test.gr", &source);
        assert!(program.diagnostics.is_empty(), "{:#?}", program.diagnostics);
        let analysis = grasm_sema::check::check_program_tir(&program);
        let said = &analysis.diagnostics;
        assert!(said.is_empty(), "{said:#?}");
        let modules = program.files.iter().map(|f| f.module.clone()).collect();
        (modules, analysis.tir.expect("recorded"))
    }

    fn each<'a>(d: &'a Decl, f: &mut dyn FnMut(&'a Ident, bool)) {
        let (params, parts) = super::inside(d);
        params.into_iter().for_each(|id| f(id, true));
        for p in parts {
            uses::each_binding(p, &mut |id| f(id, true));
            uses::each_ident(p, &mut |id| f(id, false));
        }
    }

    #[test]
    fn no_two_variables_share_a_name() {
        let (old, facts) = program(SRC);
        let (new, _) = renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
        let mut given = HashSet::new();
        let mut variants = Vec::new();
        for d in new.iter().flat_map(|m| &m.decls) {
            each(d, &mut |id, binds| {
                if binds && plain(&id.name) == id.name {
                    variants.push(id.name.clone());
                } else if binds {
                    assert!(given.insert(id.name.clone()), "{} twice", id.name);
                }
            });
        }
        assert_eq!(variants, ["None2"]);
        // Every binding of the program: eleven `x`, one `y`, one `f`.
        assert_eq!(given.len(), 13, "{given:?}");
    }

    /// The first use of a variable in `d`, to be spoiled.
    fn first_use(d: &mut Decl) -> &mut Ident {
        let Decl::Fn(f) = d else { panic!("a function") };
        let Stmt::Let { init, .. } = &mut f.body.stmts[0] else {
            panic!("a `let`")
        };
        let Expr::Binary { lhs, .. } = init else {
            panic!("a sum")
        };
        let Expr::Ident(id) = &mut **lhs else {
            panic!("a name")
        };
        id
    }

    #[test]
    fn a_wrong_name_is_a_disagreement() {
        let (old, facts) = program(SRC);
        let (new, _) = renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
        let at = old[0]
            .decls
            .iter()
            .position(|d| matches!(d, Decl::Fn(f) if f.name.name == "two"))
            .expect("there");
        let binds = |id: &Ident| facts.binds.contains_key(&(id.span.start, id.span.end));
        let check = |d: &Decl| agree(&old[0].decls[at], d, &binds, &facts, &mut HashMap::new());
        let mut d = new[0].decls[at].clone();
        assert!(check(&d).is_ok());
        let right = first_use(&mut d).clone();
        // The other variable of that name, and none at all.
        let mut others = vec!["x".to_string()];
        each(&new[0].decls[at], &mut |id, binds| {
            if binds && id.name != right.name {
                others.push(id.name.clone());
            }
        });
        assert_eq!(others.len(), 2);
        for wrong in others {
            first_use(&mut d).name = wrong;
            assert_eq!(check(&d), Err(right.span));
        }
        first_use(&mut d).name = right.name;
        // Two bindings of one name.
        let mut double = None;
        if let Decl::Fn(f) = &mut d {
            let param = f.params[0].name.name.clone();
            if let Stmt::Let { name, .. } = &mut f.body.stmts[0] {
                double = Some(name.span);
                name.name = param;
            }
        }
        assert_eq!(check(&d).err(), double);
    }

    fn two(modules: &mut [Module]) -> &mut FnDecl {
        let decls = &mut modules[0].decls;
        let mut fns = decls.iter_mut().filter_map(|d| match d {
            Decl::Fn(f) if f.name.name == "two" => Some(f),
            _ => None,
        });
        fns.next().expect("there")
    }

    #[test]
    fn a_copy_has_names_of_its_own() {
        let (old, facts) = program(SRC);
        let (mut new, mut names) =
            renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
        let f = two(&mut new).clone();
        let mut seen = HashSet::new();
        let mut all = |f: &FnDecl| {
            let of = whole(f);
            for id in bindings(&of) {
                assert!(seen.insert(id.name.clone()), "{} twice", id.name);
            }
        };
        all(&f);
        for _ in 0..3 {
            all(&names.fresh_fn(&f).expect("a copy"));
        }
        assert_eq!(names.wrong, None);
        assert_eq!(seen.len(), 8);
    }

    /// A copy spoiled in each way the check is for, one at a time.
    #[test]
    fn a_wrong_copy_is_a_disagreement() {
        let (old, facts) = program(SRC);
        let (mut new, mut names) =
            renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
        let f = two(&mut new).clone();
        let other = names.fresh_fn(&f).expect("a copy");
        let name_of = |f: &FnDecl| f.params[0].name.name.clone();
        let spoil = |names: &mut Names, how: &dyn Fn(&mut FnDecl)| {
            let mut copy = f.clone();
            names.walk(&renamed_before).function(&mut copy);
            how(&mut copy);
            names.wrong = None;
            let found = names.sure(whole(&f), whole(&copy));
            assert_eq!(found.err(), names.wrong);
            names.wrong
        };
        let read = first_use(&mut Decl::Fn(f.clone())).span;
        let param = f.params[0].name.span;
        let use_in = |f: &mut FnDecl, name: &str| {
            let mut d = Decl::Fn(f.clone());
            first_use(&mut d).name = name.to_string();
            let Decl::Fn(g) = d else { panic!("a function") };
            *f = g;
        };
        assert_eq!(spoil(&mut names, &|_| {}), None);
        // A use that is the body's it was copied from, that is another
        // copy's, a constant's, and the other variable's of that name.
        for wrong in [name_of(&f), name_of(&other), "x".to_string()] {
            let at = spoil(&mut names, &|c| use_in(c, &wrong));
            assert_eq!(at, Some(read), "{wrong}");
        }
        let at = spoil(&mut names, &|c| {
            let Stmt::Let { name, .. } = &c.body.stmts[0] else {
                panic!("a `let`")
            };
            let inner = name.name.clone();
            use_in(c, &inner);
        });
        assert_eq!(at, Some(read));
        // A binding with the name of the body it was copied from, of another
        // copy, and with none of this pass's.
        for wrong in [name_of(&f), name_of(&other), "x".to_string()] {
            let at = spoil(&mut names, &|c| c.params[0].name.name.clone_from(&wrong));
            assert_eq!(at, Some(param), "{wrong}");
        }
        // A copy with a statement missing.
        assert!(spoil(&mut names, &|c| drop(c.body.stmts.pop())).is_some());
        // Something to copy that reads a variable of where it stood.
        let mut open = f.clone();
        use_in(&mut open, "x#9999999");
        names.wrong = None;
        assert_eq!(names.fresh_fn(&open).err(), Some(read));
        assert_eq!(names.wrong, Some(read));
    }

    /// `te` and every type in it.
    fn types_in(te: &mut TypeExpr, f: &mut dyn FnMut(&mut TypeExpr)) {
        f(te);
        inner_types(te, &mut |t| types_in(t, f));
    }

    /// Every type a `let` writes, those in a closure it binds included.
    fn let_types(st: &mut Stmt, f: &mut dyn FnMut(&mut TypeExpr)) {
        let Stmt::Let { ty, init, .. } = st else {
            return;
        };
        ty.iter_mut().for_each(|t| types_in(t, f));
        if let Expr::Closure { body, .. } = init {
            if let Expr::Block(b) = &mut **body {
                b.stmts.iter_mut().for_each(|s| let_types(s, f));
            }
        }
    }

    /// A parameter has a name of its own, and a type that is still written as
    /// the source has it is found: the program may have a type of that name.
    #[test]
    fn a_parameter_is_not_the_programs_type() {
        let src = "type T = { v: i64 }
type Two[A] = { a: A, b: [A] }
fn f[T](x: T, y: fn([T]) -> T) -> [T] {
    let z: T = x
    let g = || {
        let w: [(T, i64)] = []
        w.len()
    }
    [z]
}
fn main() {
    print(\"{T{ v: 1 }}\")
}
";
        let (old, facts) = program(src);
        let (new, _) = renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
        for (at, word, uses) in [(1, "A", 2), (2, "T", 6)] {
            let (was, now) = (&old[0].decls[at], &new[0].decls[at]);
            let name = match now {
                Decl::Fn(f) => &f.generics[0].name,
                Decl::Type(t) => &t.generics[0].name,
                _ => panic!("a function or a type"),
            };
            assert!(name != word && plain(name) == word, "{name}");
            let given = HashMap::from([(word.to_string(), name.clone())]);
            assert_eq!(parameters_agree(was, now, &given), Ok(()));
            // Any one of them left as it was.
            let mut left = 0;
            loop {
                let (mut spoiled, mut k) = (now.clone(), 0);
                let mut spoil = |te: &mut TypeExpr| {
                    let TypeExpr::Name { path, .. } = te else {
                        return;
                    };
                    let id = &mut path.segments[0].name;
                    if id == name {
                        if k == left {
                            *id = word.to_string();
                        }
                        k += 1;
                    }
                };
                each_type(&mut spoiled, &mut |t| types_in(t, &mut spoil));
                if let Decl::Fn(d) = &mut spoiled {
                    d.body
                        .stmts
                        .iter_mut()
                        .for_each(|s| let_types(s, &mut spoil));
                }
                if left == k {
                    break;
                }
                assert!(parameters_agree(was, &spoiled, &given).is_err(), "{left}");
                left += 1;
            }
            assert_eq!(left, uses);
        }
    }

    /// The first value of a name bound again in its own block goes back there,
    /// but for one that something may still hold.
    #[test]
    fn a_variable_bound_over_is_noted_unless_something_mentions_it() {
        for (between, noted) in [
            ("", true),
            ("let y = xs.len()", true),
            ("for i in 0..2 { print(xs[i]) }", true),
            ("let f = || xs.len()", false),
            ("let f = [1].map(|i| xs[i])", false),
            ("unsafe { print(xs.len()) }", false),
            ("parallel { spawn { print(xs.len()) } }", false),
        ] {
            let src = format!(
                "fn main() {{
    let xs = [1, 2]
    {between}
    let xs = [xs.len()]
    if true {{
        let xs = 1
        print(xs)
    }}
    print(xs[0])
}}
"
            );
            let (old, facts) = program(&src);
            let (new, names) =
                renamed(&old.iter().collect::<Vec<_>>(), &facts).expect("no disagreement");
            let mut xs = Vec::new();
            each(&new[0].decls[0], &mut |id, binds| {
                if binds && plain(&id.name) == "xs" {
                    xs.push((id.span.start, id.name.clone()));
                }
            });
            xs.sort();
            let of: Vec<_> = xs.iter().map(|(_, n)| names.replaced_by(n)).collect();
            let first = noted.then_some(xs[0].1.as_str());
            assert_eq!(of, [None, first, None], "{between}");
        }
    }

    #[test]
    fn a_name_is_shown_as_it_was_written() {
        assert_eq!(plain("k#0000012"), "k");
        assert_eq!(plain("k#12345678"), "k");
        assert_eq!(plain("k"), "k");
        assert_eq!(plain("k#12"), "k#12");
        assert_eq!(
            shown("the type of `k#0000012`, not `n#0000001#7` or #5"),
            "the type of `k`, not `n#7` or #5"
        );
    }
}
