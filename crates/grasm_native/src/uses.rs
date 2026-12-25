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

use grasm_syntax::ast::{Block, ElseBranch, Expr, Pattern, Stmt, StrPiece};

/// One thing directly inside an expression or a statement.
#[derive(Clone, Copy)]
pub(crate) enum Part<'a> {
    Expr(&'a Expr),
    Stmt(&'a Stmt),
    /// A name bound here: a `let`, a `for` variable, a pattern, a parameter.
    /// The optimisations look a variable up by its name, so an inner variable
    /// of the same name is one more thing they must not meet.
    Binds(&'a str),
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
        Pattern::Bind(id) => f(Part::Binds(&id.name)),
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
                f(Part::Binds(&p.name));
            }
            f(Part::Expr(body));
        }
    }
}

/// Everything directly inside `st`, in the order it is written.
pub(crate) fn stmt_parts<'a>(st: &'a Stmt, f: &mut dyn FnMut(Part<'a>)) {
    match st {
        Stmt::Let { name, init, .. } => {
            f(Part::Binds(&name.name));
            f(Part::Expr(init));
        }
        Stmt::LetTuple { names, init, .. } => {
            for n in names {
                f(Part::Binds(&n.name));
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
            f(Part::Binds(&var.name));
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
        Part::Binds(n) => f(n),
        Part::Expr(_) | Part::Stmt(_) => {}
    }
    parts(p, &mut |q| each_name(q, f));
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
