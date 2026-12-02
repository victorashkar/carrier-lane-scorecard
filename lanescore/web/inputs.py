"""Turn form text into values, or say which field is wrong."""
from ..money import format_usd, to_basis_points, to_cents
from ..workdays import parse_date


class InputError(ValueError):
    """The message is shown to the user."""


def whole_number(form, name, label, default, low, high):
    text = form.get(name, "").strip()
    if not text:
        return default
    try:
        value = int(text)
    except ValueError:
        raise InputError(f"{label}: '{text}' is not a whole number") from None
    if not low <= value <= high:
        raise InputError(f"{label}: must be from {low} to {high}, not {value}")
    return value


def one_of(form, name, label, choices, default):
    value = form.get(name, "").strip() or default
    if value not in choices:
        raise InputError(f"{label}: '{value}' is not one of {', '.join(choices)}")
    return value


def iso_date(form, name, label, default):
    text = form.get(name, "").strip()
    if not text:
        return default
    try:
        return parse_date(text).isoformat()
    except ValueError:
        raise InputError(f"{label}: '{text}' is not a date such as 2025-12-31") from None


def money(form, name, label, default, high):
    """Whole cents from a dollar amount between 0 and `high` cents."""
    text = form.get(name, "").strip()
    if not text:
        return default
    try:
        cents = to_cents(text)
    except ValueError:
        raise InputError(f"{label}: '{text}' is not an amount such as 150 or 99.50") from None
    if not 0 <= cents <= high:
        raise InputError(f"{label}: must be from 0 to {format_usd(high)}, not {text}")
    return cents


def percentage(form, name, label, default):
    """Basis points from a percentage between 0 and 100, such as 72.5."""
    text = form.get(name, "").strip()
    if not text:
        return default
    try:
        bp = to_basis_points(text)
    except ValueError:
        raise InputError(f"{label}: '{text}' is not a percentage such as 70 or 72.5") from None
    if not 0 <= bp <= 10000:
        raise InputError(f"{label}: must be from 0 to 100, not {text}")
    return bp
