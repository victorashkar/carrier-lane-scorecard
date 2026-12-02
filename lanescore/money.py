"""Money helpers. All amounts inside the program are whole cents (int).

Floats cannot hold most cent amounts exactly, so dollars are parsed with Decimal
and every division is rounded half up in one place.
"""
from decimal import Decimal, InvalidOperation


def to_cents(text):
    """'12.34' -> 1234. Raises ValueError for anything that is not exact cents."""
    try:
        cents = Decimal(text.strip()) * 100
    except InvalidOperation:
        raise ValueError(f"not a dollar amount: {text!r}") from None
    if not cents.is_finite() or cents != int(cents):
        raise ValueError(f"not an exact cent amount: {text!r}")
    return int(cents)


def format_usd(cents):
    """1234 -> '12.34' (no currency sign, so it can go straight into a CSV)."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def readable_usd(cents):
    """1234567 -> '12,345.67', for pages people read rather than files they import."""
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100:,}.{cents % 100:02d}"


def divide_half_up(numerator, denominator):
    """Integer division that rounds halves up. For non-negative numerators."""
    return (2 * numerator + denominator) // (2 * denominator)


def to_basis_points(text):
    """A percentage such as '18.5' -> 1850."""
    return to_cents(text)
