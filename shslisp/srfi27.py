"""``(srfi 27)`` — sources of random bits (S19), one Mersenne Twister per source.

The SRFI's shape is a *source* a program can snapshot, seed and share, plus two
convenience procedures that use one implicit default source. That shape is what
this project wants: a search that mutates and crosses over ``.scm`` ASTs
(``T-501``) must be reproducible from a seed written in the document, and the
run that produced a result must be replayable from the state saved beside it.

**Scope** (all of SRFI 27's names)::

    random-integer random-real
    default-random-source make-random-source random-source?
    random-source-state-ref random-source-state-set!
    random-source-randomize! random-source-pseudo-randomize!
    random-source-make-integers random-source-make-reals

``docs/SRFI_TASKS.md`` (S19) is the plan this implements. The library entry in
:mod:`shslisp.library` scopes the names; the primitives are core-*backed*
(installed into the library's own scope on first import), so the strict
``r7rs`` profile leaves them import-only.

**The generator is Python's ``random.Random``.** It *is* the Mersenne Twister
the SRFI's reference implementation names, it is deterministic across processes
and platforms for a given seed, and its state has a documented serialization
(624 words plus an index and the cached gaussian). Re-implementing MT19937 in
Scheme would be a second source of truth for the same 2^19937-1 period and a
trampoline step on every draw, which is the one place a mutation loop cannot
afford one.

**The state is a string**, and that is deliberate: ``random-source-state-ref``
returns a string the program can write to a file, and
``random-source-state-set!`` reads it back, so a run is replayable *from the
document's own artifacts* with no host call. It is version-tagged and validated
on the way in — a state from a different generator or a future layout fails
loudly instead of silently reseeding to something else.

**Documented deviations** (``docs/srfi.md`` carries the list):

* ``make-random-source`` seeds from 16 bytes of ``os.urandom``. The SRFI leaves
  the initial state unspecified, and "two sources differ" is the useful default;
  ``random-source-pseudo-randomize!`` is the reproducible entry point. It maps
  the pair ``(i, j)`` to one deterministic seed *injectively*, so distinct pairs
  never collide on a shared state.
* ``random-integer``/``random-real`` read ``default-random-source`` from the
  *library's* scope. ``(set! default-random-source s)`` in an importing scope
  rebinds that name but does not redirect them — an ``import`` binds values, not
  locations — so a program that needs to swap the default passes a source
  explicitly through ``random-source-make-integers``/``-reals``.
* ``random-real`` never returns exactly ``0.0``. Python's ``random()`` can, and
  SRFI 27's range is the *open* interval ``(0, 1)``, so an exact zero becomes
  the smallest positive double (``2**-53``).
* ``random-source-make-reals``' optional ``unit`` is honoured as "a multiple of
  ``unit`` in ``(0, 1)``"; a ``unit`` that leaves fewer than two multiples in
  that interval is refused rather than returned out of range.
"""

from __future__ import annotations

import os
import random
from typing import Any

from .env import Environment
from .errors import LispError, LispTypeError
from .types import NIL, Keyword, Primitive, RandomSource, Symbol, intern

__all__ = ["install", "make_source", "state_text", "apply_state_text"]

#: The state string's tag and layout version. A state whose tag or version does
#: not match is refused: reading an old layout as a new one would be a silent
#: reseed, which is exactly the bug a reproducible run cannot afford.
_STATE_TAG = "shslisp-srfi27"
_STATE_VERSION = 1

#: The smallest positive double. `random()` may return 0.0; SRFI 27's range is
#: the open interval, so the one value that violates it is nudged rather than
#: clamped to a second value of the same (zero) measure.
_SMALLEST_POSITIVE = 2.0**-53

#: "Argument not supplied" — distinct from `#f`, so an explicit `#f` where a
#: unit belongs is a type error rather than a silent default.
_UNSET = object()


# --------------------------------------------------------------------------- #
#  Sources and their state                                                     #
# --------------------------------------------------------------------------- #

def make_source(seed: Any = None) -> RandomSource:
    """A fresh source; *seed* is an int/bytes, else 16 bytes of entropy."""
    return RandomSource(random.Random(os.urandom(16) if seed is None else seed))


def state_text(source: RandomSource) -> str:
    """One source's whole state, as the string ``random-source-state-ref`` returns.

    The layout is ``<tag>/<version>:<mt-version>:<624 words>:<gauss>`` — one
    separator per field, every field printable, and the word list is the exact
    tuple ``random.Random.getstate`` hands back.
    """
    mt_version, words, gauss = source.rng.getstate()
    gauss_text = "none" if gauss is None else float(gauss).hex()
    return (
        f"{_STATE_TAG}/{_STATE_VERSION}:{mt_version}:"
        + ",".join(str(word) for word in words)
        + f":{gauss_text}"
    )


def apply_state_text(source: RandomSource, text: str, who: str) -> None:
    """Restore *source* from a string `state_text` produced; refuse anything else."""
    head, separator, rest = text.partition(":")
    if not separator or head != f"{_STATE_TAG}/{_STATE_VERSION}":
        raise LispError(
            f"{who}: not a random-source state string (expected "
            f"'{_STATE_TAG}/{_STATE_VERSION}:...')"
        )
    parts = rest.split(":")
    if len(parts) != 3:
        raise LispError(f"{who}: a state string has three fields after the tag")
    version_text, words_text, gauss_text = parts
    try:
        mt_version = int(version_text)
        words = tuple(int(word) for word in words_text.split(","))
    except ValueError:
        raise LispError(f"{who}: a state string holds integers only") from None
    if gauss_text == "none":
        gauss: float | None = None
    else:
        try:
            gauss = float.fromhex(gauss_text)
        except ValueError:
            raise LispError(
                f"{who}: the cached gaussian must be 'none' or a float in hex"
            ) from None
    try:
        source.rng.setstate((mt_version, words, gauss))
    except (TypeError, ValueError) as exc:
        raise LispError(f"{who}: not a valid generator state ({exc})") from None


def _pseudo_seed(i: int, j: int) -> int:
    """A deterministic seed for the pair ``(i, j)``, injective in both.

    ``random-source-pseudo-randomize!`` must give the *same* state for the same
    pair in every process, and a different one for every other pair. Sign plus a
    minimal big-endian magnitude is injective, so no two pairs share a seed —
    unlike ``i * 2**32 + j``, which collides as soon as an index exceeds 32 bits.
    """
    return int.from_bytes(_seed_bytes(i) + _seed_bytes(j), "big")


def _seed_bytes(value: int) -> bytes:
    """One exact integer as a self-delimiting, injective byte string."""
    magnitude = abs(int(value))
    width = (magnitude.bit_length() + 7) // 8 or 1
    return (b"-" if value < 0 else b"+") + magnitude.to_bytes(width, "big")


# --------------------------------------------------------------------------- #
#  Argument gates                                                              #
# --------------------------------------------------------------------------- #

def _expect_source(value: Any, who: str) -> RandomSource:
    if isinstance(value, RandomSource):
        return value
    raise LispTypeError(f"{who}: expected a random source, got {value!r}")


def _expect_exact_integer(value: Any, who: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise LispTypeError(f"{who}: expected an exact integer, got {value!r}")
    return value


def _expect_positive_integer(value: Any, who: str) -> int:
    number = _expect_exact_integer(value, who)
    if number <= 0:
        raise LispError(f"{who}: expected a positive integer, got {value!r}")
    return number


def _expect_state_string(value: Any, who: str) -> str:
    if isinstance(value, str) and not isinstance(value, (Symbol, Keyword)):
        return str(value)
    raise LispTypeError(f"{who}: expected a state string, got {value!r}")



# --------------------------------------------------------------------------- #
#  The draws                                                                   #
# --------------------------------------------------------------------------- #

def _draw_integer(source: RandomSource, n: Any, who: str = "random-integer") -> int:
    """A uniformly distributed integer in ``[0, n)``."""
    return source.rng.randrange(_expect_positive_integer(n, who))


def _draw_real(source: RandomSource) -> float:
    """A real in the *open* interval ``(0, 1)``."""
    value = source.rng.random()
    return value if value > 0.0 else _SMALLEST_POSITIVE


def _unit_grid(unit: Any, who: str) -> tuple[float, int]:
    """Validate a ``unit`` and return it with the number of steps it fits in ``(0, 1)``.

    Eager on purpose: ``(random-source-make-reals s 2)`` should fail at the call
    that names the bad unit, not at the first draw somewhere else.
    """
    if isinstance(unit, bool) or not isinstance(unit, (int, float)):
        raise LispTypeError(f"{who}: expected a real unit, got {unit!r}")
    step = float(unit)
    if not 0.0 < step < 1.0:
        raise LispError(f"{who}: the unit must be a real in (0, 1), got {unit!r}")
    steps = int(1.0 / step)
    if steps < 2:
        raise LispError(
            f"{who}: unit {unit!r} leaves fewer than two multiples in (0, 1)"
        )
    return step, steps


def _draw_real_multiple(source: RandomSource, grid: tuple[float, int]) -> float:
    """A multiple of ``grid[0]`` in ``(0, 1)``, as SRFI 27's optional unit asks."""
    step, steps = grid
    return source.rng.randrange(1, steps) * step


# --------------------------------------------------------------------------- #
#  Installing                                                                  #
# --------------------------------------------------------------------------- #

def install(scope: Environment) -> None:
    """Bind the ``(srfi 27)`` surface into *scope* (the library's private scope).

    The default source lives *in this scope*, so each environment gets its own
    (the builder is per-registry) and ``random-integer``/``random-real`` read it
    by name at call time — which is what makes ``(set! default-random-source
    ...)`` inside the library mean something. A rebind in an *importing* scope
    cannot be seen: an import binds values, not locations, and the deviation is
    recorded in the module docstring and in ``docs/srfi.md``.
    """
    scope.define(intern("default-random-source"), make_source())
    default_name = intern("default-random-source")

    def current(who: str) -> RandomSource:
        return _expect_source(scope.lookup(default_name), who)

    def random_integer(n: Any) -> int:
        return _draw_integer(current("random-integer"), n)

    def random_real() -> float:
        return _draw_real(current("random-real"))

    def make_random_source() -> RandomSource:
        return make_source()

    def source_p(value: Any) -> bool:
        return isinstance(value, RandomSource)

    def state_ref(source: Any) -> str:
        return state_text(_expect_source(source, "random-source-state-ref"))

    def state_set(source: Any, state: Any) -> Any:
        who = "random-source-state-set!"
        apply_state_text(
            _expect_source(source, who), _expect_state_string(state, who), who
        )
        return NIL

    def randomize(source: Any) -> Any:
        who = "random-source-randomize!"
        _expect_source(source, who).rng.seed(os.urandom(16))
        return NIL

    def pseudo_randomize(source: Any, i: Any, j: Any) -> Any:
        who = "random-source-pseudo-randomize!"
        target = _expect_source(source, who)
        target.rng.seed(
            _pseudo_seed(_expect_exact_integer(i, who), _expect_exact_integer(j, who))
        )
        return NIL

    def make_integers(source: Any) -> Primitive:
        who = "random-source-make-integers"
        target = _expect_source(source, who)
        return Primitive("random-integer", lambda n: _draw_integer(target, n))

    def make_reals(source: Any, unit: Any = _UNSET) -> Primitive:
        who = "random-source-make-reals"
        target = _expect_source(source, who)
        if unit is _UNSET:
            return Primitive("random-real", lambda: _draw_real(target))
        grid = _unit_grid(unit, who)
        return Primitive("random-real", lambda: _draw_real_multiple(target, grid))

    bindings = [
        ("random-integer", random_integer),
        ("random-real", random_real),
        ("make-random-source", make_random_source),
        ("random-source?", source_p),
        ("random-source-state-ref", state_ref),
        ("random-source-state-set!", state_set),
        ("random-source-randomize!", randomize),
        ("random-source-pseudo-randomize!", pseudo_randomize),
        ("random-source-make-integers", make_integers),
        ("random-source-make-reals", make_reals),
    ]
    for name, fn in bindings:
        scope.define(intern(name), Primitive(name, fn))

