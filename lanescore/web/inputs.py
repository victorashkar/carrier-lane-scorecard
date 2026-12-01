"""Turn form text into values, or say which field is wrong."""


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
