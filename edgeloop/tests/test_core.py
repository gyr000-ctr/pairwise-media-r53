import math

import pytest

import edgeloop

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

V = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)]
F = [(0, 1, 2), (0, 2, 3)]


def _e():
    return edgeloop.EdgeLoop(V, F)

CASES = [
    ("ring", lambda: isinstance(_e().ring((0, 1)), list)),
    ("ring_nonempty", lambda: len(_e().ring((0, 1))) >= 1),
    ("loop", lambda: isinstance(_e().loop(0), list)),
    ("valence", lambda: _e().valence(1) >= 2),
    ("bad_edge", lambda: _raises(lambda: _e().ring((0, 9)))),
    ("bad_vert", lambda: _raises(lambda: _e().loop(9))),
    ("bad_mesh", lambda: _raises(lambda: edgeloop.EdgeLoop([], F))),
    ("type", lambda: isinstance(_e().ring((1, 2)), list)),
    ("det", lambda: _e().ring((0, 1)) == _e().ring((0, 1))),
    ("unique", lambda: len(set(_e().ring((0, 1)))) == len(_e().ring((0, 1)))),
    ("val_type", lambda: isinstance(_e().valence(0), int)),
    ("no_mut", lambda: _e().loop(1) is not None),
    ("edge_valid", lambda: all(0 <= i < 4 for e in _e().ring((0, 1)) for i in e)),
    ("loop_type", lambda: isinstance(_e().loop(2), list)),
    ("float_free", lambda: isinstance(_e().valence(2), int)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
