"""SPEC_STORY_LOG SL5 — the turn-over-turn standings/momentum tracker. Host-runnable, no Ollama, no sim,
no RNG. Pins rising/falling/steady classification, rank movement, and the DERIVED (MAD) band's response
to distribution spread across ≥3 varied fixtures."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

from standings import Standings, format_standings  # noqa: E402


def _row(cid, house, units, food, terr=0, wealth=0.0, maw=100, alive=True):
    return {"id": cid, "house": house, "alive": alive, "units": units, "food": food,
            "territory": terr, "wealth": wealth, "maw_hp": maw}


def test_first_turn_all_new():
    """No baseline yet -> every house is 'new' with zero rank movement."""
    st = Standings()
    r = st.update([_row(0, "A", 5, 10), _row(1, "B", 3, 8)])
    assert all(v["label"] == "new" for v in r.values()), "first sighting -> new"
    assert all(v["drank"] == 0 for v in r.values()), "no ladder movement on turn one"


def test_rising_falling_steady_separated():
    """A grower labels rising, a collapser falling, a flat house steady — in one clearly-spread field."""
    st = Standings()
    st.update([_row(0, "Grow", 5, 10), _row(1, "Fall", 20, 40), _row(2, "Flat", 12, 24)])
    r = st.update([_row(0, "Grow", 18, 36),   # big jump
                   _row(1, "Fall", 4, 8),     # big drop
                   _row(2, "Flat", 12, 25)])  # ~unchanged
    assert r[0]["label"] == "rising", r
    assert r[1]["label"] == "falling", r
    assert r[2]["label"] == "steady", r


def test_rank_movement_matches_hand_count():
    """drank = prior rank - new rank; a house overtaking another climbs, the overtaken falls."""
    st = Standings()
    r0 = st.update([_row(0, "Top", 30, 60), _row(1, "Low", 5, 10)])
    assert r0[0]["rank"] == 1 and r0[1]["rank"] == 2
    r1 = st.update([_row(0, "Top", 5, 10), _row(1, "Low", 40, 80)])  # Low overtakes Top
    assert r1[1]["rank"] == 1 and r1[0]["rank"] == 2, "Low now leads"
    assert r1[1]["drank"] == 1, "Low climbed one rung"
    assert r1[0]["drank"] == -1, "Top fell one rung"


def test_split_is_relative_to_the_pack():
    """The SAME house making the SAME move is 'falling' when its peers surged past it, but 'rising' when
    its peers stalled — rising/falling is a MEDIAN SPLIT of the field's moves, not an absolute cutoff."""
    # Peers surge harder than X -> X is below the median mover -> falling.
    surging = Standings()
    surging.update([_row(0, "X", 10, 10), _row(1, "P", 10, 10), _row(2, "Q", 10, 10), _row(3, "R", 10, 10)])
    rs = surging.update([_row(0, "X", 16, 16), _row(1, "P", 40, 40),
                         _row(2, "Q", 40, 40), _row(3, "R", 40, 40)])
    # Peers stall, X moves the most -> X is above the median mover -> rising.
    stalled = Standings()
    stalled.update([_row(0, "X", 10, 10), _row(1, "P", 10, 10), _row(2, "Q", 10, 10), _row(3, "R", 10, 10)])
    rt = stalled.update([_row(0, "X", 16, 16), _row(1, "P", 11, 11),
                         _row(2, "Q", 11, 11), _row(3, "R", 11, 11)])
    assert rs[0]["label"] == "falling", f"peers outran X: {rs[0]}"
    assert rt[0]["label"] == "rising", f"X outran its stalled peers: {rt[0]}"


def test_flat_field_all_steady():
    """MAD=0 (everyone moves identically) -> band 0 -> nobody is rising or falling."""
    st = Standings()
    st.update([_row(0, "A", 10, 10), _row(1, "B", 10, 10)])
    r = st.update([_row(0, "A", 15, 15), _row(1, "B", 15, 15)])  # identical +5 each
    assert all(v["label"] == "steady" for v in r.values()), r


def test_format_standings_renders_symbols_and_rank():
    """The prompt table is ranked, carries a movement glyph, and names each house + its key metrics."""
    st = Standings()
    rows0 = [_row(0, "Alpha", 5, 10, terr=3, wealth=2), _row(1, "Beta", 20, 40, terr=9, wealth=8)]
    st.update(rows0)
    rows1 = [_row(0, "Alpha", 25, 50, terr=12, wealth=9), _row(1, "Beta", 3, 6, terr=2, wealth=1)]
    r = st.update(rows1)
    out = format_standings(rows1, r)
    assert "Alpha" in out and "Beta" in out
    assert "#1" in out and "#2" in out, "ranked lines"
    assert any(sym in out for sym in ("▲", "▼", "–")), "carries a momentum glyph"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); print(f"PASS {name}")
    print("all standings tests passed")
