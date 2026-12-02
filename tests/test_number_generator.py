"""Tests for ``core.number_generator`` -- seeded Uplink number generation.

The module under test has two layers, and each test names the reference source it
verifies (paths relative to ``uplink/src/``):

* RNG primitives -> ``world/generator/numbergenerator.cpp``
  (``RandomNumber`` l.16-25, ``RandomUniformNumber`` l.27-30,
  ``RandomNormalNumber`` l.32-83, ``ApplyVariance`` l.85-93).
* Concrete formats -> the call sites that build on those primitives:
  social security -> ``world/generator/recordgenerator.cpp:105``,
  phone number -> ``world/generator/worldgenerator.cpp:3650``,
  date of birth -> ``world/generator/recordgenerator.cpp:100-102``,
  bank account number -> ``world/computer/bankcomputer.cpp:17,28-45``.

Negative controls are deliberate, not filler. ``test_naive_*_can_collide`` feeds
a degenerate RNG to the *unguarded* draw and proves it repeats, so the collision
guards are never credited for a collision that could not happen. The guard tests
then force that exact collision and require the guard to resolve it.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import random
import re

import pytest

from core import number_generator as ng

PHONE_RE = re.compile(r"^\(0\d{4}\)\d{6}$")
SSN_RE = re.compile(r"^\d{8,9}$")
DOB_RE = re.compile(r"^(\d{1,2}) - (\d{1,2}) - (\d{4})$")


class ConstantRng(random.Random):
    """Random whose ``random()`` returns ``value`` for the first ``prefix_draws`` draws.

    With ``prefix_draws`` left at its default every draw collapses onto the same
    value, which is what makes the negative controls deterministic: a raw number
    generator fed this RNG MUST repeat, so a repeat is guaranteed rather than
    hoped for. After the prefix is spent the instance behaves like a normal
    seeded ``random.Random``.
    """

    def __init__(self, value: float, prefix_draws: int = 10**9, seed: int = 20261202) -> None:
        super().__init__(seed)
        self._value = value
        self._remaining = prefix_draws

    def random(self) -> float:
        if self._remaining > 0:
            self._remaining -= 1
            return self._value
        return super().random()


class SequenceRng(random.Random):
    """Random that returns ``values`` in order, then delegates to a seeded Random."""

    def __init__(self, values: list[float], seed: int = 20261202) -> None:
        super().__init__(seed)
        self._values = list(values)

    def random(self) -> float:
        if self._values:
            return self._values.pop(0)
        return super().random()


# ======================================================================
# RandomNumber (numbergenerator.cpp:16-25)
# ======================================================================
class TestRandomNumber:
    def test_draws_stay_inside_half_open_range(self):
        rng = random.Random(1)
        offers = [ng.random_number(1000, rng=rng) for _ in range(2000)]
        assert all(isinstance(value, int) for value in offers)
        assert min(offers) >= 0
        assert max(offers) < 1000

    def test_range_of_one_always_yields_zero(self):
        rng = random.Random(2)
        assert {ng.random_number(1, rng=rng) for _ in range(50)} == {0}

    def test_non_positive_range_is_rejected(self):
        with pytest.raises(ValueError):
            ng.random_number(0)
        with pytest.raises(ValueError):
            ng.random_number(-5)

    def test_upper_clamp_mirrors_the_cpp_float_rounding(self):
        """cpp:21 exists because (float) rand ()/RAND_MAX can round up to exactly 1.0."""
        assert ng.random_number(100, rng=ConstantRng(1.0)) == 99

    def test_zero_draw_maps_to_the_first_slot(self):
        assert ng.random_number(1000, rng=ConstantRng(0.0)) == 0

    def test_draw_is_truncated_not_rounded(self):
        assert ng.random_number(100, rng=ConstantRng(0.999)) == 99
        assert ng.random_number(10, rng=ConstantRng(0.15)) == 1

    def test_same_seed_reproduces_the_sequence(self):
        rng_a = random.Random(3)
        rng_b = random.Random(3)
        seq_a = [ng.random_number(50, rng=rng_a) for _ in range(20)]
        seq_b = [ng.random_number(50, rng=rng_b) for _ in range(20)]
        assert seq_a == seq_b
        assert len(set(seq_a)) > 5, "20 draws from 50 slots should not collapse to a few values"

    def test_different_seeds_produce_different_sequences(self):
        rng_a = random.Random(3)
        rng_b = random.Random(4)
        seq_a = [ng.random_number(50, rng=rng_a) for _ in range(10)]
        seq_b = [ng.random_number(50, rng=rng_b) for _ in range(10)]
        assert seq_a != seq_b


# ======================================================================
# RandomUniformNumber (numbergenerator.cpp:27-30)
# ======================================================================
class TestRandomUniformNumber:
    def test_draws_stay_in_the_unit_interval(self):
        rng = random.Random(5)
        values = [ng.random_uniform_number(rng=rng) for _ in range(5000)]
        assert min(values) >= 0.0
        assert max(values) < 1.0

    def test_it_passes_the_rng_draw_through_unchanged(self):
        assert ng.random_uniform_number(rng=ConstantRng(0.42)) == 0.42

    def test_same_seed_reproduces_the_sequence(self):
        rng_a = random.Random(6)
        rng_b = random.Random(6)
        assert [ng.random_uniform_number(rng=rng_a) for _ in range(5)] == [
            ng.random_uniform_number(rng=rng_b) for _ in range(5)
        ]


# ======================================================================
# RandomNormalNumber (numbergenerator.cpp:32-83)
# ======================================================================
class TestRandomNormalNumber:
    def test_draws_are_clamped_to_mean_plus_minus_range(self):
        """cpp:44-45 clamp the 12-uniform sum to ``mean - range <= s <= mean + range``."""
        rng = random.Random(7)
        values = [ng.random_normal_number(10.0, 9.0, rng=rng) for _ in range(2000)]
        assert min(values) >= 1.0
        assert max(values) <= 19.0

    def test_twelve_half_draws_centre_exactly_on_the_mean(self):
        """12 * 0.5 = 6.0 -> (6 - 6) * (range / 3) + mean == mean (cpp:39-42)."""
        assert ng.random_normal_number(10.0, 9.0, rng=ConstantRng(0.5)) == pytest.approx(10.0)

    def test_low_draws_clamp_to_the_lower_bound(self):
        assert ng.random_normal_number(10.0, 9.0, rng=ConstantRng(0.0)) == pytest.approx(1.0)

    def test_high_draws_clamp_to_the_upper_bound(self):
        assert ng.random_normal_number(10.0, 9.0, rng=ConstantRng(1.0)) == pytest.approx(19.0)

    def test_it_is_centred_like_a_normal_not_flat_like_a_uniform(self):
        rng = random.Random(8)
        values = [ng.random_normal_number(10.0, 9.0, rng=rng) for _ in range(4000)]
        mean = sum(values) / len(values)
        assert abs(mean - 10.0) < 0.2, f"empirical mean {mean} drifted off the requested mean"
        # ~68 % of a N(10, 3) mass sits within one standard deviation (range / 3).
        central = sum(1 for value in values if 7.0 <= value <= 13.0) / len(values)
        assert 0.55 < central < 0.85, f"central mass {central:.3f} does not look normal"

    def test_same_seed_reproduces_the_sequence(self):
        rng_a = random.Random(9)
        rng_b = random.Random(9)
        assert [ng.random_normal_number(0.0, 20.0, rng=rng_a) for _ in range(5)] == [
            ng.random_normal_number(0.0, 20.0, rng=rng_b) for _ in range(5)
        ]


# ======================================================================
# ApplyVariance (numbergenerator.cpp:85-93)
# ======================================================================
class TestApplyVariance:
    def test_zero_centred_variance_leaves_the_number_unchanged(self):
        assert ng.apply_variance(1000, 20, rng=ConstantRng(0.5)) == 1000

    def test_lowest_draw_applies_the_full_negative_variance(self):
        """factor = 100 + (-20) = 80 -> 1000 * 0.8 (cpp:88-89)."""
        assert ng.apply_variance(1000, 20, rng=ConstantRng(0.0)) == 800

    def test_highest_draw_applies_the_full_positive_variance(self):
        assert ng.apply_variance(1000, 20, rng=ConstantRng(1.0)) == 1200

    def test_result_is_truncated_toward_zero_like_the_cpp_int_cast(self):
        # 999 * (80.0 / 100.0) = 799.2; a C int cast (and Python int()) gives 799.
        assert ng.apply_variance(999, 20, rng=ConstantRng(0.0)) == 799

    def test_variance_never_escapes_the_configured_percentage(self):
        rng = random.Random(10)
        results = [ng.apply_variance(1000, 20, rng=rng) for _ in range(2000)]
        assert min(results) >= 800
        assert max(results) <= 1200

    def test_it_returns_an_int(self):
        assert isinstance(ng.apply_variance(1000, 20, rng=random.Random(11)), int)

    def test_same_seed_reproduces_the_value(self):
        assert ng.apply_variance(5000, 15, rng=random.Random(12)) == ng.apply_variance(
            5000, 15, rng=random.Random(12)
        )


# ======================================================================
# Social security numbers (recordgenerator.cpp:105)
# ======================================================================
class TestSocialSecurityNumber:
    def test_format_is_unpunctuated_eight_or_nine_digits(self):
        """cpp:105 is ``"%d", 10000000 + RandomNumber ( 99999999 )`` -- digits only."""
        rng = random.Random(13)
        for _ in range(2000):
            value = ng.generate_social_security_number(rng=rng)
            assert SSN_RE.match(value), f"{value!r} is not an 8-9 digit SSN"
            assert "-" not in value and " " not in value

    def test_range_matches_the_cpp_expression(self):
        assert ng.SSN_BASE == 10_000_000
        assert ng.SSN_SPAN == 99_999_999
        assert ng.SSN_BASE + ng.SSN_SPAN - 1 == 109_999_998
        rng = random.Random(14)
        for _ in range(2000):
            value = int(ng.generate_social_security_number(rng=rng))
            assert ng.SSN_BASE <= value <= ng.SSN_BASE + ng.SSN_SPAN - 1

    def test_lowest_draw_yields_the_unpadded_floor(self):
        assert ng.generate_social_security_number(rng=ConstantRng(0.0)) == "10000000"

    def test_same_seed_reproduces_the_number(self):
        assert ng.generate_social_security_number(rng=random.Random(15)) == ng.generate_social_security_number(
            rng=random.Random(15)
        )

    def test_different_seeds_produce_different_numbers(self):
        assert ng.generate_social_security_number(rng=random.Random(15)) != ng.generate_social_security_number(
            rng=random.Random(16)
        )


# ======================================================================
# Phone numbers (worldgenerator.cpp:3650)
# ======================================================================
class TestPhoneNumber:
    def test_format_is_zero_four_digits_parenthesised_then_six_digits(self):
        """cpp:3650 is ``"(0%d%d%d%d)%d%d%d%d%d%d"`` -- 13 characters, no other punctuation."""
        rng = random.Random(17)
        for _ in range(2000):
            value = ng.generate_phone_number(rng=rng)
            assert PHONE_RE.match(value), f"{value!r} does not match (0XXXX)YYYYYY"
            assert len(value) == 13

    def test_format_constants_match_the_cpp_literals(self):
        assert ng.PHONE_AREA_DIGITS == 4
        assert ng.PHONE_SUBSCRIBER_DIGITS == 6

    def test_mid_draw_yields_mid_digits(self):
        assert ng.generate_phone_number(rng=ConstantRng(0.5)) == "(05555)555555"

    def test_lowest_draw_yields_all_zero_digits(self):
        assert ng.generate_phone_number(rng=ConstantRng(0.0)) == "(00000)000000"

    def test_highest_draw_yields_all_nines(self):
        assert ng.generate_phone_number(rng=ConstantRng(1.0)) == "(09999)999999"

    def test_same_seed_reproduces_the_number(self):
        assert ng.generate_phone_number(rng=random.Random(18)) == ng.generate_phone_number(rng=random.Random(18))

    def test_different_seeds_produce_different_numbers(self):
        assert ng.generate_phone_number(rng=random.Random(18)) != ng.generate_phone_number(rng=random.Random(19))


# ======================================================================
# Date of birth (recordgenerator.cpp:100-102)
# ======================================================================
class TestDateOfBirth:
    def test_format_is_day_space_dash_space_month_space_dash_space_year(self):
        """cpp:100 is ``"%d - %d - %d"`` with spaces around the dashes."""
        rng = random.Random(20)
        for _ in range(500):
            value = ng.generate_date_of_birth(30, rng=rng)
            assert DOB_RE.match(value), f"{value!r} does not match 'D - M - YYYY'"

    def test_day_and_month_stay_inside_the_cpp_draw_ranges(self):
        """Day is ``RandomNumber(28) + 1`` -> 1..28; month is ``RandomNumber(12) + 1`` -> 1..12."""
        rng = random.Random(21)
        for _ in range(500):
            day, month, _year = DOB_RE.match(ng.generate_date_of_birth(25, rng=rng)).groups()
            assert 1 <= int(day) <= 28
            assert 1 <= int(month) <= 12

    def test_year_is_the_reference_year_minus_age(self):
        assert ng.DOB_YEAR_BASE == 2010
        rng = random.Random(22)
        for age in (0, 18, 21, 40, 90):
            _day, _month, year = DOB_RE.match(ng.generate_date_of_birth(age, rng=rng)).groups()
            assert int(year) == ng.DOB_YEAR_BASE - age

    def test_lowest_draws_yield_the_first_of_january(self):
        assert ng.generate_date_of_birth(21, rng=ConstantRng(0.0)) == "1 - 1 - 1989"

    def test_same_seed_reproduces_the_date(self):
        assert ng.generate_date_of_birth(21, rng=random.Random(23)) == ng.generate_date_of_birth(
            21, rng=random.Random(23)
        )


# ======================================================================
# Bank account numbers (bankcomputer.cpp:17,28-45)
# ======================================================================
class TestBankAccountNumber:
    def test_span_constant_matches_the_cpp_random_range(self):
        """bankcomputer.cpp:17,31,38 all draw ``RandomNumber ( 999999 )``."""
        assert ng.ACCOUNT_NUMBER_SPAN == 999_999

    def test_single_draw_stays_inside_the_cpp_bounds(self):
        """initial draw [0, 999998] plus one increment [0, 999998] -> [0, 1999996]."""
        rng = random.Random(24)
        numbers = [ng.generate_bank_account_number(rng=rng) for _ in range(500)]
        assert min(numbers) >= 0
        assert max(numbers) <= 2 * (ng.ACCOUNT_NUMBER_SPAN - 1)

    def test_same_seed_reproduces_the_number(self):
        assert ng.generate_bank_account_number(rng=random.Random(25)) == ng.generate_bank_account_number(
            rng=random.Random(25)
        )

    def test_allocator_only_moves_forward(self):
        allocator = ng.BankAccountNumberAllocator(rng=random.Random(26))
        numbers = [allocator.next() for _ in range(500)]
        assert numbers == sorted(numbers)
        assert len(set(numbers)) == len(numbers), "an allocator issued a duplicate account number"

    def test_allocator_first_number_only_uses_one_increment(self):
        allocator = ng.BankAccountNumberAllocator(rng=random.Random(27), initial=0)
        first = allocator.next()
        assert 0 <= first <= ng.ACCOUNT_NUMBER_SPAN - 1
        assert first == allocator.previous

    def test_allocator_skips_a_forced_collision(self):
        """cpp:36-41 re-adds a random step while the number is already in the accounts tree."""
        allocator = ng.BankAccountNumberAllocator(
            rng=SequenceRng([0.0, 0.5]), initial=5000, taken={5000}
        )
        assert allocator.next() == 5000 + 0 + 499_999

    def test_allocator_raises_when_the_rng_cannot_escape_the_taken_set(self):
        """A degenerate RNG that always adds zero can never leave an occupied slot."""
        allocator = ng.BankAccountNumberAllocator(rng=ConstantRng(0.0), initial=0, taken={0})
        with pytest.raises(RuntimeError, match="unique account number"):
            allocator.next()

    def test_separate_allocators_replay_identically(self):
        one = ng.BankAccountNumberAllocator(rng=random.Random(28))
        two = ng.BankAccountNumberAllocator(rng=random.Random(28))
        assert [one.next() for _ in range(20)] == [two.next() for _ in range(20)]


# ======================================================================
# Batch uniqueness guards
# ======================================================================
class TestBatchUniqueness:
    def test_phone_batch_is_unique(self):
        numbers = ng.generate_unique_phone_numbers(500, rng=random.Random(29))
        assert len(numbers) == 500
        assert len(set(numbers)) == 500

    def test_ssn_batch_is_unique(self):
        numbers = ng.generate_unique_social_security_numbers(500, rng=random.Random(30))
        assert len(numbers) == 500
        assert len(set(numbers)) == 500

    def test_account_batch_is_unique(self):
        numbers = ng.generate_unique_account_numbers(200, rng=random.Random(31))
        assert len(numbers) == 200
        assert len(set(numbers)) == 200

    def test_empty_batch_returns_empty_list(self):
        assert ng.generate_unique_phone_numbers(0, rng=random.Random(32)) == []
        assert ng.generate_unique_social_security_numbers(0, rng=random.Random(32)) == []
        assert ng.generate_unique_account_numbers(0, rng=random.Random(32)) == []

    # -- negative controls: the raw draw really can collide ------------------

    def test_naive_phone_draws_can_collide(self):
        """Control: an unguarded draw fed a degenerate RNG repeats, so the guard is not vacuous."""
        rng = ConstantRng(0.0)
        raw = [ng.generate_phone_number(rng=rng) for _ in range(20)]
        assert len(raw) == 20
        assert len(set(raw)) == 1, "negative control failed: the raw phone draw never repeated"

    def test_naive_ssn_draws_can_collide(self):
        rng = ConstantRng(0.0)
        raw = [ng.generate_social_security_number(rng=rng) for _ in range(20)]
        assert len(set(raw)) == 1, "negative control failed: the raw SSN draw never repeated"

    def test_naive_account_draws_can_collide(self):
        raw = [ng.generate_bank_account_number(rng=ConstantRng(0.0)) for _ in range(10)]
        assert len(set(raw)) == 1, "negative control failed: the raw account draw never repeated"

    # -- the guard defeats the exact collision the control proved ------------

    def test_ssn_guard_resolves_a_forced_collision(self):
        numbers = ng.generate_unique_social_security_numbers(2, rng=SequenceRng([0.0, 0.0]))
        assert numbers[0] == "10000000"
        assert numbers[1] != "10000000"
        assert len(set(numbers)) == 2

    def test_phone_guard_resolves_a_forced_collision(self):
        numbers = ng.generate_unique_phone_numbers(2, rng=SequenceRng([0.0] * 20))
        assert numbers[0] == "(00000)000000"
        assert numbers[1] != numbers[0]
        assert len(set(numbers)) == 2

    def test_ssn_guard_honours_a_preselected_taken_set(self):
        numbers = ng.generate_unique_social_security_numbers(
            1, rng=SequenceRng([0.0, 0.5]), taken={"10000000"}
        )
        assert numbers == ["59999999"]

    def test_batches_never_repeat_a_preselected_value(self):
        taken = {"(00000)000000"}
        numbers = ng.generate_unique_phone_numbers(50, rng=random.Random(33), taken=taken)
        assert taken.isdisjoint(numbers)
        assert len(set(numbers)) == 50

    def test_phone_guard_raises_when_the_space_is_exhausted(self):
        with pytest.raises(RuntimeError, match="unique phone number"):
            ng.generate_unique_phone_numbers(2, rng=ConstantRng(0.0))

    def test_account_guard_raises_when_the_space_is_exhausted(self):
        with pytest.raises(RuntimeError, match="unique account number"):
            ng.generate_unique_account_numbers(2, rng=ConstantRng(0.0))


# ======================================================================
# RNG injection discipline
# ======================================================================
def _snapshot(seed: int) -> tuple:
    rng = random.Random(seed)
    return (
        ng.random_number(100, rng=rng),
        ng.random_uniform_number(rng=rng),
        ng.random_normal_number(10.0, 9.0, rng=rng),
        ng.apply_variance(1000, 20, rng=rng),
        ng.generate_social_security_number(rng=rng),
        ng.generate_phone_number(rng=rng),
        ng.generate_date_of_birth(21, rng=rng),
        ng.generate_bank_account_number(rng=rng),
        ng.generate_unique_phone_numbers(3, rng=rng),
    )


class TestRngInjection:
    def test_one_seeded_rng_makes_the_whole_module_reproducible(self):
        assert _snapshot(34) == _snapshot(34)
        assert _snapshot(34) != _snapshot(35)

    def test_calls_never_disturb_the_global_random_state(self):
        before = random.getstate()
        _snapshot(36)
        # rng=None must also stay off the module-level random instance.
        ng.random_number(10)
        ng.generate_phone_number()
        ng.generate_unique_social_security_numbers(3)
        assert random.getstate() == before

    def test_module_never_calls_module_level_random_helpers(self, monkeypatch):
        """The house convention is ``rng or random.Random()``, never ``random.*``."""

        def boom(*args, **kwargs):
            raise AssertionError("core.number_generator touched the global random module")

        for name in (
            "random",
            "randint",
            "randrange",
            "choice",
            "choices",
            "uniform",
            "gauss",
            "normalvariate",
            "shuffle",
            "sample",
        ):
            monkeypatch.setattr(random, name, boom)

        explicit = random.Random(37)
        ng.random_number(10, rng=explicit)
        ng.random_uniform_number(rng=explicit)
        ng.random_normal_number(0.0, 10.0, rng=explicit)
        ng.apply_variance(100, 10, rng=explicit)
        ng.generate_social_security_number(rng=explicit)
        ng.generate_phone_number(rng=explicit)
        ng.generate_date_of_birth(30, rng=explicit)
        ng.generate_bank_account_number(rng=explicit)
        ng.generate_unique_account_numbers(2, rng=explicit)

        # And with the default (fresh Random() per call) path.
        assert ng.generate_phone_number() is not None
        assert ng.generate_social_security_number() is not None
