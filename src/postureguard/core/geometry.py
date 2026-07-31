"""Pure geometry helpers — no MediaPipe dependency, so they're unit-testable."""
import math
from typing import Tuple

Point = Tuple[float, float]


def angle_from_vertical(a: Point, b: Point) -> float:
    """Angle (deg) of the vector a->b measured from the vertical axis.

    0 deg means b is directly above/below a; 90 deg means horizontal.
    Always returns a value in [0, 90].
    """
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    # vertical reference is (0, 1); angle between vectors
    ang = math.degrees(math.atan2(abs(dx), abs(dy) + 1e-9))
    return ang


def midpoint(a: Point, b: Point) -> Point:
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def shoulder_tilt_ratio(left_sh: Point, right_sh: Point) -> float:
    """Vertical offset between shoulders as a fraction of shoulder width."""
    width = distance(left_sh, right_sh)
    if width < 1e-6:
        return 0.0
    return abs(left_sh[1] - right_sh[1]) / width
