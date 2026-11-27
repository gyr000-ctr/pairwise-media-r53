import math

import pytest

import tessfactor

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

EDGE = (2, 3, 4)


def _t():
    return tessfactor.TessFactor(64, 1.0)

CASES = [
    ("factor", lambda: isinstance(_t().factor(1.0, 1.0), int)),
    ("clamped", lambda: 1 <= _t().factor(1000.0, 1.0) <= 64),
    ("near_more", lambda: _t().factor(1.0, 1.0) >= _t().factor(1.0, 100.0)),
    ("watertight", lambda: _t().watertight(3, 3) is True),
    ("triangles", lambda: _t().triangles(EDGE, 2) > 0),
    ("bad_max", lambda: _raises(lambda: tessfactor.TessFactor(0, 1.0))),
    ("bad_target", lambda: _raises(lambda: tessfactor.TessFactor(64, 0.0))),
    ("bad_edge", lambda: _raises(lambda: _t().triangles((1, 1), 1))),
    ("bad_dist", lambda: _raises(lambda: _t().factor(1.0, 0.0))),
    ("type", lambda: isinstance(_t().triangles(EDGE, 2), int)),
    ("det", lambda: _t().factor(1.0, 2.0) == _t().factor(1.0, 2.0)),
    ("nan", lambda: _raises(lambda: _t().factor(float('nan'), 1.0))),
    ("no_mut", lambda: _t().triangles(EDGE, 2) is not None),
    ("edge_monotone", lambda: _t().triangles((2, 2, 2), 1) <= _t().triangles((8, 8, 8), 4)),
    ("watertight_type", lambda: isinstance(_t().watertight(2, 2), bool)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
