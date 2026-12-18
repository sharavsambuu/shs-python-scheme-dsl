# Runtime, CLI & Standard-Library Roadmap (Post-Trading-Lab Review)

> **Why this file exists.** These tasks were surfaced directly while building and
> modernizing `shs-scheme-trading-exps` (`T-110`–`T-141`: 29 `(define-strategy ...)`
> strategies, 19 standalone `.scm` curriculum experiments, typed wire events,
> Scheme-native `define-test-suite` specs, Durenard multi-symbol swarms, and
> 4-slice portfolio backtests under the `5,000,000`-step budget).

Every task below records **what motivated it**, **the exact gap observed**, and
**the target design** in `shslisp`.

---

## 1. Runtime, CLI & Evaluator Track (`R-01`–`R-04`)

| ID | Task | Priority | Status | Primary Files |
|---|---|---|---|---|
| `R-01` | Generic `--plugin <module[:attr]>` CLI flag & `SHS_PLUGINS` loader | P1 | DONE | `shslisp/__main__.py`, `shslisp/embed.py` |
| `R-02` | Multi-frame Scheme call-stack trace on `LispError` | P1 | DONE | `shslisp/evaluator.py`, `shslisp/errors.py` |
| `R-03` | Per-procedure step hotspot profiler (`measure_calls`) & `_run` macro/lookup fast-path | P1 | DONE | `shslisp/evaluator.py`, `shslisp/builtins.py` |
| `R-04` | Windows `tmp_path` backslash & CWD hygiene in `tests/` | P2 | DONE | `tests/test_ports.py`, `tests/test_library.py`, `tests/test_r7rs.py`, `tests/test_srfi.py` |

### `R-01` — Generic `--plugin` CLI & `SHS_PLUGINS`
* **Motivation & Origin:** `shslisp/embed.py` already provides `install_extension(env, extension)` and `make_env(..., extensions=[...])`, yet `shslisp/__main__.py` only exposes a hardcoded `tetris: bool = False` toggle. Because of this gap, `shs-scheme-trading-exps` had to maintain its own `python -m host.scm` launcher wrapper instead of running scripts directly with `shs`.
* **Target Design:** Add repeatable `--plugin module.path[:attr]` (default attribute `install`) and `SHS_PLUGINS` env var support in `shslisp/__main__.py` for `run`, `-e`, and `repl`, delegating to `install_extension`.
* **Shipped:** `--plugin` is a repeatable top-level flag; `SHS_PLUGINS` (`os.pathsep`-separated) is merged with it (one install per spec), resolved eagerly by `load_plugins` (`MOD[:ATTR]`, default `install`), and passed to `make_env(..., extensions=...)` for `run`, `-e` and `repl`. A bad spec exits `1` with `shs: plugin 'SPEC': ...` on stderr. The gosh-style scan also skips option values now, so a plugin flag may sit between `shs` and the script path without hiding the script. Pinned by `test_r01_plugin_cli_tdd.py`.

### `R-02` — Multi-Frame Scheme Call-Stack Trace on `LispError`
* **Motivation & Origin:** Combinator-heavy Scheme code (`define-strategy`, `wrap-pure-stake`, `step-bets`, `step-swarm`) nests multiple closures before hitting a runtime `LispTypeError` or `LispBudgetError`. `_Budget.sources` in `shslisp/evaluator.py` already tracks the active `SourceLocation` stack, but `_attach_eval_source` currently keeps only the single innermost location (`budget.sources[-1]`).
* **Target Design:** Capture a bounded call-frame snapshot (top $N$ frames / call sites) onto `LispError.traceback` when an error unwinds, and render a concise multi-line Scheme backtrace in `LispError.__str__()` (or `format_traceback()`) without breaking existing single-line substring assertions.
* **Shipped:** `LispError.traceback` (class default `()`, class-level annotation) is filled by `_attach_eval_source` from the first — deepest — handler that sees the escaping error: unique non-`None` spans from `budget.sources`, innermost first, capped at `TRACEBACK_FRAMES = 32`. `LispError.format_traceback()` renders `Scheme traceback (innermost first):` + one `at file:line:col` line per frame + the single-line message; `str(exc)` and `exc.source` are unchanged, so every historical substring assertion still holds. `evaluate_program` also accepts the `(form, SourceLocation)` pairs `read_all_located` returns, so a host can read with spans and run the result directly. Pinned by `test_r02_callstack_traceback_tdd.py`.

### `R-03` — Step Hotspot Profiler & `_run` Fast-Path / Macro Cache
* **Motivation & Origin:** After adding typed wire events and v2 sizing dispatch in `shs-scheme-trading-exps`, `test_portfolio_scales_chunk_for_the_step_budget` (1,200 bars × 4 slices) hit `LispBudgetError` (`5,000,000` steps) at `chunk_bars = 600` and `500`, forcing the trading host to shrink portfolio chunks (`2 * n_slices + 1`). Meanwhile, `measure_steps` only reports a single total integer, giving no visibility into *which* Scheme procedures spent the steps.
* **Target Design:**
  1. Add a lightweight `measure_calls` / `profile_calls` hook alongside `measure_steps` that aggregates step & call counts per procedure name.
  2. Optimize `_run` hot paths in `shslisp/evaluator.py` (skip `_find_macro` when `head` resolves to a cached non-macro binding or literal, and cache `SyntaxRules` macro expansions per call-site form where safe) to cut per-bar step counts and Python wall-clock time.
* **Shipped:**
  1. `measure_calls(thunk) -> (result, steps, counts)` — same private-budget swap as `measure_steps` (caller's steps untouched, `STEPS_BUDGET` still armed), tallying applications per name for tail-called closures (`_run`), non-tail closures and primitives (`apply_procedure`, so `map`/`apply` calls are included). `_Budget.calls` is `None` for ordinary evaluation, so profiling costs one `is not None` test on the hot path.
  2. `_run` fast paths, both semantics-preserving: the reader-span probe is inlined and skips atoms (no source-table hit for a literal), and the ~35-comparison special-form dispatch now runs only for heads in `_SPECIAL_FORMS` or `_DISPATCH_ONLY` — a plain application goes straight to evaluation, with `_find_macro` still probed first so a macro keeps shadowing `variant-match` / `%srfi241-quasiquote` exactly as before. Measured on a 200k-iteration tail loop and a 50k-iteration `syntax-rules` loop: ~17% and ~26% less wall-clock with **identical** step counts (170 steps for the ten-iteration macro loop), so no budget behaviour moved. Pinned by `test_r03_profiler_and_fastpath_tdd.py`.

### `R-04` — Windows Path & CWD Hygiene in `tests/`
* **Motivation & Origin:** Running the full `shslisp` test suite on Windows showed 11 failures out of 1,186 tests: `test_ports.py`, `test_library.py`, and `test_r7rs.py` interpolate raw `tmp_path` strings containing `\` into Scheme string literals (turning `\t` or `\b` into control characters), and `test_srfi.py` assumes CWD is the `shs-python-scheme-dsl` root.
* **Target Design:** Use `.as_posix()` or escaped paths in Scheme string templates and `Path(__file__).resolve().parents[1]` for repo-relative test fixtures.
* **Shipped:** every `tmp_path`/`Path` interpolated into a Scheme string literal in `test_ports.py`, `test_library.py` and `test_r7rs.py` goes through `.as_posix()` (a raw Windows path would feed `\t`, `\b`, ... to the reader as escapes); `test_srfi.py` resolves `shslisp/srfi1.scm` from `REPO_ROOT = Path(__file__).resolve().parents[1]`; `docs/HARDENING_TASKS.md` no longer cites an uncommitted CI workflow as if it existed. Full suite green on Windows (1,194 passed).

---

## 2. Standard-Library SRFI Track (`S14`–`S18`)

See [`SRFI_TASKS.md`](SRFI_TASKS.md) (`## Open`) for the full scope, user value, and deviation specs.

| ID | Task | Status | Shipped as |
|---|---|---|---|
| `S14` | `(srfi 125)` hash tables — `O(1)` tables replacing `O(N)` `assoc`/`assq` scans | DONE | `shslisp/srfi125.py` |
| `S15` | `(srfi 132)` sorting — Python Timsort behind the caller's comparator | DONE | `shslisp/srfi132.py` |
| `S16` | `(srfi 64)` testing — assertion macros, groups, and the simple runner | DONE | `shslisp/srfi64.scm` |
| `S17` | `(srfi 180)` JSON — `json-read` / `json-write` over the stdlib `json` | DONE | `shslisp/srfi180.py` |
| `S18` | `(srfi 28)` `format` + `(srfi 152)` string utilities | DONE | `shslisp/srfi28.py`, `shslisp/srfi152.py` |

Each library is import-only in **both** profiles — `(import (srfi 125))` opts
in, and the primitives install into the library's own scope on first import.
The DSL profile's feature list is pinned by `tests/test_profile.py`, so the
wave deliberately does not extend it. The audited export lists live in
`shslisp/library.py`; the locked surface test is
`tests/test_s14_to_s18_srfis_tdd.py`.

---

## 3. Stage 11B Study Session Track (`R-05`–`R-09`)

> **Why this wave exists.** These tasks were surfaced while running the Stage 11B
> pre-registered studies (49–58) of `shs-scheme-trading-exps` on 2026-12-18, and
> mirror the `shslisp`-side findings of that repo's DSL review
> (`F-1`–`F-15`, 2026-12). Only the findings that belong to `shslisp` itself are
> recorded here; the host-side ones (F-2 aggregation kernels, F-6 research-seam
> sprawl, F-8 data loading, F-9–F-15 study workflow) stay in that review and its
> follow-ups. Every number quoted below was measured on the 0.3.1 build
> (Windows, Python 3.14). R-06 and R-07 are improvements to libraries already
> landed as S15 and S17 — they add no new SRFI claim.

| ID | Task | Priority | Status | Primary Files |
|---|---|---|---|---|
| `R-05` | `shs run FILE --flag` script args without `--`, and a documented `*command-line-args*` | P1 | DONE | `shslisp/__main__.py`, `docs/language.md`, `README.md` |
| `R-06` | `(srfi 132)` numeric sort: accept an `f64vector` + a native `<` fast path | P1 | DONE | `shslisp/srfi132.py`, `docs/srfi.md` |
| `R-07` | `(srfi 180)` JSON: an explicit `json-object` constructor + the documented object/array inference | P2 | DONE | `shslisp/srfi180.py`, `docs/srfi.md` |
| `R-08` | A scoped step-budget override (`call-with-step-budget`) | P2 | DONE | `shslisp/evaluator.py`, `docs/quant_stuffs/README.md` |
| `R-09` | Interpreter throughput: numeric hot-loop baseline + per-step cost reduction | P2 | DONE | `shslisp/evaluator.py`, `docs/quant_stuffs/README.md` |

Suggested order: `R-05` → `R-06` → `R-07` → `R-08` → `R-09` (the first two are
small and unblock parameterised study scripts and the sort hot path; `R-09` is
the only one that needs a measurement pass before any code). All five landed
on 2026-12-18; the locked suites are `tests/test_r05_script_args_tdd.py`,
`tests/test_r06_srfi132_numeric_sort_tdd.py`,
`tests/test_r07_srfi180_json_object_tdd.py`,
`tests/test_r08_step_budget_tdd.py` and `tests/test_r09_throughput_tdd.py`.

### `R-05` — `shs run FILE --flag` without `--`, and a documented `*command-line-args*`

* **Motivation & Origin (measured):** a study script that wants `--only lockbox`
  or `--workers 6` cannot be written against today's CLI. `shs run FILE --only
  lockbox` dies in `argparse` with the top-level usage line and exit 1, because
  the `run` subparser's `args` positional is `nargs="*"` and any token starting
  with `-` is read as an option; `shs run FILE -- --only lockbox` works and binds
  `(--only lockbox)` to `*command-line-args*`. Neither `docs/language.md` nor
  `README.md` mentions the `--` separator — each names `*command-line-args*` on a
  single line only — so the workaround is undiscoverable. (The trading repo's
  own headless launcher has the same gap on its side: it never binds the
  variable, which is why its studies reached for `get-environment-variable`
  instead.)
* **Target Design:**
  1. in `run`, let `args` swallow the rest of the command line verbatim
     (`argparse.REMAINDER`, or split argv at the first `--` before parsing) so
     `shs run FILE --only lockbox` binds `("--only" "lockbox")` and the `--`
     form keeps working;
  2. document the contract in `docs/language.md` and `README.md`: the list is
     the tokens after `FILE`, `--` is optional, `(command-line)` still returns
     the whole argv;
  3. keep the no-args case unchanged — the variable is simply `()`.
* **Gate:** `shs run FILE --flag v` and `shs run FILE -- --flag v` bind the same
  list; a script with no arguments sees `()`; pinned by a new locked TDD test
  under `tests/`; `tests/test_r01_plugin_cli_tdd.py` stays green (the gosh-style
  scan must not treat a script's `--flag` as an `shs` option).
* **Shipped:** `_run_command_index` + `_split_script_args` in
  `shslisp/__main__.py` split the tail off before `argparse` sees it, and
  `_dispatch` passes it as `script_args` — so `shs run FILE --only lockbox`, the
  `--` form and the gosh-style `shs FILE --only lockbox` all bind
  `("--only" "lockbox")`. The parser epilog, `docs/language.md` and `README.md`
  document the contract. Pinned by `tests/test_r05_script_args_tdd.py`.

### `R-06` — `(srfi 132)` numeric sort: accept an `f64vector`, and a native `<` fast path

* **Motivation & Origin (measured):** two gaps in one library, both hit while
  sorting statistic vectors in the Stage 11B studies.
  1. **An `f64vector` is rejected.** `(vector-sort < v)` over an `(srfi 160 f64)`
     vector raises `LispTypeError: vector-sort: expected a vector, got
     #<f64vector of 50000>` — the argument gate only accepts the core `Vector`,
     so the numeric-vector library and the sorting library do not compose.
     `docs/srfi.md` lists the mutation/median deviations but says nothing about
     numeric vectors, so this is an undocumented wall rather than a declared one.
  2. **Every comparison calls back into Scheme.** `(list-sort < xs)` over 50,000
     integers took **2.32 s** wall, against **0.012 s** for Python's `sorted` on
     the same list (≈ 190×): the C Timsort is fine, the cost is the
     `cmp_to_key` three-way adapter calling the Scheme comparator through
     `apply_procedure` on every comparison. The trading host sorts 419,690
     floats twice per symbol, so this is the hottest non-kernel call of a
     research campaign.
* **Target Design:**
  1. accept an `f64vector` (and any SRFI-160 numeric vector that exposes its
     buffer) in `vector-sort`, `vector-stable-sort` and `vector-sorted?`,
     answering the same type it was handed;
  2. when the comparator is the core `<`, `>`, `<=` or `>=` (an identity check
     against the primitive object), sort natively — `sorted(items)` /
     `sorted(items, reverse=True)` — with no closure call per comparison; every
     other comparator keeps the `cmp_to_key` path exactly as it is;
  3. write both rules into `docs/srfi.md`: the numeric-vector acceptance and the
     fast-path contract (same answer, shorter route).
* **Gate:** `(vector-sort < #f64(3.0 1.0 2.0))` answers `#f64(1.0 2.0 3.0)`; the
  `f64vector` rejection becomes a fixed test; the fast path and the closure path
  return identical results on a randomized property test; a bounded 50k-sort
  perf case joins the `tests/test_perf_smoke.py` style; the locked surface test
  `tests/test_s14_to_s18_srfis_tdd.py` stays green.
* **Shipped:** `_vector_items` / `_rebuild_vector` in `shslisp/srfi132.py`
  accept an SRFI-160 numeric vector and answer the same typecode (complex
  typecodes refused loudly); `_native_direction` recognises the core `<` / `>`
  by identity (the `<` / `>` functions are now the module-level `_less` /
  `_greater` in `shslisp/builtins.py`) and `_sorted` / `_ordered_adjacent` take
  the native path when every element is a plain number. Measured: `(list-sort <
  xs)` over 50,000 integers went **2.32 s → 0.012 s** (~190×). Documented in
  `docs/srfi.md`; pinned by `tests/test_r06_srfi132_numeric_sort_tdd.py`.

### `R-07` — `(srfi 180)` JSON: an explicit `json-object` constructor, and the rule written down

* **Motivation & Origin (measured):** `json-write` infers object-vs-array from
  the entries: a proper list of two elements whose first element is a
  string/symbol/keyword *is* a key/value pair. So
  `(json-write (list (cons "a" 1) (list "b" 2)))` answers `{"a": 1, "b": 2}`
  while `(json-write (list (list "a" 1 2) (list "b" 2)))` answers
  `[["a", 1, 2], ["b", 2]]` — one extra cell on one row silently changes the
  whole document's shape. Study payloads built by hand hit this, and the
  inference rule (in `shslisp/srfi180.py`'s object check) is documented nowhere
  in `docs/srfi.md`.
* **Target Design:**
  1. an explicit constructor `(json-object (k . v) ...)` returning an opaque
     value that `json-write` always serialises as a JSON object, plus
     `(json-object? x)`; inside one, a two-element list is a key/value entry and
     nothing else;
  2. keep the implicit inference for backwards compatibility and write the rule
     down in `docs/srfi.md` (the SRFI 180 deviations list) with the two example
     outputs above;
  3. keep `(srfi 180)` import-only in both profiles; the new names join the
     audited export list in `shslisp/library.py`.
* **Gate:** `(json-write (json-object (cons "a" 1) (cons "b" (list 1 2))))`
  answers `{"a": 1, "b": [1, 2]}`; a two-element list row inside `json-object`
  is an entry; every existing inference case is unchanged; the locked surface
  test `tests/test_s14_to_s18_srfis_tdd.py` is updated in the same change; a
  `json-read` → `json-write` round trip stays stable.
* **Shipped:** `JsonObject` in `shslisp/types.py` (opaque, printed
  `#<json-object>`), `_json_object` / `_json_object_p` and a `JsonObject`
  branch in `_to_json` in `shslisp/srfi180.py`; the two names join
  `_SRFI180_EXPORTS` in `shslisp/library.py`; the inference rule and the new
  constructor are written down in `docs/srfi.md`. Pinned by
  `tests/test_r07_srfi180_json_object_tdd.py`.

### `R-08` — A scoped step-budget override (`call-with-step-budget`)

* **Motivation & Origin:** `STEPS_BUDGET` is a module global in
  `shslisp/evaluator.py` (five million steps). A script that legitimately needs
  more has no supported way to ask: the only options are editing the constant or
  monkeypatching the module — which is what the trading repo's headless launcher
  does (assign the global around the call, restore it in a `finally`). `measure_steps`
  and `measure_calls` exist as Python helpers, but no scoped override does.
  `docs/quant_stuffs/README.md` §17 already lists "A configurable step budget or
  a chunking helper" as a want.
* **Target Design:** a core primitive `(call-with-step-budget N thunk)` that
  installs `N` as the budget for the dynamic extent of `thunk` and restores the
  previous value on normal return and on escape (an error unwinds through the
  same `finally`); document it next to `measure_steps` in the step-budget section
  of `docs/quant_stuffs/README.md`.
* **Gate:** a thunk that exceeds the default budget raises `LispBudgetError`
  outside the override and completes inside `(call-with-step-budget 10000000
  (lambda () ...))`; the budget after the call is the one before it, including
  when the thunk raises; nested overrides restore in LIFO order; pinned by a new
  locked TDD test under `tests/`.
* **Shipped:** `_Budget.limit` (initialised from `STEPS_BUDGET`, checked in
  `_charge`) and `call_with_step_budget(steps, thunk)` in
  `shslisp/evaluator.py`; the primitive `(call-with-step-budget N thunk)` is
  installed in `shslisp/builtins.py` next to `apply`, with argument gates
  (exact non-negative integer, a procedure). Documented in
  `docs/quant_stuffs/README.md` §11 and `docs/lisp_tutorial/appendix-a-reference.md`;
  pinned by `tests/test_r08_step_budget_tdd.py`.

### `R-09` — Interpreter throughput: a numeric hot-loop baseline, then per-step cost

* **Motivation & Origin (measured):** a 100,000-iteration tail loop
  `(let loop ((i 0) (acc 0)) (if (= i 100000) acc (loop (+ i 1) (+ acc 1))))`
  takes **2.42 s** on this build (≈ 41k iterations/s); the trading repo's review
  measured ≈ 18k iter/s for a heavier rule body. That ceiling is what pushed
  every Stage 11B study into Python runners: a per-bar Scheme loop over a
  ten-year M30 series (≈ 100k bars × 4 slices) is minutes, not seconds. `R-03`
  already cut 17–26% with dispatch fast paths; what remains is the per-step cost
  itself, and there is no written baseline for it.
* **Target Design:**
  1. **measure first, not a rewrite:** profile the loop above with
     `measure_calls` and a Python `cProfile` pass, and write the per-step
     breakdown (dispatch vs `apply_procedure` vs numeric primitives) into the
     performance section of `docs/quant_stuffs/README.md`, so the next change has
     a number to beat;
  2. then the cheapest wins in `shslisp/evaluator.py` — for the fixed-arity
     numeric primitives (`+`, `-`, `<`, `=`), call the primitive directly instead
     of building an `args` list and going through the generic `apply_procedure`
     frame per application; no new special form, no change to evaluation order;
  3. hold the `R-03` line: **identical step counts** for every existing test, and
     the `tests/test_perf_smoke.py` bounds still hold.
* **Gate:** the baseline is written down before the change; the same loop runs at
  least 1.5× faster; every step-count assertion in the suite is unchanged;
  `tests/test_r03_profiler_and_fastpath_tdd.py` stays green.
* **Shipped (measured):** the 100k tail loop went **2.42 s → 1.32 s** (≈1.8×)
  with **identical** step counts (`(spin 100)` = 1121, `(+ 1 2)` = 4). The
  fast paths: one lookup per symbolic head (`_run` reuses the macro probe's
  value via `_NOT_FOUND`), symbol/literal operands charged inline
  (`_eval_operand`), primitives called through `_call_primitive` with the
  budget in hand, and the two-plain-number case of `+`, `=`, `<`, `>` answered
  directly (`_two_plain_numbers`, `_add`, `_numeric_eq`, `_less`, `_greater`).
  The baseline and the after-number are recorded in
  `docs/quant_stuffs/README.md` §11; pinned by `tests/test_r09_throughput_tdd.py`.

