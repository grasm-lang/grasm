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

fn is_free(p: Part<'_>, name: &str) -> bool {
    match p {
        Part::Expr(e) => free_in_expr(e, name),
        Part::Stmt(s) => free_in_block(std::slice::from_ref(s), name),
        Part::Binds(_) => false,
    }
}

/// Whether these statements read or write the variable `name` of a scope
/// around them: name it where nothing among them has bound that name.
pub fn free_in_block(stmts: &[Stmt], name: &str) -> bool {
    for st in stmts {
        match st {
            // The value first: `let h = f(h)` reads the outer one.
            Stmt::Let { name: n, init, .. } => {
                if free_in_expr(init, name) {
                    return true;
                }
                if n.name == name {
                    return false;
                }
            }
            Stmt::LetTuple { names, init, .. } => {
                if free_in_expr(init, name) {
                    return true;
                }
                if names.iter().any(|n| n.name == name) {
                    return false;
                }
            }
            Stmt::For {
                var, iter, body, ..
            } => {
                if free_in_expr(iter, name)
                    || (var.name != name && free_in_block(&body.stmts, name))
                {
                    return true;
                }
            }
            Stmt::While { cond, body, .. } => {
                if free_in_expr(cond, name) || free_in_block(&body.stmts, name) {
                    return true;
                }
            }
            Stmt::With { handler, body, .. } => {
                if free_in_expr(handler, name) || free_in_block(&body.stmts, name) {
                    return true;
                }
            }
            Stmt::Parallel { body, .. } | Stmt::Spawn { body, .. } => {
                if free_in_block(&body.stmts, name) {
                    return true;
                }
            }
            Stmt::Assign { .. }
            | Stmt::Expr(_)
            | Stmt::Return(..)
            | Stmt::Break(_)
            | Stmt::Continue(_) => {
                let mut found = false;
                stmt_parts(st, &mut |q| found |= is_free(q, name));
                if found {
                    return true;
                }
            }
        }
    }
    false
}

/// `free_in_block` for one expression.
pub fn free_in_expr(e: &Expr, name: &str) -> bool {
    match e {
        Expr::Ident(id) => id.name == name,
        Expr::Closure { params, body, .. } => {
            params.iter().all(|p| p.name != name) && free_in_expr(body, name)
        }
        Expr::Match {
            scrutinee, arms, ..
        } => {
            free_in_expr(scrutinee, name)
                || arms.iter().any(|a| {
                    let mut bound = false;
                    pattern_parts(&a.pattern, &mut |q| {
                        bound |= matches!(q, Part::Binds(id) if id.name == name)
                    });
                    !bound
                        && (a.guard.as_ref().is_some_and(|g| free_in_expr(g, name))
                            || free_in_expr(&a.body, name))
                })
        }
        Expr::If {
            cond,
            then_block,
            else_branch,
            ..
        } => {
            free_in_expr(cond, name)
                || free_in_block(&then_block.stmts, name)
                || match else_branch.as_deref() {
                    Some(ElseBranch::Else(b)) => free_in_block(&b.stmts, name),
                    Some(ElseBranch::ElseIf(x)) => free_in_expr(x, name),
                    None => false,
                }
        }
        Expr::Block(b) | Expr::Region(b) | Expr::Unsafe(b) => free_in_block(&b.stmts, name),
        // Nothing below binds a name of its own.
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
        | Expr::Range { .. } => {
            let mut found = false;
            expr_parts(e, &mut |q| found |= is_free(q, name));
            found
        }
    }
}
