"""Locked Frontier TDD suite for S19: ``(srfi 27)`` — sources of random bits.

The library exists so a *search* can be reproducible: ``T-501`` mutates and
crosses over ``.scm`` ASTs, and a mutation must replay from a seed written in the
document. That is a stronger requirement than "random numbers work", so the
tests pin the four properties the claim rests on:

1. **The surface is the SRFI's.** All eleven names import and behave; the export
   list is the checked constant next to the implementation, and an export the
   library does not bind would fail the import itself.
2. **A seed replays a sequence — exactly.** ``(random-source-pseudo-randomize!
   s 7 11)`` is pinned against a *golden vector* computed by the host's Mersenne
   Twister, so a change to the seeding scheme or the generator fails here
   instead of silently invalidating every saved run. Distinct pairs get
   distinct streams (the mapping is injective, not ``i * 2^32 + j``).
3. **State round-trips through a string.** ``random-source-state-ref`` gives a
   string a program can write to a file; ``random-source-state-set!`` reads it
   back into the same source *or a different one*, which is what makes a run
   replayable from its own artifacts. A foreign or corrupt string is refused.
4. **The two convenience procedures use one default source**, per environment,
   and the explicit ``random-source-make-integers``/``-reals`` procedures use
   only the source they were made from.

The deviations the implementation documents (``make-random-source`` is
entropy-seeded, ``random-real`` never returns ``0.0``, a rebound
``default-random-source`` does not redirect ``random-integer``) are pinned here
too, so they stay decisions rather than accidents.
"""
from __future__ import annotations

import io

import pytest

from shslisp import make_env, run
from shslisp.errors import LispError
from shslisp.library import _SRFI27_EXPORTS

#: Every name SRFI 27 defines, in the order the library declares them.
SRFI27_NAMES = (
    "random-integer",
    "random-real",
    "make-random-source",
    "random-source?",
    "default-random-source",
    "random-source-state-ref",
    "random-source-state-set!",
    "random-source-randomize!",
    "random-source-pseudo-randomize!",
    "random-source-make-integers",
    "random-source-make-reals",
)

#: The golden vector: `(random-source-pseudo-randomize! s 7 11)` then six
#: `(random-integer 10)` draws, computed by Python's Mersenne Twister. A saved
#: seed is a promise about *these* numbers; if they move, every recorded run
#: stops replaying and this test is where that is noticed.
GOLDEN_7_11 = [2, 3, 6, 1, 3, 6]

#: The same pair, three `(random-real)` draws to twelve places.
GOLDEN_REALS_7_11 = [0.165777431729, 0.413757727148, 0.232041363798]

#: `(0, 0)` is a legitimate pair — a search's first candidate usually is.
GOLDEN_0_0 = [0, 8, 7, 4]


def srfi27_env():
    """A strict R7RS environment with ``(srfi 27)`` imported explicitly."""
    env = make_env(profile="r7rs")
    run("(import (srfi 27))", env)
    return env


def draw_sequence(env, pair, count=6):
    """The first *count* ``(random-integer 10)`` draws from a source seeded by *pair*."""
    draws = " ".join(f"(i 10)" for _ in range(count))
    return run(
        f"(let ((s (make-random-source))) "
        f"  (random-source-pseudo-randomize! s {pair[0]} {pair[1]}) "
        f"  (let ((i (random-source-make-integers s))) "
        f"    (list {draws})))",
        env,
    )


# --------------------------------------------------------------------------- #
#  1. The surface                                                              #
# --------------------------------------------------------------------------- #

def test_the_export_list_is_the_whole_srfi() -> None:
    """Eleven names: two draws, a default, five source operations, two makers."""
    assert tuple(_SRFI27_EXPORTS) == SRFI27_NAMES


def test_every_name_is_bound_and_is_what_it_claims() -> None:
    env = srfi27_env()

    assert run("(random-source? default-random-source)", env) is True
    for name in SRFI27_NAMES:
        if name == "default-random-source":
            continue
        assert run(f"(procedure? {name})", env) is True, name


def test_importing_twice_is_a_no_op() -> None:
    """A second import re-binds the very same objects, not a collision."""
    env = make_env(profile="r7rs")
    run("(import (srfi 27))", env)
    run("(import (srfi 27))", env)

    assert draw_sequence(env, (7, 11)) == GOLDEN_7_11


def test_the_strict_profile_does_not_pre_import_it() -> None:
    """Import is consent: before it, the names are unbound (and say so)."""
    env = make_env(profile="r7rs")

    with pytest.raises(LispError, match="unbound symbol: random-integer"):
        run("(random-integer 3)", env)


# --------------------------------------------------------------------------- #
#  2. The draws                                                                #
# --------------------------------------------------------------------------- #

def test_random_integer_stays_in_range() -> None:
    env = srfi27_env()

    draws = run(
        "(let loop ((n 0) (acc '())) "
        "  (if (= n 200) acc (loop (+ n 1) (cons (random-integer 7) acc))))",
        env,
    )

    assert len(draws) == 200
    assert all(isinstance(value, int) and 0 <= value < 7 for value in draws)
    assert len(set(draws)) > 1  # a constant would pass the range check


def test_random_real_stays_in_the_open_unit_interval() -> None:
    env = srfi27_env()

    draws = run(
        "(let loop ((n 0) (acc '())) "
        "  (if (= n 200) acc (loop (+ n 1) (cons (random-real) acc))))",
        env,
    )

    assert len(draws) == 200
    assert all(isinstance(value, float) and 0.0 < value < 1.0 for value in draws)


def test_a_unit_makes_reals_multiples_of_it() -> None:
    env = srfi27_env()

    draws = run(
        "(let ((s (make-random-source))) "
        "  (random-source-pseudo-randomize! s 5 6) "
        "  (let ((r (random-source-make-reals s 0.25))) "
        "    (list (r) (r) (r) (r) (r) (r))))",
        env,
    )

    assert all(value in (0.25, 0.5, 0.75) for value in draws)


def test_two_fresh_sources_have_different_states() -> None:
    """`make-random-source` is entropy-seeded, so two sources are not one stream."""
    env = srfi27_env()

    first = run("(random-source-state-ref (make-random-source))", env)
    second = run("(random-source-state-ref (make-random-source))", env)

    assert isinstance(first, str) and isinstance(second, str)
    assert first != second



# --------------------------------------------------------------------------- #
#  3. Seeding: one pair, one sequence                                          #
# --------------------------------------------------------------------------- #

def test_a_seeded_source_replays_the_golden_sequence() -> None:
    env = srfi27_env()

    assert draw_sequence(env, (7, 11)) == GOLDEN_7_11
    # ... and again, from a *new* source in the same environment
    assert draw_sequence(env, (7, 11)) == GOLDEN_7_11


def test_the_golden_reals_match_to_twelve_places() -> None:
    env = srfi27_env()

    draws = run(
        "(let ((s (make-random-source))) "
        "  (random-source-pseudo-randomize! s 7 11) "
        "  (let ((r (random-source-make-reals s))) (list (r) (r) (r))))",
        env,
    )

    assert draws == pytest.approx(GOLDEN_REALS_7_11, abs=1e-12)


def test_zero_zero_is_a_legitimate_pair() -> None:
    env = srfi27_env()

    assert draw_sequence(env, (0, 0), count=4) == GOLDEN_0_0


def test_distinct_pairs_get_distinct_streams() -> None:
    """`(i j)` and `(j i)` are different streams: the mapping is injective."""
    env = srfi27_env()

    forward = draw_sequence(env, (1, 2), count=4)
    backward = draw_sequence(env, (2, 1), count=4)
    neighbour = draw_sequence(env, (1, 3), count=4)

    assert forward != backward
    assert forward != neighbour
    assert backward != neighbour


def test_a_repeated_seed_restarts_the_stream() -> None:
    """Re-seeding the same source rewinds it, rather than continuing it."""
    env = srfi27_env()

    assert (
        run(
            "(let ((s (make-random-source)) (i #f)) "
            "  (set! i (random-source-make-integers s)) "
            "  (random-source-pseudo-randomize! s 7 11) "
            "  (i 10) (i 10) "
            "  (random-source-pseudo-randomize! s 7 11) "
            "  (list (i 10) (i 10) (i 10)))",
            env,
        )
        == GOLDEN_7_11[:3]
    )



# --------------------------------------------------------------------------- #
#  4. State: a string a run can be replayed from                               #
# --------------------------------------------------------------------------- #

def test_state_ref_returns_a_version_tagged_string() -> None:
    env = srfi27_env()

    state = run("(random-source-state-ref (make-random-source))", env)

    assert state.startswith("shslisp-srfi27/1:")
    assert state.count(":") == 3  # tag, mt version, words, gauss


def test_state_round_trips_on_the_same_source() -> None:
    """Snapshot, spend the stream, restore: the next draw is the one after it."""
    env = srfi27_env()

    assert (
        run(
            "(let ((s (make-random-source)) (i #f)) "
            "  (set! i (random-source-make-integers s)) "
            "  (random-source-pseudo-randomize! s 7 11) "
            "  (i 10) "
            "  (let ((state (random-source-state-ref s))) "
            "    (let ((after (i 10))) "
            "      (random-source-state-set! s state) "
            "      (list after (i 10)))))",
            env,
        )
        == [GOLDEN_7_11[1], GOLDEN_7_11[1]]
    )


def test_a_state_seeds_a_different_source() -> None:
    """The point of the string: another source replays the same continuation."""
    env = srfi27_env()

    assert (
        run(
            "(let ((first (make-random-source))) "
            "  (random-source-pseudo-randomize! first 7 11) "
            "  (let ((i (random-source-make-integers first))) "
            "    (i 10) (i 10) "
            "    (let ((state (random-source-state-ref first)) "
            "          (second (make-random-source))) "
            "      (random-source-state-set! second state) "
            "      (let ((j (random-source-make-integers second))) "
            "        (list (i 10) (j 10))))))",
            env,
        )
        == [GOLDEN_7_11[2], GOLDEN_7_11[2]]
    )


@pytest.mark.parametrize(
    "state",
    [
        '""',
        '"not a state"',
        '"shslisp-srfi27/2:3:1,2,3:none"',  # a future layout
        '"shslisp-srfi27/1:3:1,2,3"',  # a missing field
        '"shslisp-srfi27/1:3:1,2,3:not-a-float"',
        '"shslisp-srfi27/1:3:1,2,3:none:extra"',
        '"shslisp-srfi27/1:x:1,2,3:none"',
    ],
)
def test_a_foreign_state_string_is_refused(state: str) -> None:
    env = srfi27_env()

    with pytest.raises(LispError, match="random-source-state-set!"):
        run(f"(random-source-state-set! (make-random-source) {state})", env)


def test_randomize_reseeds_from_entropy() -> None:
    """`randomize!` is the non-reproducible path, and it must actually reseed."""
    env = srfi27_env()

    states = run(
        "(let ((s (make-random-source))) "
        "  (random-source-pseudo-randomize! s 1 1) "
        "  (let ((before (random-source-state-ref s))) "
        "    (random-source-randomize! s) "
        "    (list before (random-source-state-ref s))))",
        env,
    )

    assert states[0] != states[1]
    assert states[1].startswith("shslisp-srfi27/1:")



# --------------------------------------------------------------------------- #
#  5. The default source, and the makers                                       #
# --------------------------------------------------------------------------- #

def test_the_default_source_serves_random_integer_and_random_real() -> None:
    env = srfi27_env()

    assert run("(random-source? default-random-source)", env) is True
    draws = run(
        "(list (random-integer 5) (random-integer 5) (< 0.0 (random-real) 1.0))", env
    )

    assert draws[0] in range(5) and draws[1] in range(5) and draws[2] is True


def test_the_default_source_is_per_environment() -> None:
    """Two environments do not share one stream."""
    first, second = srfi27_env(), srfi27_env()

    assert run(
        "(random-source-state-ref default-random-source)", first
    ) != run("(random-source-state-ref default-random-source)", second)


def test_drawing_from_one_source_does_not_disturb_another() -> None:
    """An explicit maker uses only its own source; the default is untouched."""
    env = srfi27_env()

    assert (
        run(
            "(let ((before (random-source-state-ref default-random-source)) "
            "      (s (make-random-source))) "
            "  (random-source-pseudo-randomize! s 3 3) "
            "  (let ((i (random-source-make-integers s)) "
            "        (r (random-source-make-reals s))) "
            "    (i 100) (r) (i 100) "
            "    (equal? before (random-source-state-ref default-random-source))))",
            env,
        )
        is True
    )


def test_a_rebound_default_source_does_not_redirect_random_integer() -> None:
    """The documented deviation, pinned: an import binds a value, not a location."""
    env = srfi27_env()

    assert (
        run(
            "(let ((spare (make-random-source))) "
            "  (random-source-pseudo-randomize! spare 9 9) "
            "  (set! default-random-source spare) "
            "  (let ((state (random-source-state-ref spare))) "
            "    (random-integer 1000000) "
            "    (equal? state (random-source-state-ref spare))))",
            env,
        )
        is True
    )


# --------------------------------------------------------------------------- #
#  6. Gates, printing, and the library's own environment                       #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "form",
    [
        "(random-integer 0)",
        "(random-integer -3)",
        "(random-integer 2.5)",
        "(random-integer 'ten)",
        "(random-source-state-ref 42)",
        "(random-source-state-set! 42 \"x\")",
        "(random-source-state-set! (make-random-source) 42)",
        "(random-source-randomize! 42)",
        "(random-source-pseudo-randomize! 42 1 2)",
        "(random-source-pseudo-randomize! (make-random-source) 1.5 2)",
        "(random-source-make-integers 42)",
        "(random-source-make-reals 42)",
    ],
)
def test_arguments_are_gated_by_name(form: str) -> None:
    env = srfi27_env()

    with pytest.raises(LispError):
        run(form, env)


@pytest.mark.parametrize("unit", ["0", "1", "2", "-0.5", "0.999", "'quarter"])
def test_a_bad_unit_is_refused_at_the_make(unit: str) -> None:
    env = srfi27_env()

    with pytest.raises(LispError, match="random-source-make-reals"):
        run(f"(random-source-make-reals (make-random-source) {unit})", env)


def test_the_source_prints_as_an_opaque_object() -> None:
    buffer = io.StringIO()
    env = make_env(profile="r7rs", out=buffer)
    run("(import (srfi 27))", env)

    run("(display (make-random-source))", env)
    assert buffer.getvalue() == "#<random-source>"

    buffer.truncate(0)
    buffer.seek(0)
    run("(write default-random-source)", env)
    assert buffer.getvalue() == "#<random-source>"


def test_sources_are_eq_only_by_identity() -> None:
    env = srfi27_env()

    assert (
        run(
            "(let ((s (make-random-source))) "
            "  (list (eq? s s) (eq? s (make-random-source))))",
            env,
        )
        == [True, False]
    )


def test_every_export_is_bound_in_the_library_environment() -> None:
    """The checked constant next to the implementation is the truth."""
    from shslisp.types import intern

    env = make_env(profile="r7rs")
    scope = env.libraries[("srfi", "27")].instantiate()

    unbound = [name for name in _SRFI27_EXPORTS if scope.find(intern(name)) is None]
    assert not unbound, f"exports declared but not defined: {unbound}"
