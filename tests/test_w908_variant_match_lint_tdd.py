"""W9-08 — the ``variant-match`` exhaustiveness lint (opt-in: ``SHS_LINT``).

The lint runs once per form, at its first evaluation. It is opt-in because the
value's union is not knowable statically: a plain list shaped like a tagged
value matches a tag pattern too. ``SHS_LINT=1`` warns about partial matches;
``SHS_LINT=strict`` also raises for a partial match with no ``else`` arm.
"""
from __future__ import annotations

import pytest

import shslisp.evaluator as evaluator
from shslisp.errors import LispError, LispSyntaxError
from shslisp.runtime import make_env, run


def _dsl(monkeypatch, lint=None):
    if lint is None:
        monkeypatch.delenv("SHS_LINT", raising=False)
    else:
        monkeypatch.setenv("SHS_LINT", lint)
    evaluator._MATCH_LINTED.clear()
    evaluator._MATCH_LINTED_WARNED.clear()
    return make_env(install_tetris=False, profile="dsl")


def test_default_is_silent_and_behaviour_is_unchanged(monkeypatch, capsys):
    env = _dsl(monkeypatch)
    assert run("(variant-match (ok 1) ((ok v) v) (else 'other))", env) == 1
    with pytest.raises(LispError) as info:
        run("(variant-match (ok 1) ((err e) e))", env)
    assert "no clause matched" in str(info.value)
    assert capsys.readouterr().err == ""


def test_lint_warns_about_a_partial_match_with_else(monkeypatch, capsys):
    env = _dsl(monkeypatch, "1")
    assert run("(variant-match (ok 1) ((ok v) v) (else 'other))", env) == 1
    err = capsys.readouterr().err
    assert "partial variant-match over result" in err
    assert "missing err" in err


def test_lint_warns_once_per_form_and_pair(monkeypatch, capsys):
    env = _dsl(monkeypatch, "1")
    run("(define (f v) (variant-match v ((ok x) x) (else 'other)))", env)
    assert run("(f (ok 1))", env) == 1
    assert run("(f (ok 2))", env) == 2
    assert capsys.readouterr().err.count("partial variant-match") == 1


def test_strict_raises_for_a_partial_match_with_no_else(monkeypatch):
    env = _dsl(monkeypatch, "strict")
    with pytest.raises(LispSyntaxError) as info:
        run("(variant-match (ok 1) ((ok v) v))", env)
    message = str(info.value)
    assert "no clause matched" in message
    assert "result" in message
    assert "ok" in message and "err" in message


def test_strict_accepts_a_complete_match(monkeypatch, capsys):
    env = _dsl(monkeypatch, "strict")
    assert run("(variant-match (ok 1) ((ok v) v) ((err e) e))", env) == 1
    assert capsys.readouterr().err == ""
