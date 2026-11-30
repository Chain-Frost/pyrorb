"""Exact equivalence of the integer-shift rounding optimisation."""

from fractions import Fraction

import pytest

from runoff_routing._cmd644.precision import nearest_binary


def _fraction_reference(value: Fraction, bits: int) -> Fraction:
    """Previous exact Fraction-based algorithm, independent of the shift path."""
    if not value:
        return Fraction()
    magnitude = abs(value)
    order = magnitude.numerator.bit_length() - magnitude.denominator.bit_length()
    if magnitude < Fraction(2) ** order:
        order -= 1
    step = Fraction(2) ** (order + 1 - bits)
    scaled = magnitude / step
    integer, remainder = divmod(scaled.numerator, scaled.denominator)
    if 2 * remainder > scaled.denominator or (2 * remainder == scaled.denominator and integer % 2):
        integer += 1
    return (1 if value > 0 else -1) * step * integer


@pytest.mark.parametrize("bits", [1, 2, 24, 53, 80])
def test_exact_rounding_boundaries(bits: int) -> None:
    assert nearest_binary(Fraction(0), bits) == 0
    for order in (-1074, -150, -127, -126, -1, 0, 1, 127, 128, 1023):
        step = Fraction(2) ** (order + 1 - bits)
        for integer in (2 ** (bits - 1), 2 ** (bits - 1) + 1, 2**bits - 1):
            for offset in (-Fraction(1, 2**20), Fraction(0), Fraction(1, 2**20)):
                value = (integer + Fraction(1, 2) + offset) * step
                for signed in (value, -value):
                    assert nearest_binary(signed, bits) == _fraction_reference(signed, bits)
        for value in (Fraction(2) ** order, -(Fraction(2) ** order)):
            assert nearest_binary(value, bits) == value


@pytest.mark.parametrize("bits", [24, 53])
def test_exact_rounding_general_rationals(bits: int) -> None:
    for index in range(1, 513):
        # Deterministic non-dyadic ratios spanning unequal numerator/denominator widths.
        numerator = (1 << (index % 173)) + 31 * index
        denominator = (1 << (index * 19 % 181)) + 17 * index + 1
        value = Fraction(numerator, denominator)
        for signed in (value, -value):
            assert nearest_binary(signed, bits) == _fraction_reference(signed, bits)
