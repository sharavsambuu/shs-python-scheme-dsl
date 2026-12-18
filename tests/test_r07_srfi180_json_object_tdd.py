"""Locked Frontier TDD suite for R-07: `(json-object ...)` makes a JSON object explicit.

`json-write` infers object-vs-array from the entries, and a two-element list
row whose first cell is a string is a key/value pair — so one extra cell on one
row silently flips a whole document's shape. `json-object` says what it is:
always an object, two-element list entries are entries and nothing else.
The implicit inference stays, unchanged, for every existing caller.
"""
from __future__ import annotations

import pytest

from shslisp import make_env, run
from shslisp.errors import LispError


def _env() -> object:
    env = make_env(profile="r7rs")
    run("(import (srfi 180))", env)
    return env


def test_json_object_is_always_an_object() -> None:
    env = _env()
    encoded = run(
        '(json-write (json-object (list "a" 1) (list "b" (list 1 2))))', env
    )
    assert encoded == '{"a": 1, "b": [1, 2]}'


def test_two_element_list_rows_are_entries_inside_json_object() -> None:
    env = _env()
    assert run('(json-write (json-object (list "a" 1) (list "b" 2)))', env) == (
        '{"a": 1, "b": 2}'
    )


def test_json_object_predicate() -> None:
    env = _env()
    assert run("(json-object? (json-object))", env) is True
    assert run("(json-object? '())", env) is False
    assert run('(json-object? (list "a" 1))', env) is False


def test_empty_json_object_writes_an_empty_object() -> None:
    env = _env()
    assert run("(json-write (json-object))", env) == "{}"


def test_json_object_rejects_a_non_entry() -> None:
    env = _env()
    with pytest.raises(LispError) as info:
        run("(json-object 5)", env)
    assert "expected a (key . value) entry" in str(info.value)
    with pytest.raises(LispError):
        run("(json-object (list 1 2))", env)


def test_json_object_round_trips_through_json_read() -> None:
    env = _env()
    assert run('(cdr (assoc "a" (json-read (json-write (json-object (cons "a" 1))))))', env) == 1


def test_inference_is_unchanged() -> None:
    env = _env()
    # The documented sharp edge, pinned as-is: dotted pair + two-element list
    # is an object; one extra cell makes the same rows an array.
    assert run('(json-write (list (cons "a" 1) (list "b" 2)))', env) == '{"a": 1, "b": 2}'
    assert run('(json-write (list (list "a" 1 2) (list "b" 2)))', env) == (
        '[["a", 1, 2], ["b", 2]]'
    )


def test_json_object_nests() -> None:
    env = _env()
    encoded = run(
        '(json-write (json-object (list "outer" (json-object (list "inner" 1)))))', env
    )
    assert encoded == '{"outer": {"inner": 1}}'


def test_json_object_prints_opaque() -> None:
    env = _env()
    assert str(run("(json-object)", env)) == "#<json-object>"
