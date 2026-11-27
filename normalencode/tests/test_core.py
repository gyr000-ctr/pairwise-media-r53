import math

import pytest

import normalencode

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

N = (0.0, 0.0, 1.0)


def _n():
    return normalencode.NormalEncode()

CASES = [
    ("encode_pair", lambda: len(_n().encode(N, 'sphere')) == 2),
    ("range", lambda: all(0.0 <= c <= 1.0 for c in _n().encode((0.6, 0.0, 0.8), 'oct'))),
    ("roundtrip", lambda: abs(_n().decode(_n().encode((0.6, 0.0, 0.8), 'oct'), 'oct')[2] - 0.8) <= 0.01),
    ("hemi", lambda: isinstance(_n().encode((0.0, 0.0, 1.0), 'hemi'), tuple)),
    ("hemi_reject", lambda: _raises(lambda: _n().encode((0.0, 0.0, -1.0), 'hemi'))),
    ("zero", lambda: _raises(lambda: _n().encode((0.0, 0.0, 0.0), 'sphere'))),
    ("bad_method", lambda: _raises(lambda: _n().encode(N, 'bogus'))),
    ("bad_uv", lambda: _raises(lambda: _n().decode((1.5, 0.5), 'oct'))),
    ("type", lambda: isinstance(_n().encode(N, 'sphere'), tuple)),
    ("det", lambda: _n().encode(N, 'sphere') == _n().encode(N, 'sphere')),
    ("nan", lambda: _raises(lambda: _n().encode((float('nan'), 0.0, 1.0), 'sphere'))),
    ("no_mut", lambda: _n().decode((0.5, 0.5), 'sphere') is not None),
    ("solid", lambda: isinstance(_n().solid_angle_error('oct'), float)),
    ("decode_type", lambda: isinstance(_n().decode((0.5, 0.5), 'oct'), tuple)),
    ("solid_range", lambda: _n().solid_angle_error('sphere') >= 0.0),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
