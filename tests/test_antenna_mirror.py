"""Guards SPEC_LONGEVITY_FITNESS L1: tools/mouse_antenna_lift.py mirrors the real antenna constants
(SPEC_SKIRMISH_COMBAT I2) from sandkings.py by hand. If sandkings.py's antenna constants ever change,
the mouse silently isolates a component that no longer matches the game — this test turns that into a
failure instead of a silent measurement drift."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import sandkings as sk
from tools import mouse_antenna_lift as mouse


def test_mirrored_scalars_match():
    assert mouse.SIGNATURE_PEGS == sk.SIGNATURE_PEGS
    assert mouse.ANTENNA_COMB == sk.ANTENNA_COMB
    assert mouse.ANTENNA_LR == sk.ANTENNA_LR
    assert mouse.ANTENNA_T0 == sk.ANTENNA_T0
    assert mouse.ANTENNA_TMIN == sk.ANTENNA_TMIN
    assert mouse.ANTENNA_ANNEAL == sk.ANTENNA_ANNEAL


def test_mirrored_peg_grid_matches():
    assert np.array_equal(mouse._PEGS, sk._ANTENNA_PEGS)


def test_sense_noise_is_a_declared_mouse_only_addition():
    # SENSE_NOISE has no sandkings.py counterpart by design (the game encodes the exact signature; the
    # mouse adds read noise as a deliberately harder setting). This is a recorded contract, not an
    # accident -- if sandkings.py ever grows a same-named constant, the mirror claim above needs revisiting.
    assert not hasattr(sk, "SENSE_NOISE")
    assert mouse.SENSE_NOISE > 0.0


if __name__ == "__main__":
    test_mirrored_scalars_match()
    test_mirrored_peg_grid_matches()
    test_sense_noise_is_a_declared_mouse_only_addition()
    print("test_antenna_mirror: all passed")
