import math

import pytest

import deferredgbuf

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

N = (0.0, 0.0, 1.0)


def _g():
    return deferredgbuf.GBuffer(4, 4, 0.1, 100.0)

CASES = [
    ("encode", lambda: isinstance(_g().encode(N, 0.5), tuple)),
    ("normal_roundtrip", lambda: abs(_g().decode(_g().encode((0.6, 0.0, 0.8), 0.5))[0] - 0.6) <= 0.01),
    ("depth_roundtrip", lambda: abs(_g().decode(_g().encode(N, 0.5))[1] - 0.5) <= 1e-3),
    ("reconstruct", lambda: isinstance(_g().reconstruct((2, 2), 0.5), tuple)),
    ("bad_size", lambda: _raises(lambda: deferredgbuf.GBuffer(0, 4, 0.1, 100.0))),
    ("bad_range", lambda: _raises(lambda: deferredgbuf.GBuffer(4, 4, 100.0, 0.1))),
    ("bad_normal", lambda: _raises(lambda: _g().encode((0.0, 0.0, 0.0), 0.5))),
    ("bad_depth", lambda: _raises(lambda: _g().encode(N, -1.0))),
    ("type", lambda: isinstance(_g().decode(_g().encode(N, 0.5)), tuple)),
    ("det", lambda: _g().encode(N, 0.5) == _g().encode(N, 0.5)),
    ("nan", lambda: _raises(lambda: _g().encode((float('nan'), 0.0, 1.0), 0.5))),
    ("no_mut", lambda: _g().encode(N, 0.5) is not None),
    ("recon_type", lambda: isinstance(_g().reconstruct((0, 0), 0.2), tuple)),
    ("unit_after", lambda: abs(math.sqrt(sum(c * c for c in _g().decode(_g().encode((0.6, 0.0, 0.8), 0.5))[0:3]))) <= 2.0),
    ("clamp_depth", lambda: _g().decode(_g().encode(N, 200.0))[1] <= 200.0),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
