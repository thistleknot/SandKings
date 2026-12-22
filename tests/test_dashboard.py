"""Acceptance tests for SPEC_DASHBOARD.md (DB1-DB8).

Uses FastAPI's TestClient (in-process, no real socket). Failure modes
covered: GET mutating the sim, the frame renderer needing pygame,
keeper endpoints not disarming auto, speak crashing on empty colonies,
missing CSP header, and any code-exec/network import sneaking in.
"""

import ast
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

from dashboard import (
    GARAGE_SPECIES, TerrariumRunner, build_state, create_app,
    render_frame_png,
)
from sandkings import SandKingsSimulation


def make_sim(seed: int = 12) -> SandKingsSimulation:
    random.seed(seed)
    np.random.seed(seed)
    sim = SandKingsSimulation(width=48, height=36, depth=12, num_colonies=3)
    sim.harsh = True
    return sim


def client_for(sim):
    from fastapi.testclient import TestClient
    runner = TerrariumRunner(sim, sps=6.0)  # not started: no background steps
    return TestClient(create_app(runner)), runner


def test_build_state_is_pure_and_shaped():
    sim = make_sim()
    before = sim.step_count
    state = build_state(sim)
    assert sim.step_count == before, "reading state must not step the sim"
    # DB3: must be JSON-serializable AFTER stepping (numpy scalars creep in)
    import json
    for _ in range(120):
        sim.step()
    json.dumps(build_state(sim))  # raises if a numpy scalar leaked through
    assert {"step", "year", "season", "colonies", "saga",
            "keeper", "world"} <= state.keys()
    assert len(state["colonies"]) == 3
    col = state["colonies"][0]
    assert {"house", "attitude", "pop", "food",
            "breached", "utterance"} <= col.keys()
    assert col["attitude"] in ("none", "reverent", "wrathful")


def test_frame_png_renders_without_pygame():
    # A fresh interpreter: other test modules may already have imported pygame here.
    code = (
        "import sys, test_dashboard as t\n"
        "png = t.render_frame_png(t.make_sim(), scale=320)\n"
        "assert 'pygame' not in sys.modules, 'dashboard must import pygame-free'\n"
        "assert png[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]), 'a valid PNG signature'\n"
        "assert len(png) > 100\n"
    )
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True,
                          cwd=os.path.dirname(os.path.abspath(__file__)))
    assert done.returncode == 0, done.stderr


def test_state_endpoint_and_csp_header():
    sim = make_sim()
    for _ in range(120):  # advance so numpy scalars would surface
        sim.step()
    client, _ = client_for(sim)
    r = client.get("/api/state")
    assert r.status_code == 200 and "colonies" in r.json()
    assert "default-src 'self'" in r.headers.get("content-security-policy", "")
    assert client.get("/").status_code == 200  # the console page
    assert client.get("/api/frame.png").headers["content-type"] == "image/png"


def test_keeper_food_mutates_and_disarms_auto():
    sim = make_sim()
    client, runner = client_for(sim)
    assert getattr(sim, "keeper_auto", True) is True
    r = client.post("/api/keeper/food", json={"x": 20, "y": 18})
    assert r.status_code == 200
    assert sim.keeper_auto is False, "the human took the wand"
    assert sim.keeper_manna, "manna was placed"


def test_keeper_release_validates_species():
    sim = make_sim()
    client, _ = client_for(sim)
    for sp in GARAGE_SPECIES:
        n = len(getattr(sim, "fauna", []) or [])
        assert client.post("/api/keeper/release", json={"species": sp}).status_code == 200
        assert len(sim.fauna) > n
    assert client.post("/api/keeper/release",
                       json={"species": "dragon"}).status_code == 400


def test_keeper_drought_gift_cat():
    sim = make_sim()
    client, _ = client_for(sim)
    client.post("/api/keeper/drought", json={"on": True})
    assert sim.drought and sim.dole_factor() == 0.0
    sim.step_count = 1700  # W4 (K9a): abacus unlocks at year 1
    client.post("/api/keeper/gift")
    assert sim.gifts_given == ["abacus"]  # TE3: abacus is the first rung
    client.post("/api/keeper/cat")
    assert any(b.species == "cat" for b in sim.fauna)


def test_speak_is_404_safe_and_gated():
    sim = make_sim()
    client, _ = client_for(sim)
    # a colony with no units: safe no-op, not a crash
    sim.colonies[0].units.clear()
    r = client.post("/api/keeper/speak", json={"colony_id": sim.colonies[0].colony_id})
    assert r.status_code == 200 and r.json()["heard"] is False
    # an unknown colony id: also safe
    assert client.post("/api/keeper/speak", json={"colony_id": 999}).status_code == 200


def test_control_pacing():
    client, runner = client_for(make_sim())
    client.post("/api/control", json={"paused": True, "sps": 20})
    assert runner.paused is True and runner.sps == 20.0


def test_glyph_mirror_endpoint_and_toggle():
    """U8: /api/glyph.png is 204 until the desktop window posts a snapshot;
    the control toggle flips runner.mirror; a set snapshot serves as PNG."""
    client, runner = client_for(make_sim())
    assert client.get("/api/glyph.png").status_code == 204, "empty until mirrored"
    assert runner.mirror is False, "mirror off by default"
    body = client.post("/api/control", json={"mirror": True}).json()
    assert body["mirror"] is True and runner.mirror is True
    runner.glyph_png = b"\x89PNG\r\n\x1a\nfake-frame"
    resp = client.get("/api/glyph.png")
    assert resp.status_code == 200 and resp.headers["content-type"] == "image/png"
    assert client.post("/api/control", json={"mirror": False}).json()["mirror"] is False


def test_no_dangerous_imports():
    """DB1/DB8: the dashboard never reaches the shell or the network."""
    path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "sim", "dashboard.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    banned = {"subprocess", "socket", "requests", "urllib", "os.system"}
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("eval", "exec", "compile"), \
                "no code execution in the dashboard"
    assert not (banned & imported), f"banned imports: {banned & imported}"


def test_build_state_exposes_breakout_telemetry():
    """BRK-B2: build_state includes terminal_uses, breach_proximity, breach_phase."""
    sim = make_sim()
    colony = sim.colonies[0]
    state = build_state(sim)
    col_state = state["colonies"][0]

    # Check presence and types
    assert "terminal_uses" in col_state
    assert "breach_proximity" in col_state
    assert "breach_phase" in col_state

    # Check types and ranges
    assert isinstance(col_state["terminal_uses"], int)
    assert isinstance(col_state["breach_proximity"], float)
    assert isinstance(col_state["breach_phase"], str)

    # Precondition: no pi controllers, so should be nopi phase
    assert col_state["terminal_uses"] == 0
    assert 0.0 <= col_state["breach_proximity"] <= 1.0
    assert col_state["breach_phase"] in ("nopi", "unlocking", "mastering", "breached")


def test_keeper_opendoor_endpoint_breaches():
    """BRK-C3: POST /api/keeper/opendoor with colony_id breaches the colony."""
    sim = make_sim()
    client, _ = client_for(sim)

    colony = sim.colonies[0]
    assert not getattr(colony, 'breached', False)

    # Call the endpoint
    r = client.post("/api/keeper/opendoor", json={"colony_id": colony.colony_id})
    assert r.status_code == 200

    # Check the returned state shows the colony breached
    state = r.json()
    col_state = state["colonies"][0]
    assert col_state["breached"] is True
    assert col_state["breach_phase"] == "breached"


def test_economy_toggle_on_off_roundtrip():
    """EC1: POST /api/keeper/economy {on: true|false} round-trip."""
    import sandkings
    # Snapshot the initial state (sanity check: should be OFF by default)
    initial_bargain = sandkings.BARGAIN_ENABLED
    initial_wage = sandkings.WAGE_ENABLED
    initial_capture = sandkings.CAPTURE_CHANCE

    try:
        sim = make_sim()
        client, runner = client_for(sim)

        # Turn ON
        r = client.post("/api/keeper/economy", json={"on": True})
        assert r.status_code == 200
        state = r.json()
        assert state["economy_on"] is True
        assert runner.sim.bargain_enabled is True
        assert sandkings.BARGAIN_ENABLED is True
        assert sandkings.WAGE_ENABLED is True
        assert sandkings.CAPTURE_CHANCE == sandkings.BARGAIN_CAPTURE_CHANCE

        # Turn OFF
        r = client.post("/api/keeper/economy", json={"on": False})
        assert r.status_code == 200
        state = r.json()
        assert state["economy_on"] is False
        assert runner.sim.bargain_enabled is False
        assert sandkings.BARGAIN_ENABLED is False
        assert sandkings.WAGE_ENABLED is False
        assert sandkings.CAPTURE_CHANCE == 0.0
    finally:
        # Restore the original state
        sandkings.BARGAIN_ENABLED = initial_bargain
        sandkings.WAGE_ENABLED = initial_wage
        sandkings.CAPTURE_CHANCE = initial_capture


def test_economy_toggle_idempotent():
    """EC2: POST /api/keeper/economy {on: true} twice converges (no flip)."""
    import sandkings
    initial_bargain = sandkings.BARGAIN_ENABLED
    initial_wage = sandkings.WAGE_ENABLED
    initial_capture = sandkings.CAPTURE_CHANCE

    try:
        sim = make_sim()
        client, _ = client_for(sim)

        # Turn ON twice
        r1 = client.post("/api/keeper/economy", json={"on": True})
        assert r1.status_code == 200
        state1 = r1.json()
        assert state1["economy_on"] is True

        r2 = client.post("/api/keeper/economy", json={"on": True})
        assert r2.status_code == 200
        state2 = r2.json()
        assert state2["economy_on"] is True, "idempotent set converges, not flips"
    finally:
        sandkings.BARGAIN_ENABLED = initial_bargain
        sandkings.WAGE_ENABLED = initial_wage
        sandkings.CAPTURE_CHANCE = initial_capture


def test_economy_toggle_state_hygiene():
    """EC3 (MANDATORY): state hygiene — snapshot and restore module globals."""
    import sandkings
    # Snapshot all four module-global state variables
    initial_bargain = sandkings.BARGAIN_ENABLED
    initial_wage = sandkings.WAGE_ENABLED
    initial_capture = sandkings.CAPTURE_CHANCE

    try:
        sim = make_sim()
        client, runner = client_for(sim)
        initial_sim_flag = getattr(runner.sim, 'bargain_enabled', False)

        # Mutate the state (turn economy ON)
        r = client.post("/api/keeper/economy", json={"on": True})
        assert r.status_code == 200

        # Verify it's ON
        assert sandkings.BARGAIN_ENABLED is True
        assert sandkings.WAGE_ENABLED is True

        # Turn it back OFF
        r = client.post("/api/keeper/economy", json={"on": False})
        assert r.status_code == 200

        # Verify the OFF triple is restored by VALUE (not by deletion)
        assert sandkings.BARGAIN_ENABLED is False
        assert sandkings.WAGE_ENABLED is False
        assert sandkings.CAPTURE_CHANCE == 0.0
    finally:
        # RESTORE: the mandatory finally that protects the battery
        sandkings.BARGAIN_ENABLED = initial_bargain
        sandkings.WAGE_ENABLED = initial_wage
        sandkings.CAPTURE_CHANCE = initial_capture


def test_keeper_gift_with_kind_parameter():
    """Test POST /api/keeper/gift?kind=abacus at a year >= 1."""
    sim = make_sim()
    # W4 (K9a): abacus unlocks at sim.year() >= 1, i.e. step_count >= YEAR_LENGTH
    # (1600). build_state's "year" is 1-based display; the gate uses 0-based sim.year().
    sim.step_count = 1700  # sim.year() == 1

    client, _ = client_for(sim)
    state = build_state(sim)
    assert state["year"] >= 2  # display year 2 == sim.year() 1

    # Call the gift endpoint with kind=abacus
    r = client.post("/api/keeper/gift", params={"kind": "abacus"})
    assert r.status_code == 200
    result_state = r.json()

    # Verify the endpoint succeeded and gifts_given includes abacus
    assert "abacus" in result_state["keeper"]["gifts_given"]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("all dashboard tests passed")
