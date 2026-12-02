"""Freight class from density.

Class-based LTL tariffs charge light, bulky freight more per pound: the lower the
density, the higher the class and the rate. Since 2025 the National Motor Freight
Classification gives most commodities a class from density alone, on this scale of
13 steps. Some commodities still have their own class; this program does not know
commodities, so it always uses density.
"""
from fractions import Fraction

# (lowest density in lb per cubic foot, class), densest first.
DENSITY_SCALE = (
    (Fraction(50), "50"),
    (Fraction(35), "55"),
    (Fraction(30), "60"),
    (Fraction(45, 2), "65"),
    (Fraction(15), "70"),
    (Fraction(12), "85"),
    (Fraction(10), "92.5"),
    (Fraction(8), "100"),
    (Fraction(6), "125"),
    (Fraction(4), "175"),
    (Fraction(2), "250"),
    (Fraction(1), "300"),
    (Fraction(0), "400"),
)
CLASSES = tuple(freight_class for _, freight_class in DENSITY_SCALE)  # 50 ... 400


def density(weight_lb, volume_ft3):
    """Pounds per cubic foot, exact, so that 15 lb/ft3 is not read as 14.999."""
    if weight_lb <= 0 or volume_ft3 <= 0:
        raise ValueError("weight and volume must be positive")
    return Fraction(weight_lb, volume_ft3)


def class_for_density(lb_per_ft3):
    """'70' for 15 to under 22.5 lb/ft3; a density on a step boundary takes the denser class."""
    for lowest, freight_class in DENSITY_SCALE:
        if lb_per_ft3 >= lowest:
            return freight_class
    raise ValueError("density must be positive")


def freight_class(weight_lb, volume_ft3):
    return class_for_density(density(weight_lb, volume_ft3))


def check_class(text):
    """A class name from the scale, for loading files and reading forms."""
    text = text.strip()
    if text not in CLASSES:
        raise ValueError(f"{text!r} is not a freight class; use one of {', '.join(CLASSES)}")
    return text
