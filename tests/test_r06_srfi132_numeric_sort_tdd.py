"""Locked Frontier TDD suite for R-06: SRFI-132 numeric vectors and the native fast path.

Two gaps the Stage 11B studies hit:

1. `(vector-sort < f64vector)` raised `expected a vector, got #<f64vector ...>` —
   the sorting library and the numeric-vector library did not compose;
2. every comparison called back into Scheme through `cmp_to_key`, so a 50,000
   element `(list-sort < xs)` took ~2.3 s against 0.012 s for Python's `sorted`.

The fast path is only for the core `<` / `>` over plain numbers; a shadowed
comparator, `<=` / `>=`, and non-numeric elements keep the exact closure path.
"""
from __future__ import annotations

import random
import time

import pytest

from shslisp import make_env, run
from shslisp.errors import LispError


def _env() -> object:
    env = make_env(profile="r7rs")
    run("(import (srfi 132) (srfi 160 f64) (srfi 160 base))", env)
    return env


def test_vector_sort_accepts_f64vector_and_keeps_type() -> None:
    env = _env()
    assert run("(f64vector? (vector-sort < (f64vector 3.0 1.0 2.0)))", env) is True
    assert run("(f64vector-ref (vector-sort < (f64vector 3.0 1.0 2.0)) 0)", env) == 1.0
    assert run("(f64vector-ref (vector-sort < (f64vector 3.0 1.0 2.0)) 2)", env) == 3.0


def test_vector_sort_descending_with_gt() -> None:
    env = _env()
    assert run("(f64vector-ref (vector-sort > (f64vector 3.0 1.0 2.0)) 0)", env) == 3.0


def test_vector_sorted_on_f64vector() -> None:
    env = _env()
    assert run("(vector-sorted? < (f64vector 1.0 2.0 3.0))", env) is True
    assert run("(vector-sorted? < (f64vector 3.0 1.0 2.0))", env) is False
    assert run("(vector-sorted? > (f64vector 3.0 2.0 1.0))", env) is True


def test_vector_sort_subrange_on_f64vector() -> None:
    env = _env()
    assert run("(f64vector-ref (vector-sort < (f64vector 3.0 1.0 2.0) 0 2) 0)", env) == 1.0
    assert run("(f64vector-ref (vector-sort < (f64vector 3.0 1.0 2.0) 0 2) 1)", env) == 3.0


def test_complex_vector_is_refused_loudly() -> None:
    env = _env()
    with pytest.raises(LispError) as info:
        run("(vector-sort < (make-c64vector 2 1.0))", env)
    assert "has no order" in str(info.value)


def test_native_and_closure_paths_agree() -> None:
    env = _env()
    xs = [random.Random(7).randrange(1000) for _ in range(200)]
    literal = "(list " + " ".join(str(x) for x in xs) + ")"
    native = run(f"(list-sort < {literal})", env)
    closure = run(f"(list-sort (lambda (a b) (< a b)) {literal})", env)
    assert native == closure == sorted(xs)
    native_desc = run(f"(list-sort > {literal})", env)
    closure_desc = run(f"(list-sort (lambda (a b) (> a b)) {literal})", env)
    assert native_desc == closure_desc == sorted(xs, reverse=True)


def test_le_ge_keep_the_closure_path() -> None:
    env = _env()
    assert run("(list-sort <= '(3 1 2))", env) == [1, 2, 3]
    assert run("(list-sort >= '(3 1 2))", env) == [3, 2, 1]


def test_non_numeric_elements_keep_the_scheme_error() -> None:
    env = _env()
    with pytest.raises(LispError) as info:
        run('(list-sorted? < (list "b" "a"))', env)
    assert "expected a number" in str(info.value)


def test_nan_keeps_the_closure_answer() -> None:
    env = _env()
    # `(< nan 1.0)` is #f, so the closure path calls `(1.0 nan)` sorted; the
    # native check must give the same answer rather than Python's `<=` rule.
    assert run("(vector-sorted? < (f64vector 1.0 +nan.0))", env) is True


def test_sort_50k_is_fast() -> None:
    env = _env()
    build = (
        "(define xs (let loop ((i 0) (acc (list))) "
        "(if (= i 50000) acc (loop (+ i 1) (cons (modulo (* i 7919) 50000) acc)))))"
    )
    run(build, env)
    t0 = time.time()
    run("(list-sort < xs)", env)
    elapsed = time.time() - t0
    # Native: ~0.01 s here; the closure path was ~2.3 s. 1 s keeps ~80× headroom
    # while still catching a regression to the per-comparison Scheme call.
    assert elapsed < 1.0, f"list-sort 50k took {elapsed:.2f}s"
