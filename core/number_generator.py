"""Seeded number generation ported from Uplink's ``numbergenerator.cpp``.

The C++ file holds the RNG primitives, not the concrete number formats, so this
module is split along that same seam and every layer cites the line it was
copied from (paths relative to ``uplink/src/``):

RNG primitives -- ``world/generator/numbergenerator.cpp``:

==================================  ==========================================
Python                              C++
==================================  ==========================================
``random_number``                   ``NumberGenerator::RandomNumber`` (l.16-25)
``random_uniform_number``           ``NumberGenerator::RandomUniformNumber`` (l.27-30)
``random_normal_number``            ``NumberGenerator::RandomNormalNumber`` (l.32-83)
``apply_variance``                  ``NumberGenerator::ApplyVariance`` (l.85-93)
==================================  ==========================================

``NumberGenerator::Initialise`` (l.10-13) is an empty body in the source and has
no counterpart here.

Concrete formats -- copied from the call sites that build on those primitives:

====================================  ==================================================
Python                                Source
====================================  ==================================================
``generate_social_security_number``   ``world/generator/recordgenerator.cpp:105``
``generate_phone_number``             ``world/generator/worldgenerator.cpp:3650``
``generate_date_of_birth``            ``world/generator/recordgenerator.cpp:100-102``
``BankAccountNumberAllocator``        ``world/computer/bankcomputer.cpp:17,28-45``
====================================  ==================================================

Every public function takes ``rng: random.Random | None = None`` and falls back
to a private ``random.Random()``; this module never touches the global ``random``
state, so one seeded instance makes a whole world's numbers reproducible.

Deliberate deviation from the source: the batch guards resolve a collision by
re-drawing in the same format, mirroring the account-number guard at
``bankcomputer.cpp:36-41``, instead of appending a suffix the way company-name
uniqueness does. These formats are fixed-width digit strings with no suffix
grammar, so a suffixed value would not parse as the number it claims to be.
"""

import random
from collections.abc import Callable, Iterable
from typing import TypeVar

# ``RandomNumber ( 99999999 ) + 10000000`` -- recordgenerator.cpp:105.
SSN_BASE = 10_000_000
SSN_SPAN = 99_999_999

# ``"(0%d%d%d%d)%d%d%d%d%d%d"`` -- worldgenerator.cpp:3650.
PHONE_AREA_DIGITS = 4
PHONE_SUBSCRIBER_DIGITS = 6

# ``RandomNumber ( 28 ) + 1``, ``RandomNumber ( 12 ) + 1``, ``2010 - age`` --
# recordgenerator.cpp:100-102.
DOB_YEAR_BASE = 2010

# ``previousaccno += NumberGenerator::RandomNumber ( 999999 )`` -- bankcomputer.cpp:17,31,38.
ACCOUNT_NUMBER_SPAN = 999_999

# Bound on a collision guard's re-draws. Reaching it means the RNG is degenerate
# or the taken set covers the reachable space, which is a caller error, not a
# value to return.
_MAX_GUARD_REDRAWS = 256

# ``for ( int i = 0; i < 12; ++i )`` -- numbergenerator.cpp:39. The indices are
# precomputed because the function parameter is named ``range`` (as in the C++),
# which shadows the builtin inside that scope.
_NORMAL_DRAW_COUNT = 12
_NORMAL_DRAW_INDICES = tuple(range(_NORMAL_DRAW_COUNT))

_PHONE_DIGITS = PHONE_AREA_DIGITS + PHONE_SUBSCRIBER_DIGITS

_T = TypeVar("_T")


def random_number(range: int, rng: random.Random | None = None) -> int:
    """Port of ``NumberGenerator::RandomNumber`` (numbergenerator.cpp:16-25).

    The C++ is ``result = (int) (((float) rand () / (float) RAND_MAX) * range)``
    clamped to ``0 <= result < range``.  ``random.Random.random()`` is already in
    ``[0, 1)``, but the C++ float division can round up to exactly ``1.0`` when
    ``rand () == RAND_MAX``, so both clamps are kept and are reachable when a
    caller supplies an RNG whose ``random ()`` returns ``1.0``.

    Python evaluates the multiply in double precision where the C++ used a
    32-bit float; the mapping rule and the range are identical, the granularity
    is simply finer.
    """
    r = rng or random.Random()
    if range < 1:
        raise ValueError(f"range must be >= 1, got {range}")
    result = int(r.random() * range)
    if result < 0:  # defensive mirror of cpp:20
        result = 0
    if result >= range:  # cpp:21 -- reachable when random () returns 1.0
        result = range - 1
    return result


def random_uniform_number(rng: random.Random | None = None) -> float:
    """Port of ``RandomUniformNumber`` (numbergenerator.cpp:27-30): ``rand ()/RAND_MAX``."""
    return (rng or random.Random()).random()


def random_normal_number(mean: float, range: float, rng: random.Random | None = None) -> float:
    """Port of ``RandomNormalNumber`` (numbergenerator.cpp:32-83).

    The C++ sums twelve uniform draws, recentres the sum (which has mean 6) and
    scales it by ``range / 3``, then clamps to ``mean - range <= s <= mean + range``
    -- an Irwin-Hall approximation of ``N ( mean, range/3 )`` written as a
    comment at cpp:35.  The commented-out histogram test at cpp:49-81 is debug
    scaffolding and is not ported.
    """
    r = rng or random.Random()
    total = 0.0
    for _ in _NORMAL_DRAW_INDICES:
        total += r.random()
    value = (total - 6.0) * (range / 3.0) + mean
    if value < mean - range:
        value = mean - range
    if value > mean + range:
        value = mean + range
    return value


def apply_variance(num: int, variance: int, rng: random.Random | None = None) -> int:
    """Port of ``ApplyVariance`` (numbergenerator.cpp:85-93).

    Applies a negative-to-positive percentage variance to ``num``:
    ``factor = 100.0 + RandomNormalNumber ( 0.0, variance )``, then
    ``num * (factor / 100.0)`` truncated by the C int cast, which is Python's
    ``int ()`` for non-negative values.
    """
    r = rng or random.Random()
    variance_factor = 100.0 + random_normal_number(0.0, float(variance), rng=r)
    return int(num * (variance_factor / 100.0))


def generate_social_security_number(rng: random.Random | None = None) -> str:
    """Social security number, recordgenerator.cpp:105.

    ``UplinkSnprintf ( socialsecurity, ..., "%d", 10000000 + NumberGenerator::RandomNumber ( 99999999 ) )``
    -- an unpadded decimal integer, so 8 digits for values below 100,000,000 and
    9 digits above it.  There is no separator and no zero padding.
    """
    return str(SSN_BASE + random_number(SSN_SPAN, rng=rng))


def generate_phone_number(rng: random.Random | None = None) -> str:
    """Phone number, worldgenerator.cpp:3650.

    ``UplinkSnprintf ( ip, ..., "(0%d%d%d%d)%d%d%d%d%d%d",
    ...RandomNumber ( 10 ) x 10 )`` -- a literal ``0``, four digits, a closing
    parenthesis, then six digits (13 characters in total, e.g. ``(01234)567890``).
    In Uplink a person's phone number is the vlocation IP of their voice phone
    system (``person.cpp:109-115`` via ``worldgenerator.cpp:3713``), which is why
    this format lives in the world generator rather than in a telecom module.
    """
    r = rng or random.Random()
    digits = "".join(str(random_number(10, rng=r)) for _ in range(_PHONE_DIGITS))
    return f"(0{digits[:PHONE_AREA_DIGITS]}){digits[PHONE_AREA_DIGITS:]}"


def generate_date_of_birth(age: int, rng: random.Random | None = None) -> str:
    """Date of birth, recordgenerator.cpp:100-102.

    ``"%d - %d - %d"`` with day ``RandomNumber ( 28 ) + 1``, month
    ``RandomNumber ( 12 ) + 1`` and year ``2010 - age``.  The spaces around the
    dashes and the 2010 epoch are the source's, not a formatting preference.
    """
    r = rng or random.Random()
    day = random_number(28, rng=r) + 1
    month = random_number(12, rng=r) + 1
    return f"{day} - {month} - {DOB_YEAR_BASE - age}"


class BankAccountNumberAllocator:
    """Stateful port of ``BankComputer::GenerateUniqueAccountNumber``.

    ``bankcomputer.cpp:17`` seeds the counter with ``RandomNumber ( 999999 )``;
    every allocation adds another ``RandomNumber ( 999999 )`` (l.31) and keeps
    adding while the number is already in that bank's account tree (l.36-41).
    Account numbers are unique per bank in Uplink -- two banks may issue the same
    number -- so one allocator belongs to one bank.

    ``taken`` lets a caller seed the allocator with account numbers already
    issued by the bank (for example when rebuilding a world from a save).
    """

    def __init__(
        self,
        rng: random.Random | None = None,
        initial: int | None = None,
        taken: Iterable[int] | None = None,
    ) -> None:
        self._rng = rng or random.Random()
        if initial is None:
            self._previous = random_number(ACCOUNT_NUMBER_SPAN, rng=self._rng)
        else:
            self._previous = int(initial)
        self._taken: set[int] = set(taken or ())

    @property
    def previous(self) -> int:
        """The counter value as stored by the C++ (``previousaccno``)."""
        return self._previous

    def next(self, rng: random.Random | None = None) -> int:
        """Allocate one account number, skipping numbers already in the taken set."""
        r = rng or self._rng
        for _attempt in range(_MAX_GUARD_REDRAWS):
            self._previous += random_number(ACCOUNT_NUMBER_SPAN, rng=r)
            if self._previous not in self._taken:
                break
        else:
            raise RuntimeError(
                f"could not draw a unique account number after {_MAX_GUARD_REDRAWS} increments; "
                "the rng is degenerate or the taken set covers the reachable range"
            )
        self._taken.add(self._previous)
        return self._previous


def generate_bank_account_number(rng: random.Random | None = None) -> int:
    """One fresh account number, equivalent to a new bank's first allocation.

    Constructs an allocator (one seed draw, bankcomputer.cpp:17) and allocates
    from it (one increment, l.31), so the result is in ``[0, 2 * 999998]``.
    """
    return BankAccountNumberAllocator(rng=rng).next()


def _unique(
    draw: Callable[[random.Random], _T],
    count: int,
    rng: random.Random | None,
    taken: Iterable[_T] | None,
    label: str,
) -> list[_T]:
    """Draw ``count`` values from ``draw``, re-drawing any value already claimed.

    The guard is bounded: a value that cannot be found within
    ``_MAX_GUARD_REDRAWS`` attempts raises instead of silently returning a
    duplicate or spinning forever.
    """
    if count <= 0:
        return []
    r = rng or random.Random()
    used: set[_T] = set() if taken is None else set(taken)
    values: list[_T] = []
    for _ in range(count):
        for _attempt in range(_MAX_GUARD_REDRAWS):
            value = draw(r)
            if value not in used:
                break
        else:
            raise RuntimeError(
                f"could not draw a unique {label} after {_MAX_GUARD_REDRAWS} attempts; "
                "the rng is degenerate or the taken set covers the reachable space"
            )
        used.add(value)
        values.append(value)
    return values


def generate_unique_social_security_numbers(
    count: int,
    rng: random.Random | None = None,
    taken: Iterable[str] | None = None,
) -> list[str]:
    """A batch of social security numbers unique within the batch and against ``taken``."""
    return _unique(generate_social_security_number, count, rng, taken, label="social security number")


def generate_unique_phone_numbers(
    count: int,
    rng: random.Random | None = None,
    taken: Iterable[str] | None = None,
) -> list[str]:
    """A batch of phone numbers unique within the batch and against ``taken``."""
    return _unique(generate_phone_number, count, rng, taken, label="phone number")


def generate_unique_account_numbers(
    count: int,
    rng: random.Random | None = None,
    taken: Iterable[int] | None = None,
) -> list[int]:
    """A batch of account numbers from one bank, unique within the bank.

    Guarantees, per the C++ allocator: the counter only moves forward and never
    re-issues a number this bank already holds.
    """
    if count <= 0:
        return []
    allocator = BankAccountNumberAllocator(rng=rng, taken=taken)
    return [allocator.next() for _ in range(count)]
