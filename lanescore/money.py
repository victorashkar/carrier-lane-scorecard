"""Money helpers. All amounts inside the program are whole cents (int).

Floats cannot hold most cent amounts exactly, so dollars are parsed with Decimal
and every division is rounded half up in one place.
"""
from decimal import Decimal, InvalidOperation


def _whole_units(text, per_dollar, unit):
    try:
        units = Decimal(text.strip()) * per_dollar
    except InvalidOperation:
        raise ValueError(f"not a dollar amount: {text!r}") from None
    if not units.is_finite() or units != int(units):
        raise ValueError(f"not an exact {unit} amount: {text!r}")
    return int(units)


def to_cents(text):
    """'12.34' -> 1234. Raises ValueError for anything that is not exact cents."""
    return _whole_units(text, 100, "cent")


def to_mills(text):
    """'3.859' -> 3859. Fuel prices are quoted to a tenth of a cent per gallon."""
    return _whole_units(text, 1000, "tenth-of-a-cent")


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
