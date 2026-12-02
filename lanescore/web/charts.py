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


def legend(entries, y=12):
    """Names of the (name, colour) entries next to a swatch."""
    parts, x = [], LABEL_WIDTH
    for name, colour in entries:
        parts.append(f'<rect x="{x}" y="{y - 10}" width="12" height="12" fill="{colour}"/>')
        parts.append(text(x + 18, y, name))
        x += 40 + 7 * len(name)
    return parts


def stacked_bars(label, names, rows, format_value):
    """One bar per row, made of two parts whose sum is printed at the end.

    `names` labels the two parts; `rows` is a list of (name, first, second).
    """
    largest = max((first + second for _, first, second in rows), default=0) or 1
    scale = (WIDTH - LABEL_WIDTH - VALUE_WIDTH - 10) / largest
    parts = legend(list(zip(names, (BLUE, ORANGE))))
    for index, (name, first, second) in enumerate(rows):
        y = TOP + ROW * index + 4
        parts.append(text(LABEL_WIDTH - 8, y + 12, name, "end"))
        x = LABEL_WIDTH
        for value, part, colour in ((first, names[0], BLUE), (second, names[1], ORANGE)):
            width = max(0, value * scale - 2)
            parts.append(titled(
                f"{name}, {part}: {format_value(value)}",
                f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="16" fill="{colour}"/>'))
            x += value * scale
        parts.append(text(WIDTH, y + 12, format_value(first + second), "end"))
    return svg(WIDTH, TOP + ROW * len(rows) + 8, label, parts)


def paired_bars(label, names, rows, format_value):
    """Two bars per row, one under the other, to compare two prices of the same thing.

    `names` labels the two bars; `rows` is a list of (name, first, second).
    """
    largest = max((max(first, second) for _, first, second in rows), default=0) or 1
    scale = (WIDTH - LABEL_WIDTH - VALUE_WIDTH - 10) / largest
    parts = legend(list(zip(names, (BLUE, ORANGE))))
    for index, (name, first, second) in enumerate(rows):
        y = TOP + 2 * ROW * index + 4
        parts.append(text(LABEL_WIDTH - 8, y + 18, name, "end"))
        for offset, value, part, colour in ((0, first, names[0], BLUE),
                                            (18, second, names[1], ORANGE)):
            parts.append(titled(
                f"{name}, {part}: {format_value(value)}",
                f'<rect x="{LABEL_WIDTH}" y="{y + offset}" width="{value * scale:.1f}" '
                f'height="14" fill="{colour}"/>'))
            parts.append(text(WIDTH, y + offset + 11, format_value(value), "end"))
    return svg(WIDTH, TOP + 2 * ROW * len(rows) + 8, label, parts)


def crossing_lines(label, x_label, lines, x_max, marker, format_value):
    """Straight lines from (0, start) to (x_max, end); the lowest ones are drawn bold.

    `lines` is a list of (name, start, end, bold); `marker` is the x value in use.
    """
    height, left, right, bottom = 260, 80, WIDTH - 60, 220
    values = [v for _, start, end, _ in lines for v in (start, end)]
    low, high = min(values), max(values)
    span = (high - low) or 1

    def x(value):
        return left + value / x_max * (right - left)

    def y(value):
        return bottom - (value - low) / span * (bottom - 20)

    parts = []
    for step in range(5):
        value = low + span * step / 4
        parts.append(line(left, y(value), right, y(value)))
        parts.append(text(left - 8, y(value) + 4, format_value(value), "end", SOFT))
        parts.append(text(x(x_max * step / 4), bottom + 18,
                          format_value(x_max * step / 4), "middle", SOFT))
    parts.append(text((left + right) / 2, height - 4, x_label, "middle", SOFT))
    parts.append(line(x(marker), 20, x(marker), bottom, INK, 1, "4 4"))
    for name, start, end, bold in lines:
        colour = BLUE if bold else SOFT
        parts.append(titled(
            f"{name}: {format_value(start)} at zero, {format_value(end)} at {format_value(x_max)}",
            line(x(0), y(start), x(x_max), y(end), colour, 2 if bold else 1)))
    for (name, _, _, _), label_y in zip(lines, spread([y(end) for _, _, end, _ in lines], 14)):
        parts.append(text(right + 6, label_y + 4, name))
    return svg(WIDTH, height, label, parts)


def spread(positions, gap):
    """Move labels down until each is at least `gap` below the one above it."""
    order = sorted(range(len(positions)), key=positions.__getitem__)
    placed, previous = list(positions), None
    for index in order:
        if previous is not None:
            placed[index] = max(placed[index], previous + gap)
        previous = placed[index]
    return placed


ROUTE_COLOURS = ("#2a78d6", "#eb6834", "#1f8a5b", "#8a4fc7", "#b8860b", "#c2417c")


def route_map(label, depot, routes, describe):
    """Stops and the way through them. `routes` are lists of (name, x, y).

    Routes share colours when there are more than six; numbers tell them apart.
    """
    size, margin = 520, 24
    points = [depot] + [(x, y) for route in routes for _, x, y in route]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    scale = (size - 2 * margin) / max(max(xs) - min(xs), max(ys) - min(ys), 1)

    def place(x, y):  # north is up, so y is turned round
        return margin + (x - min(xs)) * scale, margin + (max(ys) - y) * scale

    parts = []
    for number, route in enumerate(routes, 1):
        colour = ROUTE_COLOURS[(number - 1) % len(ROUTE_COLOURS)]
        way = [place(*depot)] + [place(x, y) for _, x, y in route] + [place(*depot)]
        corners = " ".join(f"{x:.1f},{y:.1f}" for x, y in way)
        parts.append(titled(
            describe(number), f'<polyline points="{corners}" fill="none" stroke="{colour}" '
                              'stroke-width="2" stroke-linejoin="round"/>'))
        for name, stop_x, stop_y in route:
            x, y = place(stop_x, stop_y)
            parts.append(titled(
                f"{name}, route {number}",
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="{colour}" stroke="#fff" '
                'stroke-width="2"/>',
                f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="10" '
                f'fill="#fff">{number}</text>'))
    x, y = place(*depot)
    parts.append(titled("terminal", f'<rect x="{x - 7:.1f}" y="{y - 7:.1f}" width="14" '
                                    f'height="14" fill="{INK}"/>'))
    return svg(size, size, label, parts)


def control_chart(label, average, points):
    """Monthly rates with their limits. `points` are (name, rate, low, high, signal)."""
    left, right, top, bottom, height = 60, WIDTH - 70, 30, 220, 250
    highest = max(max(rate, high) for _, rate, _, high, _ in points) or 1

    def y(rate):
        return bottom - rate / highest * (bottom - top)

    step = (right - left) / len(points)
    parts = legend([("ordinary month", BLUE), ("outside the limits or in a run", ORANGE)])
    for share in (0, 0.5, 1):
        parts.append(line(left, y(share * highest), right, y(share * highest)))
        parts.append(text(left - 8, y(share * highest) + 4, f"{share * highest:.0%}", "end", SOFT))
    parts.append(line(left, y(average), right, y(average), INK))
    parts.append(text(right + 6, y(average) + 4, "average", colour=SOFT))
    previous = None
    for index, (name, rate, low, high, signal) in enumerate(points):
        start, middle = left + step * index, left + step * (index + 0.5)
        for limit in (low, high):  # the limits change with the size of the month
            parts.append(line(start, y(limit), start + step, y(limit), SOFT, 1, "4 3"))
        if previous:
            parts.append(line(*previous, middle, y(rate), BLUE, 2))
        previous = middle, y(rate)
    for index, (name, rate, low, high, signal) in enumerate(points):
        middle = left + step * (index + 0.5)
        colour, shape = (ORANGE, 7) if signal else (BLUE, 5)
        parts.append(titled(
            f"{name}: {rate:.1%} late, limits {low:.1%} to {high:.1%}. {signal}",
            f'<circle cx="{middle:.1f}" cy="{y(rate):.1f}" r="{shape}" fill="{colour}"/>'))
        parts.append(text(middle, bottom + 18, name[2:], "middle", SOFT))
    return svg(WIDTH, height, label, parts)


def bars(label, rows, largest, format_value):
    """One bar for each (name, value), on a scale from 0 to `largest`."""
    scale = (WIDTH - LABEL_WIDTH - VALUE_WIDTH) / largest
    parts = []
    for index, (name, value) in enumerate(rows):
        y = ROW * index + 4
        parts.append(text(LABEL_WIDTH - 8, y + 12, name, "end"))
        parts.append(titled(
            f"{name}: {format_value(value)}",
            f'<rect x="{LABEL_WIDTH}" y="{y}" width="{value * scale:.1f}" height="16" '
            f'fill="{BLUE}"/>'))
        parts.append(text(WIDTH, y + 12, format_value(value), "end"))
    return svg(WIDTH, ROW * len(rows) + 8, label, parts)


def bars_against_limits(label, rows):
    """A bar per (name, value, limit); a dark mark shows the limit, and a bar past
    its limit is orange. A limit of None draws no mark."""
    largest = max([v for _, v, _ in rows] + [lim for _, _, lim in rows if lim], default=0) or 1
    scale = (WIDTH - LABEL_WIDTH - VALUE_WIDTH - 10) / largest
    parts = legend([("within the limit", BLUE), ("over the limit", ORANGE)])
    for index, (name, value, limit) in enumerate(rows):
        y = TOP + ROW * index + 4
        over = limit is not None and value > limit
        parts.append(text(LABEL_WIDTH - 8, y + 12, name, "end"))
        marks = [f'<rect x="{LABEL_WIDTH}" y="{y}" width="{value * scale:.1f}" height="16" '
                 f'fill="{ORANGE if over else BLUE}"/>']
        if limit is not None:
            x = LABEL_WIDTH + limit * scale
            marks.append(line(x, y - 3, x, y + 19, INK, 3))
        tooltip = f"{name}: {value:,}" + ("" if limit is None else f" of a limit of {limit:,}")
        parts.append(titled(tooltip, *marks))
        parts.append(text(WIDTH, y + 12, f"{value:,}", "end"))
    return svg(WIDTH, TOP + ROW * len(rows) + 8, label, parts)
