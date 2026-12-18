"""``(srfi 132)`` — sort libraries, core-backed on Python Timsort (S15).

Python's ``sorted`` is Timsort: stable, ``O(n log n)`` worst case, and written
in C — which is the whole argument for a core-backed library here. A
hand-written Scheme merge sort spends a trampoline step per comparison, and
the trading host's ``sort-agents-desc`` did exactly that on every bar. The
comparator is still the caller's Scheme procedure; only the call loop moved
across the seam.

``docs/SRFI_TASKS.md`` (S15) is the plan this implements. The library entry in
:mod:`shslisp.library` scopes the names; the primitives are core-*backed*
(installed into the library's own scope on first import), so the strict
``r7rs`` profile leaves them import-only.

**Scope** (the ledger's, audited name by name)::

    list-sorted? list-sort list-stable-sort
    vector-sorted? vector-sort vector-stable-sort

**Documented deviations** (``docs/srfi.md`` carries the list):

* The mutation half of SRFI 132 (``list-sort!``, ``list-stable-sort!``,
  ``vector-sort!``, ``vector-stable-sort!``) and the merge/median/selection
  procedures are **not** claimed. Nothing is shimmed; importing looks for the
  six exported names only.
* ``list-sort`` and ``list-stable-sort`` are the *same* implementation here
  and both are stable. SRFI 132 lets ``list-sort`` be unstable; being stable
  is a stronger guarantee, not a different answer.
* A comparator that is not a strict order is the caller's bug: Timsort is fed
  a three-way comparison derived from ``(< a b)`` / ``(< b a)``, and an
  inconsistent predicate yields *a* permutation, never a host crash.
* **Numeric vectors are accepted (R-06).** ``vector-sort``, ``vector-stable-sort``
  and ``vector-sorted?`` take an SRFI-160 numeric vector as well as a core
  ``Vector`` and answer the same type they were handed — an ``f64vector`` in, an
  ``f64vector`` out. The two complex typecodes have no total order and are
  refused loudly.
* **The core comparators sort natively (R-06).** When the ordering predicate is
  the core ``<`` or ``>`` — recognised by identity, so a program that shadows
  ``<`` passes a different procedure — and every element is a plain number, the
  sort is Python's ``sorted`` with no Scheme call per comparison. Every other
  comparator, and ``<=`` / ``>=`` (not strict orders), keeps the ``cmp_to_key``
  path and its exact answers.
"""

from __future__ import annotations

from array import array as _array
from functools import cmp_to_key
from typing import Any, Callable

from .builtins import _greater, _less
from .env import Environment
from .errors import LispError, LispTypeError
from .evaluator import apply_procedure
from .srfi160 import _COMPLEX_TYPES, _TYPE_CODES
from .types import (
    Primitive,
    Srfi160Vector,
    Vector,
    intern,
    is_nil,
    is_procedure,
    is_true,
    list_to_python,
    make_list,
)

__all__ = ["install"]


# --------------------------------------------------------------------------- #
#  Argument gates                                                              #
# --------------------------------------------------------------------------- #

def _expect_ordering(value: Any, who: str) -> Any:
    if not is_procedure(value):
        raise LispTypeError(
            f"{who}: expected an ordering predicate, got {type(value).__name__}"
        )
    return value


def _expect_range(start: Any, end: Any, length: int, who: str) -> tuple[int, int]:
    """Validate an optional ``[start [end]]`` pair against *length*."""
    if start is False:
        return 0, length
    if isinstance(start, bool) or not isinstance(start, int):
        raise LispTypeError(f"{who}: expected an exact integer start, got {start!r}")
    if end is False:
        end = length
    if isinstance(end, bool) or not isinstance(end, int):
        raise LispTypeError(f"{who}: expected an exact integer end, got {end!r}")
    if not 0 <= start <= end <= length:
        raise LispTypeError(
            f"{who}: range [{start}, {end}) is not within 0..{length}"
        )
    return start, end


def _python_list(value: Any, who: str) -> list:
    if is_nil(value):
        return []
    try:
        return list_to_python(value)
    except LispError:
        raise LispTypeError(f"{who}: expected a list, got {value!r}") from None


def _vector_items(value: Any, who: str) -> tuple[list, Any]:
    """The items of a vector argument and the typecode to rebuild it with (R-06).

    A core ``Vector`` answers ``(items, None)``; an SRFI-160 numeric vector
    answers ``(items, typecode)`` so the sorted answer keeps its type. The
    complex typecodes have no order and are refused loudly.
    """
    if isinstance(value, Vector):
        return list(value.items), None
    if isinstance(value, Srfi160Vector):
        if value.typecode in _COMPLEX_TYPES:
            raise LispTypeError(
                f"{who}: a {value.typecode}vector has no order to sort by"
            )
        return list(value.data), value.typecode
    raise LispTypeError(f"{who}: expected a vector, got {value!r}")


def _rebuild_vector(items: list, typecode: Any) -> Any:
    if typecode is None:
        return Vector(items)
    return Srfi160Vector(typecode, _array(_TYPE_CODES[typecode], items))


def _three_way(ordering: Any) -> Callable[[Any, Any], int]:
    """A ``cmp`` for Timsort from the caller's ``(< a b)`` predicate."""

    def compare(a: Any, b: Any) -> int:
        if is_true(apply_procedure(ordering, [a, b])):
            return -1
        if is_true(apply_procedure(ordering, [b, a])):
            return 1
        return 0

    return compare


def _native_direction(ordering: Any) -> int:
    """``+1`` for the core ``<``, ``-1`` for the core ``>``, ``0`` for anything else.

    Identity against the core primitive's function is the test: a program that
    shadows ``<`` passes a different procedure and stays on the generic path.
    """
    if isinstance(ordering, Primitive):
        if ordering.fn is _less:
            return 1
        if ordering.fn is _greater:
            return -1
    return 0


def _all_plain_numbers(items: list) -> bool:
    """True when every element is a plain ``int``/``float`` — the native path's gate.

    Anything else (a string, a fraction, a boolean) keeps the Scheme comparator,
    whose argument checks and error messages are the contract.
    """
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return False
    return True


# --------------------------------------------------------------------------- #
#  The six operations                                                          #
# --------------------------------------------------------------------------- #

def _sorted(items: list, ordering: Any) -> list:
    if len(items) < 2:
        return items
    direction = _native_direction(ordering)
    if direction and _all_plain_numbers(items):
        return sorted(items, reverse=direction < 0)
    return sorted(items, key=cmp_to_key(_three_way(ordering)))


def _ordered_adjacent(window: list, ordering: Any) -> bool:
    """``sorted?``: the core comparators check natively, everything else calls Scheme."""
    direction = _native_direction(ordering)
    if direction and _all_plain_numbers(window):
        if direction > 0:
            return all(not (right < left) for left, right in zip(window, window[1:]))
        return all(not (right > left) for left, right in zip(window, window[1:]))
    for left, right in zip(window, window[1:]):
        if is_true(apply_procedure(ordering, [right, left])):
            return False
    return True


def _list_sorted(ordering: Any, lis: Any) -> bool:
    order = _expect_ordering(ordering, "list-sorted?")
    items = _python_list(lis, "list-sorted?")
    return _ordered_adjacent(items, order)


def _list_sort(ordering: Any, lis: Any) -> Any:
    order = _expect_ordering(ordering, "list-sort")
    items = _python_list(lis, "list-sort")
    return make_list(_sorted(items, order))


def _vector_sorted(ordering: Any, vector: Any, start: Any = False, end: Any = False) -> bool:
    order = _expect_ordering(ordering, "vector-sorted?")
    items, _typecode = _vector_items(vector, "vector-sorted?")
    low, high = _expect_range(start, end, len(items), "vector-sorted?")
    return _ordered_adjacent(items[low:high], order)


def _vector_sort(ordering: Any, vector: Any, start: Any = False, end: Any = False) -> Any:
    order = _expect_ordering(ordering, "vector-sort")
    items, typecode = _vector_items(vector, "vector-sort")
    low, high = _expect_range(start, end, len(items), "vector-sort")
    return _rebuild_vector(_sorted(items[low:high], order), typecode)


# --------------------------------------------------------------------------- #
#  Installing                                                                  #
# --------------------------------------------------------------------------- #

def install(env: Environment) -> None:
    """Bind the ``(srfi 132)`` surface into *env* (the library's private scope)."""

    def define(name: str, fn: Any) -> None:
        env.define(intern(name), Primitive(name, fn))

    define("list-sorted?", _list_sorted)
    define("list-sort", _list_sort)
    # Stability is a property of the implementation here, so the two names
    # share one procedure; a caller reading either gets the documented answer.
    define("list-stable-sort", _list_sort)
    define("vector-sorted?", _vector_sorted)
    define("vector-sort", _vector_sort)
    define("vector-stable-sort", _vector_sort)
