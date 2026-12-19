"""SRFI 194 (random data generators, subset) and SRFI 252 (property testing,
subset) — W9-10.

The two SRFIs are a pair: 194 turns SRFI 27's source into SRFI 158 generators,
and 252 runs a property over them, one SRFI 64 assertion per run.
"""
from __future__ import annotations

from shslisp.runtime import make_env, run


def _env():
    e = make_env(install_tetris=False, profile="r7rs")
    run("(import (srfi 27) (srfi 64) (srfi 194) (srfi 252))", e)
    return e


def test_random_integer_generator_stays_in_range():
    e = _env()
    run("(define ints (make-random-integer-generator 10 13))", e)
    got = [run("(ints)", e) for _ in range(60)]
    assert set(got) <= {10, 11, 12}
    assert len(set(got)) > 1


def test_real_boolean_char_and_string_generators():
    e = _env()
    run("(define rs (make-random-real-generator 0.0 1.0))", e)
    assert all(0.0 <= run("(rs)", e) < 1.0 for _ in range(20))
    run("(define bs boolean-generator)", e)
    assert {run("(bs)", e) for _ in range(40)} == {True, False}
    run("(define cs (make-random-char-generator \"ab\"))", e)
    chars = {str(run("(cs)", e)) for _ in range(40)}
    assert chars == {"#\\a", "#\\b"}
    run("(define ss (make-random-string-generator (make-random-integer-generator 2 5) \"xy\"))", e)
    assert run(
        "(let loop ((i 0) (ok #t))"
        "  (if (>= i 20) ok"
        "      (let ((s (ss)))"
        "        (loop (+ i 1) (and ok (<= 2 (string-length s) 4))))))",
        e,
    ) is True


def test_gsampling_picks_among_its_generators():
    e = _env()
    run("(define either (gsampling (make-random-integer-generator 0 1)"
        "                           (make-random-integer-generator 100 101)))", e)
    assert {run("(either)", e) for _ in range(40)} == {0, 100}


def test_with_random_source_is_reproducible():
    e = _env()
    run(
        "(define (draw seed)"
        "  (let ((source (make-random-source)))"
        "    (random-source-pseudo-randomize! source seed 0)"
        "    (with-random-source source"
        "      (lambda ()"
        "        (let ((g (make-random-integer-generator 0 1000)))"
        "          (list (g) (g) (g)))))))",
        e,
    )
    assert run("(draw 42)", e) == run("(draw 42)", e)


def test_test_property_counts_runs_on_the_runner():
    e = _env()
    run("(define r (test-runner-simple))", e)
    run("(test-runner-current r)", e)
    run("(test-property (lambda (n) (integer? n)) (list integer-generator) 25)", e)
    assert run("(vector-ref (test-runner-current) 1)", e) == 25  # passed
    assert run("(vector-ref (test-runner-current) 2)", e) == 0   # failed
    assert run("(vector-ref (test-runner-current) 3)", e) == 25  # total


def test_a_failing_property_is_counted_as_failures():
    e = _env()
    run("(test-runner-current (test-runner-simple))", e)
    run("(test-property (lambda (n) (= n 1))"
        "               (list (make-random-integer-generator 1000 1100)) 10)", e)
    assert run("(vector-ref (test-runner-current) 2)", e) == 10


def test_test_property_error_expects_an_error():
    e = _env()
    run("(test-runner-current (test-runner-simple))", e)
    run("(test-property-error (lambda (n) (error \"boom\" n))"
        "                    (list (make-random-integer-generator 0 10)) 5)", e)
    assert run("(vector-ref (test-runner-current) 1)", e) == 5
    assert run("(vector-ref (test-runner-current) 2)", e) == 0
