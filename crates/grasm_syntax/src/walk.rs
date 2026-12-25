//! Everything that is directly inside a piece of syntax.
//!
//! One walk for whoever asks what a program does with a variable: the native
//! backend's `uses`, and the checker for a closure whose body waits. It has no
//! wildcard arm, so a new kind of node does not compile until it is listed
//! here; walks that ended in `_ => {}` passed over what they had not been told
//! of (docs/known-issues.md).

use crate::ast::{Block, ElseBranch, Expr, Ident, Pattern, Stmt, StrPiece};

/// One thing directly inside an expression or a statement.
#[derive(Clone, Copy)]
pub enum Part<'a> {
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

pub fn pattern_parts<'a>(p: &'a Pattern, f: &mut dyn FnMut(Part<'a>)) {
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

/// Everything directly inside `e`, in the order it is written.
pub fn expr_parts<'a>(e: &'a Expr, f: &mut dyn FnMut(Part<'a>)) {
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
pub fn stmt_parts<'a>(st: &'a Stmt, f: &mut dyn FnMut(Part<'a>)) {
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

pub fn parts<'a>(p: Part<'a>, f: &mut dyn FnMut(Part<'a>)) {
    match p {
        Part::Expr(e) => expr_parts(e, f),
        Part::Stmt(s) => stmt_parts(s, f),
        Part::Binds(_) => {}
    }
}

/// Every name in `p`, read, written or bound, at any depth, closures' bodies
/// included.
pub fn each_name<'a>(p: Part<'a>, f: &mut dyn FnMut(&'a str)) {
    match p {
        Part::Expr(Expr::Ident(id)) => f(&id.name),
        Part::Binds(id) => f(&id.name),
        Part::Expr(_) | Part::Stmt(_) => {}
    }
    parts(p, &mut |q| each_name(q, f));
}
