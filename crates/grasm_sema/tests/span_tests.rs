//! No two expressions of a program share a span.
//!
//! The checker files what it finds by span -- which integer is a float, what
//! width an operation wraps to, which call reaches a struct's field -- and the
//! engines read it back by the same key. Two expressions at one span read each
//! other's facts, and the program computes something else with no error.

use grasm_syntax::ast::{Block, Decl, Expr, Stmt};
use grasm_syntax::walk::{self, Part};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// Every span of `program` that two expressions share, or an expression and an
/// assignment, whose width is filed the same way.
///
/// Two that may: `x += 1` as a match arm's body is a block of that one
/// statement, and a block has no width; and a function with contracts hands
/// its parameters to each check by one name at one place ([T-CONTRACT-REQUIRES]).
fn shared(program: &grasm_sema::loader::Program) -> Vec<(u32, u32, Vec<String>)> {
    fn kind(e: &Expr) -> String {
        match e {
            Expr::Ident(n) => format!("the name {}", n.name),
            _ => format!("{e:?}")
                .chars()
                .take_while(|c| c.is_alphanumeric())
                .collect(),
        }
    }
    fn go(p: Part, at: &mut BTreeMap<(u32, u32), Vec<String>>) {
        let found = match p {
            Part::Expr(e) => Some((e.span(), kind(e))),
            Part::Stmt(Stmt::Assign { span, .. }) => Some((*span, "Assign".to_string())),
            _ => None,
        };
        if let Some((s, k)) = found {
            at.entry((s.start, s.end)).or_default().push(k);
        }
        walk::parts(p, &mut |q| go(q, at));
    }
    let mut at = BTreeMap::new();
    for f in &program.files {
        for d in &f.module.decls {
            let mut body = |b: &Block| b.stmts.iter().for_each(|s| go(Part::Stmt(s), &mut at));
            match d {
                Decl::Fn(f) => body(&f.body),
                Decl::Test(t) => body(&t.body),
                Decl::Bench(b) => body(&b.body),
                Decl::Const(c) => go(Part::Expr(&c.init), &mut at),
                _ => {}
            }
        }
    }
    at.into_iter()
        .filter(|((a, b), ks)| {
            let one_name = a == b && ks.iter().all(|k| k.starts_with("the name") && *k == ks[0]);
            ks.len() > 1 && !one_name && *ks != ["Block", "Assign"]
        })
        .map(|((a, b), ks)| (a, b, ks))
        .collect()
}

fn programs(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for e in entries.flatten() {
        let p = e.path();
        if p.is_dir() {
            if !p.ends_with("target") && !p.ends_with(".git") {
                programs(&p, out);
            }
        } else if p.extension().is_some_and(|x| x == "gr") {
            out.push(p);
        }
    }
}

#[test]
fn no_two_expressions_of_the_corpus_share_a_span() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let mut files = Vec::new();
    for d in [
        "spec/conformance",
        "scripts/fixtures",
        "compiler",
        "examples",
    ] {
        programs(&root.join(d), &mut files);
    }
    assert!(files.len() > 500, "{} programs found", files.len());
    let mut wrong: BTreeMap<String, (usize, String)> = BTreeMap::new();
    for path in &files {
        let Ok(program) = grasm_sema::loader::load_from_disk(path) else {
            continue;
        };
        for (a, b, kinds) in shared(&program) {
            let n = wrong
                .entry(kinds.join(" and "))
                .or_insert((0, format!("{} {a}..{b}", path.display())));
            n.0 += 1;
        }
    }
    assert!(wrong.is_empty(), "{wrong:#?}");
}
