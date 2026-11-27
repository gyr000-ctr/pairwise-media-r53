"""Adaptive tessellation factors for triangle domains (standard library only).

An edge factor is derived from the edge's world-space length and its
distance to the viewer.  With a unit focal length the projected edge
length in pixels is ``length / dist``; dividing by the per-pixel error
budget ``target_px`` gives the analytic (real-valued) factor::

    raw = length / (dist * target_px)

The raw value is then turned into the integer factor that is handed to the
tessellator:

* ``raw <= 1`` needs no subdivision and yields exactly ``1``;
* otherwise the value is rounded **up to an even integer** (the chosen,
  deterministic rounding rule), then clamped so the result always lies in
  ``[1, max_factor]``.

Because both sides of a shared edge receive identical ``length``/``dist``
inputs, they compute the same integer factor; :meth:`TessFactor.watertight`
checks that property.  :meth:`TessFactor.triangles` reports the exact
integer triangle count of a uniformly tessellated patch:

    N = max(edge[0], edge[1], edge[2], inner);  count = N * N

All arithmetic for the count is exact integer arithmetic, so it matches the
factor formula without any floating-point tolerance.  Only the Python
standard library is used.
"""

import math

__all__ = ["TessFactor"]

_ROUND_RULE = "ceil-to-even"


def _is_number(value):
    """True for real numbers (bools are deliberately rejected)."""
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _finite(name, value):
    if not _is_number(value):
        raise TypeError(
            "%s must be a real number, got %s" % (name, type(value).__name__)
        )
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("%s must be finite, got %r" % (name, value))
    return value


def _positive(name, value):
    value = _finite(name, value)
    if value <= 0.0:
        raise ValueError("%s must be > 0, got %r" % (name, value))
    return value


def _integral(name, value, minimum=1):
    """Validate an integer-valued argument and return it as ``int``."""
    value = _finite(name, value)
    if value != math.floor(value):
        raise ValueError("%s must be an integer, got %r" % (name, value))
    result = int(value)
    if result < minimum:
        raise ValueError("%s must be >= %d, got %d" % (name, minimum, result))
    return result


class TessFactor:
    """Screen-space adaptive tessellation factor calculator.

    Parameters
    ----------
    max_factor:
        Maximum edge/interior factor; must be an integer >= 1.
    target_px:
        Allowed screen-space error per tessellated segment, in pixels;
        must be a finite number > 0.
    """

    def __init__(self, max_factor, target_px):
        # Errors on the max factor are deliberately distinguishable by type:
        # a wrong type raises TypeError, an unusable value raises ValueError.
        self.max_factor = _integral("max_factor", max_factor, minimum=1)
        self.target_px = _positive("target_px", target_px)
        self._target_px = self.target_px
        self._round_rule = _ROUND_RULE

    # -- factors ---------------------------------------------------------
    def factor(self, length, dist):
        """Return the integer tessellation factor for one edge.

        ``length`` is the edge length in world units (>= 0) and ``dist`` its
        distance to the viewer (> 0).  The result always lies in
        ``[1, max_factor]`` and is computed deterministically.
        """
        length = _finite("length", length)
        if length < 0.0:
            raise ValueError("length must be >= 0, got %r" % (length,))
        dist = _positive("dist", dist)

        if length == 0.0:
            return 1

        denom = dist * self._target_px
        if denom <= 0.0:  # underflow: treat as infinitely far away / sub-pixel
            raw = math.inf
        else:
            raw = length / denom

        if raw <= 1.0:
            return 1

        # Deterministic rounding: up to the next even integer.
        rounded = math.ceil(raw)
        if rounded & 1:
            rounded += 1
        if rounded > self.max_factor:
            rounded = self.max_factor
        return rounded

    # -- watertight shared edges ----------------------------------------
    def watertight(self, a, b):
        """True when the two sides of a shared edge agree on the factor."""
        a = _integral("a", a, minimum=1)
        b = _integral("b", b, minimum=1)
        return bool(a == b)

    # -- triangle count --------------------------------------------------
    def triangles(self, edge, inner):
        """Exact number of triangles for a triangle patch.

        ``edge`` must be a sequence of exactly three integer factors (one
        per edge) and ``inner`` the integer interior factor.  The patch is
        tessellated at the highest requested level ``N = max(edge, inner)``,
        which produces ``N * N`` triangles.
        """
        if isinstance(edge, (str, bytes)) or not hasattr(edge, "__len__"):
            raise TypeError("edge must be a sequence of three factors")
        if len(edge) != 3:
            raise ValueError("edge must contain exactly three factors, got %d" % len(edge))
        e0 = _integral("edge[0]", edge[0], minimum=1)
        e1 = _integral("edge[1]", edge[1], minimum=1)
        e2 = _integral("edge[2]", edge[2], minimum=1)
        level = _integral("inner", inner, minimum=1)
        if e0 > level:
            level = e0
        if e1 > level:
            level = e1
        if e2 > level:
            level = e2
        return level * level
