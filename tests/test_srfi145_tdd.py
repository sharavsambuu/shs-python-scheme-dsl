"""SRFI 145 — assumptions, and the `debug` feature (W9-09).

``(assume obj message ...)`` is an assertion that compiles out: with the
``debug`` feature (``SHS_DEBUG`` in the environment) a false ``obj`` is
reported, naming the expression and the messages; without it the form is just
``obj`` — the SRFI's trivial faithful implementation, because a program that
reaches ``(assume #f)`` is invalid anyway.
"""
from __future__ import annotations

import pytest

from shslisp.runtime import make_env, run
from shslisp.types import intern


def _dsl():
    return make_env(install_tetris=False, profile="dsl")


def test_assume_is_pre_imported_by_the_dsl_profile():
    env = _dsl()
    assert run("(assume 7)", env) == 7
    assert run("(assume #t 'msg)", env) is True
    assert run("(cond-expand (srfi-145 'yes) (else 'no))", env) == intern("yes")


def test_assume_compiles_out_without_debug(monkeypatch):
    monkeypatch.delenv("SHS_DEBUG", raising=False)
    env = _dsl()
    assert run("(assume #f 'nope)", env) is False
    assert run("(assume 0)", env) == 0
    assert run("(cond-expand (debug 'debug) (else 'release))", env) == intern("release")


def test_assume_reports_in_a_debug_build(monkeypatch):
    monkeypatch.setenv("SHS_DEBUG", "1")
    env = _dsl()
    assert run("(assume 3)", env) == 3
    assert run("(cond-expand (debug 'debug) (else 'release))", env) == intern("debug")
    got = run(
        "(guard (e (#t (list (error-object-message e) (error-object-irritants e))))"
        "  (assume #f \"x must hold\" 42))",
        env,
    )
    assert str(got[0]) == "assumption failed"
    # the irritants carry the expression as written and the message list
    assert "x must hold" in str(got[1])


def test_assume_is_a_library_under_the_strict_profile():
    env = make_env(install_tetris=False, profile="r7rs")
    run("(import (srfi 145))", env)
    assert run("(assume 5)", env) == 5


@pytest.mark.parametrize("bad", ["(assume)", "(assume 1 2 . 3)"])
def test_assume_refuses_malformed_forms(bad):
    env = _dsl()
    with pytest.raises(Exception):
        run(bad, env)
