"""Charts drawn as SVG on the server, so the pages need no JavaScript.

Every mark carries a <title>, which browsers show as a tooltip, and every chart
stands next to a table with the same numbers.
"""
from markupsafe import Markup, escape

WIDTH = 760
LABEL_WIDTH = 110
VALUE_WIDTH = 70
ROW = 24
TOP = 24
INK, SOFT, GRID = "#1c2128", "#5b6470", "#dde1e6"
BLUE, ORANGE = "#2a78d6", "#eb6834"


def svg(width, height, label, parts):
    return Markup(
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="{escape(label)}" font-family="system-ui, sans-serif" font-size="12">'
        + "".join(parts) + "</svg>")


def text(x, y, value, anchor="start", colour=INK):
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
            f'fill="{colour}">{escape(value)}</text>')


def line(x1, y1, x2, y2, colour=GRID, width=1, dash=""):
    dashes = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{colour}" stroke-width="{width}"{dashes}/>')


def titled(tooltip, *marks):
    return f"<g><title>{escape(tooltip)}</title>{''.join(marks)}</g>"


def rate_ranges(label, rows):
    """A dot for each rate with a line for its 95 % range.

    `rows` is a list of (name, rate, low, high, tooltip); rates are 0 to 1.
    """
    height = TOP + ROW * len(rows) + 8

    def x(rate):
        return LABEL_WIDTH + rate * (WIDTH - LABEL_WIDTH - VALUE_WIDTH)

    parts = []
    for tick in (0, 0.25, 0.5, 0.75, 1):
        parts.append(line(x(tick), TOP - 6, x(tick), height))
        parts.append(text(x(tick), 12, f"{tick:.0%}", "middle", SOFT))
    for index, (name, rate, low, high, tooltip) in enumerate(rows):
        y = TOP + ROW * index + ROW / 2
        parts.append(text(LABEL_WIDTH - 8, y + 4, name, "end"))
        parts.append(titled(
            tooltip, line(x(low), y, x(high), y, BLUE, 2),
            f'<circle cx="{x(rate):.1f}" cy="{y:.1f}" r="5" fill="{BLUE}"/>'))
        parts.append(text(WIDTH, y + 4, f"{rate:.1%}", "end"))
    return svg(WIDTH, height, label, parts)
