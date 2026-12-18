"""Locked Frontier TDD suite for R-09: the trampoline's application path.

Measured on this build (Windows, Python 3.14), before → after:

* `(let loop ((i 0) (acc 0)) (if (= i 100000) acc (loop (+ i 1) (+ acc 1))))`
  took 2.42 s → 1.32 s (~1.8×) with **identical** step counts;
* `(spin 100)` spends 1121 steps either way — the fast paths charge exactly the
  step a nested `evaluate` charged, so the budget means the same thing.

The fast paths: a symbolic head is looked up once (the macro probe and the
application share it), symbol/literal operands are charged inline, and the
two-plain-number case of `+`, `=`, `<`, `>` answers without the tower's
per-argument gates. Everything else keeps the general path.
"""
from __future__ import annotations

import time

import pytest

import shslisp.evaluator as evaluator
from shslisp import make_env, run
from shslisp.errors import LispError, LispTypeError

_SPIN = "(define (spin n) (let loop ((i 0)) (if (= i n) i (loop (+ i 1)))))"


def _env() -> object:
    env = make_env(profile="r7rs")
    run(_SPIN, env)
    return env


def test_step_counts_are_unchanged() -> None:
    env = _env()
    assert evaluator.measure_steps(lambda: run("(+ 1 2)", env)) == (3, 4)
    assert evaluator.measure_steps(lambda: run("(= 1 2)", env)) == (False, 4)
    assert evaluator.measure_steps(lambda: run("(< 1 2)", env)) == (True, 4)
    assert evaluator.measure_steps(lambda: run("(spin 100)", env)) == (100, 1121)


def test_numeric_fast_paths_answer_the_same() -> None:
    env = _env()
    assert run("(+ 1 2)", env) == 3
    assert run("(+ 1 2.0)", env) == 3.0
    assert run("(+ 1/2 1)", env) == run("(/ 3 2)", env)
    assert run("(= 1 1)", env) is True
    assert run("(= 1 1.0)", env) is True
    assert run("(< 1 2)", env) is True
    assert run("(> 1 2)", env) is False
    assert run("(< 1 2 3)", env) is True  # three operands: the general chain
    with pytest.raises(LispTypeError):
        run("(+ #t 1)", env)
    with pytest.raises(LispTypeError):
        run("(= #f 0)", env)
    with pytest.raises(LispTypeError):
        run('(< "a" "b")', env)


def test_shadowed_head_is_honoured() -> None:
    env = _env()
    assert run("(let ((+ (lambda (a b) (* a b)))) (+ 2 3))", env) == 6
    assert run("(let ((< (lambda (a b) (> a b)))) (< 2 1))", env) is True


def test_macro_head_still_wins() -> None:
    env = _env()
    run("(define-syntax twice (syntax-rules () ((twice x) (+ x x))))", env)
    assert run("(twice 21)", env) == 42


def test_unbound_head_is_still_loud() -> None:
    env = _env()
    with pytest.raises(LispError) as info:
        run("(no-such-procedure 1 2)", env)
    assert "unbound symbol" in str(info.value)


def test_tail_loop_100k_under_bound() -> None:
    env = _env()
    loop = (
        "(let loop ((i 0) (acc 0)) "
        "(if (= i 100000) acc (loop (+ i 1) (+ acc 1))))"
    )
    t0 = time.time()
    assert run(loop, env) == 100000
    elapsed = time.time() - t0
    # Measured ~1.3 s here; the pre-R-09 trampoline took ~2.4 s. 4 s is the
    # regression sentinel (the repo's perf-smoke convention), not a benchmark.
    assert elapsed < 4.0, f"100k tail loop took {elapsed:.2f}s"
