//! Every builtin free function, and the effect row calling one performs.
//!
//! **This is the only place either fact is written down.** The checker's list
//! of names, the effect system's three lists of what performs what, and the
//! conformance program that proves it are all derived from this table or
//! checked against it by a test that fails the build.
//!
//! It exists because they were four separate hand-maintained lists, and two of
//! them disagreed. `read_bytes` and `write_bytes` shipped with [L-LIB-BYTES]
//! beside `read_file` and `write_file`, were added to the checker's list and
//! not to the effect system's — so a function declaring `/ {}` could read any
//! file on the disk, and a package declaring `capabilities = []` could too.
//! That is the property [T-CAPABILITY] exists to provide, and it was open from
//! the day `bytes` shipped until it was found by reading the two lists side by
//! side (ProjectGold F35).
//!
//! Nothing about that bug was subtle. It was a name missing from a list nobody
//! had a reason to look at, and no test could see it because every test was
//! written against one list or the other. The fix for *that* is not to be more
//! careful; it is to make the second list not exist.
//!
//! ## Adding a builtin
//!
//! Add it here, with its row. Everything else either follows or fails:
//!
//! * the checker's `BUILTIN_FREE_FNS` must contain exactly these names, or
//!   `builtin_names_agree_with_the_table` fails;
//! * an effectful one must be named in `spec/conformance/T-EFFECT-BUILTIN.gr`
//!   inside a function declaring that row, or
//!   `every_effectful_builtin_is_named_in_conformance` fails;
//! * and the row here is the row the checker charges, because the effect system
//!   reads this table and has no list of its own.

/// Every method that writes through its receiver rather than returning a new
/// value.
///
/// Here because it was written out in four places -- twice in the checker's
/// region and task guards, once in the interpreter's gate on the in-place
/// mutation path, once in the backend's -- and the four could disagree.
/// Adding `fill` and `copy_from` to `bytes` is how that was found: both were
/// in the checker, so a program using them typechecked, and neither was in
/// the interpreter's gate, so `b.fill(0)` reported "no method `fill`" at run
/// time on a value that has one.
///
/// A method listed here must be implemented in `mutate_in_place`, and the
/// checker must call `require_mutable` for it.
pub const MUTATING_METHODS: &[&str] = &[
    "push",
    "pop",
    "set",
    "delete",
    "sort",
    "sort_by",
    "remove",
    "fill",
    "copy_from",
    "push_str",
    "push_byte",
    "push_bytes",
];

/// The effects a builtin performs. Empty means it reaches nothing outside the
/// program — `bytes_of` converts a list, and `panic` ends the process without
/// observing anything.
pub struct Builtin {
    pub name: &'static str,
    pub row: &'static [&'static str],
    /// How a recording treats this call. See [`Journal`].
    pub journal: Journal,
}

/// What a record-and-replay journal does with a builtin.
///
/// This is the same question the effect row answers, asked once more precisely:
/// the row says *whether* a call touches the world, and this says *what a
/// replay owes the program* when it does. Both live here so neither can drift
/// from the other, and so the answer for a new builtin has to be written down
/// rather than defaulted to.
#[derive(PartialEq, Eq, Clone, Copy, Debug)]
pub enum Journal {
    /// Nothing outside the program is involved, so a replay changes nothing.
    Untouched,
    /// The answer came from outside and must come from the journal instead:
    /// the clock, a file, a socket, another process.
    Recorded,
    /// The call is the program *speaking* to the person watching it. Replaying
    /// it means doing it again for real — a replay whose output you cannot see
    /// is not worth running.
    ///
    /// `net_workers` is the other kind: a call that only runs the program's
    /// own code, whose every reach into the world is a call of its own with a
    /// record of its own. Replaying it means running that code again, against
    /// those records — which is why a journaled run keeps its workers on one
    /// thread, in index order ([L-LIB-NET-WORKERS]).
    Repeated,
}

/// Every name a built-in method has, of whatever type.
pub const METHODS: &[&str] = &[
    "abs",
    "acos",
    "all",
    "any",
    "as_f64",
    "as_i64",
    "asin",
    "at",
    "atan",
    "atan2",
    "bit_and",
    "bit_not",
    "bit_or",
    "bit_xor",
    "byte_len",
    "cbrt",
    "ceil",
    "chars",
    "checked_add",
    "checked_mul",
    "checked_sub",
    "cmp",
    "code_at",
    "codes",
    "concat",
    "contains",
    "copy_from",
    "cos",
    "cosh",
    "count_ones",
    "delete",
    "ends_with",
    "entries",
    "enumerate",
    "exp",
    "expect",
    "fill",
    "filter",
    "find",
    "first",
    "floor",
    "fold",
    "from_bits",
    "get",
    "has",
    "hypot",
    "index_of",
    "is_empty",
    "is_finite",
    "is_nan",
    "is_none",
    "is_some",
    "join",
    "keys",
    "last",
    "leading_zeros",
    "len",
    "lines",
    "ln",
    "log",
    "log10",
    "log2",
    "map",
    "max",
    "min",
    "pad_end",
    "pad_start",
    "par_filter",
    "par_map",
    "parse_float",
    "parse_int",
    "parse_int_base",
    "parse_u64",
    "parse_u64_base",
    "pop",
    "push",
    "push_byte",
    "push_bytes",
    "push_str",
    "remove",
    "repeat",
    "replace",
    "rev",
    "rotate_left",
    "rotate_right",
    "round",
    "saturating_add",
    "saturating_mul",
    "saturating_sub",
    "set",
    "shl",
    "shr",
    "sin",
    "sinh",
    "slice",
    "sort",
    "sort_by",
    "split",
    "sqrt",
    "starts_with",
    "substr",
    "sum",
    "swap_bytes",
    "tan",
    "tanh",
    "to_base",
    "to_bits",
    "to_bytes",
    "to_char",
    "to_degrees",
    "to_fixed",
    "to_list",
    "to_lower",
    "to_radians",
    "to_str",
    "to_upper",
    "trailing_zeros",
    "trim",
    "trim_end",
    "trim_start",
    "try_i64",
    "unwrap_or",
    "ushr",
    "values",
    "words",
    "zip",
];

/// Reaching the world outside the program: the filesystem, the clock, the
/// environment, the terminal.
pub const IO: &str = "io";

/// The network.
pub const NET: &str = "net";

/// Running another program. Strictly larger than either `io` or `net`: a
/// program that can run `curl` has the network whether or not it declared
/// `net`, and one that can run `rm` has the filesystem. Folding it into `io`
/// would make every capability claim in the language weaker than it reads.
pub const PROC: &str = "proc";

/// Calling a C function. Also charged `io`, because what a C function does
/// cannot be known.
pub const UNSAFE: &str = "unsafe";

/// Concurrency.
pub const ASYNC: &str = "async";

/// Raw memory ([T-MEM-UNSAFE]): reading and writing bytes no Grasm value
/// owns. A capability of its own, as `net` and `proc` are: it is not `io`,
/// since nothing outside the process is reached, and a manifest saying
/// `["unsafe", "mem"]` tells a reader the package touches memory and does not
/// call C.
pub const MEM: &str = "mem";

const IO_ROW: &[&str] = &[IO];
const NET_ROW: &[&str] = &[NET];
const PROC_ROW: &[&str] = &[PROC];
const PURE: &[&str] = &[];
const ASYNC_ROW: &[&str] = &[ASYNC];
const MEM_ROW: &[&str] = &[MEM];

pub const BUILTINS: &[Builtin] = &[
    // --- channels between the tasks of a `concurrent` block
    // (docs/concurrency.md). Making one reaches nothing; the operations may
    // wait on another task, which is what `async` says. Nothing outside the
    // program is involved, so a replay changes nothing.
    Builtin {
        name: "chan_new",
        row: PURE,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "chan_send",
        row: ASYNC_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "chan_recv",
        row: ASYNC_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "chan_select",
        row: ASYNC_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "chan_close",
        row: ASYNC_ROW,
        journal: Journal::Untouched,
    },
    // --- the terminal ---
    Builtin {
        name: "print",
        row: IO_ROW,
        journal: Journal::Repeated,
    },
    Builtin {
        name: "eprint",
        row: IO_ROW,
        journal: Journal::Repeated,
    },
    Builtin {
        name: "input",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    // --- the filesystem ---
    Builtin {
        name: "read_file",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "write_file",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "read_bytes",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "read_bytes_at",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "append_bytes",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "file_size",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "sync_file",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "rename_file",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "write_bytes",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "file_exists",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "remove_file",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "make_dir",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "make_dir_new",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "list_dir",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    // --- the process's own surroundings ---
    Builtin {
        name: "args",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "env",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "now_millis",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "monotonic_millis",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "monotonic_nanos",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "sleep_millis",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    // Reading entropy is reaching outside the program, and two calls do not
    // agree — which is the same reason `now_millis` is charged. A pure function
    // that answered differently each time would break every promise the effect
    // row makes.
    Builtin {
        name: "random_bytes",
        row: IO_ROW,
        journal: Journal::Recorded,
    },
    // --- the network ---
    Builtin {
        name: "tcp_listen",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_listen_on",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_connect",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_accept",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_read",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_read_bytes",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_write",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_write_bytes",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "net_close",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "net_wait",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "net_port",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "tcp_peer",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    // Runs the program's own function on several threads. `f` may perform
    // `net` and nothing else, so the call performs exactly that.
    Builtin {
        name: "net_workers",
        row: NET_ROW,
        journal: Journal::Repeated,
    },
    Builtin {
        name: "udp_bind",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "udp_send",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "udp_recv",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "udp_recv_from",
        row: NET_ROW,
        journal: Journal::Recorded,
    },
    // --- other programs ---
    Builtin {
        name: "proc_run",
        row: PROC_ROW,
        journal: Journal::Recorded,
    },
    Builtin {
        name: "proc_pipeline",
        row: PROC_ROW,
        journal: Journal::Recorded,
    },
    // --- reaching nothing ---
    //
    // `bytes_of` converts a list. The other three end the program: they observe
    // nothing and return nothing, and charging them an effect would mean a
    // function could not assert an invariant without declaring `io`. That is a
    // deliberate exemption and it is the reason this row is written out rather
    // than left implied — a builtin with no row should be a decision, not an
    // omission, which is exactly the distinction F35 turned on.
    Builtin {
        name: "bytes_of",
        row: PURE,
        journal: Journal::Untouched,
    },
    // A buffer of a given size, every byte the same ([L-LIB-BYTES-WRITE]).
    // The constructor the writing methods need: `bytes_of` builds from a list,
    // which costs the list, and a program that wants a megabyte of zeroes to
    // write pixels into should not build a million boxed integers to get it.
    Builtin {
        name: "bytes_filled",
        row: PURE,
        journal: Journal::Untouched,
    },
    // The two builders ([L-LIB-BUILDER]): empty, and pure, as `bytes_filled`
    // is -- making one reaches nothing outside the program.
    Builtin {
        name: "str_builder",
        row: PURE,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "byte_builder",
        row: PURE,
        journal: Journal::Untouched,
    },
    // Raw memory ([L-LIB-MEM]). Each is `mem`, and a method on an `addr` is
    // charged the same row by the checker at its call site. Nothing outside
    // the process is involved, so a replay changes nothing.
    Builtin {
        name: "mem_alloc",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_free",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_addr",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_size_of",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_align_of",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    // A function's address ([T-FN-ADDR]). The function's own row is charged
    // too, by the effect pass, because its name is written as the argument.
    Builtin {
        name: "mem_fn_addr",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    // The calling thread's cell ([T-TLS]).
    Builtin {
        name: "mem_tls",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    // The runtime dialect ([T-RUNTIME]): a process cell, a literal's bytes
    // and their number, and the context switch. Refused outside a runtime
    // package by the checker; raw-memory operations inside one.
    Builtin {
        name: "mem_process",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_static",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "mem_static_len",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "ctx_switch",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "ctx_init",
        row: MEM_ROW,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "exit",
        row: PURE,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "panic",
        row: PURE,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "assert",
        row: PURE,
        journal: Journal::Untouched,
    },
    Builtin {
        name: "assert_eq",
        row: PURE,
        journal: Journal::Untouched,
    },
];

/// The row calling `name` performs, or empty if it is not a builtin.
pub fn row_of(name: &str) -> &'static [&'static str] {
    for b in BUILTINS {
        if b.name == name {
            return b.row;
        }
    }
    PURE
}

/// Whether `name` is a builtin free function.
pub fn is_builtin(name: &str) -> bool {
    BUILTINS.iter().any(|b| b.name == name)
}

/// Whether calling `name` performs `effect`.
pub fn performs(name: &str, effect: &str) -> bool {
    row_of(name).contains(&effect)
}

/// Every builtin that performs at least one effect.
pub fn effectful() -> impl Iterator<Item = &'static Builtin> {
    BUILTINS.iter().filter(|b| !b.row.is_empty())
}

/// What a replay owes a call to `name`. Unknown names are [`Journal::Untouched`]
/// — a user's own function is not a builtin and reads nothing the runtime knows
/// about.
pub fn journal_of(name: &str) -> Journal {
    BUILTINS
        .iter()
        .find(|b| b.name == name)
        .map(|b| b.journal)
        .unwrap_or(Journal::Untouched)
}

/// Every builtin whose answer a replay must supply from the journal.
pub fn recorded() -> impl Iterator<Item = &'static Builtin> {
    BUILTINS.iter().filter(|b| b.journal == Journal::Recorded)
}
