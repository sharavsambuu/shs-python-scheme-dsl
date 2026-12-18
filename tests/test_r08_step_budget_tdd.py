"""Locked Frontier TDD suite for R-08: `(call-with-step-budget N thunk)`.

`STEPS_BUDGET` is a module global; a script that legitimately needs more than
five million steps had no supported way to ask. The override is scoped: the
thunk gets N steps of its own, and the previous budget is restored on a normal
return, an error or an escape — nested overrides restore in LIFO order.
"""
from __future__ import annotations

import pytest

import shslisp.evaluator as evaluator
from shslisp import make_env, run
from shslisp.errors import LispBudgetError, LispError, LispTypeError

#: `(spin 100)` costs 1121 steps — comfortably over the 1000-step default the
#: tests install, comfortably under every override below.
_SPIN = "(define (spin n) (let loop ((i 0)) (if (= i n) i (loop (+ i 1)))))"


def _env() -> object:
    env = make_env(profile="r7rs")
    run(_SPIN, env)
    return env


@pytest.fixture
def tight_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """A 1000-step default so the default-vs-override contrast is fast and exact."""
    monkeypatch.setattr(evaluator, "STEPS_BUDGET", 1000)


def test_override_raises_the_ceiling(tight_default: None) -> None:
    env = _env()
    with pytest.raises(LispBudgetError):
        run("(spin 100)", env)
    assert run("(call-with-step-budget 100000 (lambda () (spin 100)))", env) == 100


def test_budget_is_restored_after_the_call(tight_default: None) -> None:
    env = _env()
    assert run("(call-with-step-budget 100000 (lambda () (spin 100)))", env) == 100
    with pytest.raises(LispBudgetError):
        run("(spin 100)", env)


def test_tight_budget_ends_a_loop(tight_default: None) -> None:
    env = _env()
    with pytest.raises(LispBudgetError) as info:
        run("(call-with-step-budget 10 (lambda () (spin 100)))", env)
    assert "more than 10 steps" in str(info.value)


def test_nested_overrides_restore_in_lifo_order(tight_default: None) -> None:
    env = _env()
    # Inner 100000 completes; the outer 1000 is back afterwards, so the second
    # `(spin 100)` — still inside the outer override — raises.
    with pytest.raises(LispBudgetError):
        run(
            "(call-with-step-budget 1000 "
            "(lambda () (call-with-step-budget 100000 (lambda () (spin 100))) (spin 100)))",
            env,
        )


def test_budget_is_restored_when_the_thunk_raises(tight_default: None) -> None:
    env = _env()
    with pytest.raises(LispError):
        run('(call-with-step-budget 100000 (lambda () (error "boom")))', env)
    with pytest.raises(LispBudgetError):
        run("(spin 100)", env)


def test_argument_gates() -> None:
    env = _env()
    with pytest.raises(LispTypeError) as info:
        run("(call-with-step-budget -1 (lambda () 1))", env)
    assert "cannot be negative" in str(info.value)
    with pytest.raises(LispTypeError):
        run("(call-with-step-budget 1.5 (lambda () 1))", env)
    with pytest.raises(LispTypeError):
        run("(call-with-step-budget 10 5)", env)


def test_python_api(tight_default: None) -> None:
    env = _env()
    with pytest.raises(LispBudgetError):
        evaluator.call_with_step_budget(10, lambda: run("(spin 100)", env))
    assert evaluator.call_with_step_budget(100000, lambda: run("(spin 100)", env)) == 100
