import math

import pytest

import shadowcascade

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

D = [[0.5, 0.5], [0.5, 0.5]]


def _c():
    return shadowcascade.Cascade(0.1, 100.0, 4, 0.1)

CASES = [
    ("count", lambda: len(_c().splits()) == 5),
    ("start", lambda: abs(_c().splits()[0] - 0.1) < 1e-9),
    ("end", lambda: abs(_c().splits()[-1] - 100.0) < 1e-9),
    ("monotone", lambda: all(a < b for a, b in zip(_c().splits(), _c().splits()[1:]))),
    ("to_uv", lambda: len(_c().to_uv(0, (0.0, 0.0, 1.0))) == 2),
    ("roundtrip", lambda: isinstance(_c().from_uv(0, _c().to_uv(0, (0.0, 0.0, 1.0))), tuple)),
    ("visible", lambda: isinstance(_c().visible(D, (0.5, 0.5), 0.9), bool)),
    ("lit", lambda: _c().visible(D, (0.5, 0.5), 0.1) is True),
    ("bad_levels", lambda: _raises(lambda: shadowcascade.Cascade(0.1, 100.0, 0, 0.1))),
    ("bad_range", lambda: _raises(lambda: shadowcascade.Cascade(100.0, 0.1, 4, 0.1))),
    ("bad_level", lambda: _raises(lambda: _c().to_uv(9, (0.0, 0.0, 1.0)))),
    ("type", lambda: isinstance(_c().splits(), list)),
    ("det", lambda: _c().visible(D, (0.5, 0.5), 0.9) == _c().visible(D, (0.5, 0.5), 0.9)),
    ("nan", lambda: _raises(lambda: _c().visible(D, (float('nan'), 0.5), 0.9))),
    ("no_mut", lambda: _c().visible([[0.5]], (0.0, 0.0), 0.4) is not None),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
