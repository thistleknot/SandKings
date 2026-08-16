"""Acceptance tests for the saga repetition fix (SPEC_SAGA_HARNESS companion, no formal spec section
yet — see the "improving the saga" design discussion). Covers the pure, non-Ollama-dependent logic:

- `saga_graph._digest`: diff-aware per-house digest (unchanged houses render tersely, not the full
  bullet, so the chronicler doesn't get fed the same facts twice in a row).
- `saga_graph._vary`: deterministic-but-varied phrase selection (the "word-mapped signals" fix — two
  houses/ages in the same qualitative bin no longer always render the identical substring).
- `saga_cast.narrate`: the fallback path's new `prev_saga` continuity parameter actually reaches the
  constructed prompt (mocked HTTP call — no live Ollama needed, matching the module's own
  fail-soft-on-any-HTTP-error contract).
"""
import json
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import saga_cast          # noqa: E402
import saga_graph         # noqa: E402


def _house(hid, house, at_war=False, war_target=None, techs=None, drive=None, food_word=None, mood=None,
           label="steady"):
    """A minimal houses[]-entry + standings-entry pair, matching what `_gather`/`Standings.update` would
    produce, without needing a live sim."""
    return {
        "id": hid, "house": house, "at_war": at_war, "war_target": war_target,
        "techs": techs or [], "territory": 0, "wealth": 0, "units": 0, "food": 0,
        "will": ({"drive": drive, "food_word": food_word} if (drive or food_word) else None),
        "mood": ({"mood": mood} if mood else None),
    }, label


def _state(houses_and_labels, cur=None, prev_digest_bits=None, standings_step=0):
    houses = [h for h, _ in houses_and_labels]
    standings = {h["id"]: {"label": lbl, "rank": i} for i, (h, lbl) in enumerate(houses_and_labels)}
    return {
        "houses": houses,
        "standings": standings,
        "cur": cur or {"colonies": [{"id": h["id"], "house": h["house"]} for h in houses],
                       "step": standings_step},
        "prev_digest_bits": prev_digest_bits or {},
    }


def test_digest_unchanged_house_renders_terse_not_full():
    """A house whose bits are byte-identical to last age's renders the SHORT 'unchanged' form; a house
    with ANY changed bit renders the full bullet. Battery: vary WHICH bit changes across 3 cases, not
    one instance."""
    h1, lbl1 = _house(0, "House-A", at_war=True, war_target=1, drive="aggression", food_word="fed",
                       mood="rally", label="steady")
    h2, lbl2 = _house(1, "House-B", drive="forage", food_word="lean", mood="forage", label="steady")
    state = _state([(h1, lbl1), (h2, lbl2)])
    text, bits = saga_graph._digest(state)
    # first call: no prev_digest_bits at all -> everything renders full
    assert "unchanged" not in text
    assert bits[0] == ("steady", 1, "aggression", "fed", "only spears", "rally")

    # second call: identical state, bits now supplied as prev -> both houses unchanged
    state2 = _state([(h1, lbl1), (h2, lbl2)], prev_digest_bits=bits, standings_step=100)
    text2, bits2 = saga_graph._digest(state2)
    assert "unchanged" in text2
    assert text2.count("unchanged") == 2
    assert bits2 == bits

    # third call: House-A's food_word changes (starving now) -> A renders full, B stays terse
    h1c, lbl1c = _house(0, "House-A", at_war=True, war_target=1, drive="aggression", food_word="starving",
                        mood="rally", label="steady")
    state3 = _state([(h1c, lbl1c), (h2, lbl2)], prev_digest_bits=bits2, standings_step=200)
    text3, bits3 = saga_graph._digest(state3)
    lines = text3.splitlines()
    a_line = next(l for l in lines if l.startswith("- House-A:"))
    b_line = next(l for l in lines if l.startswith("- House-B:"))
    assert "unchanged" not in a_line, "House-A's food_word changed -> full line expected"
    assert "unchanged" in b_line, "House-B is genuinely unchanged -> terse line expected"


def test_digest_unchanged_house_still_shows_war_state():
    """The terse 'unchanged' line still carries war/peace -- the one fact judged likely to still matter
    even when nothing else moved."""
    h, lbl = _house(0, "House-C", at_war=True, war_target=5, label="steady")
    cur = {"colonies": [{"id": 0, "house": "House-C"}, {"id": 5, "house": "House-Rival"}], "step": 0}
    state = _state([(h, lbl)], cur=cur)
    _text, bits = saga_graph._digest(state)
    state2 = _state([(h, lbl)], cur=cur, prev_digest_bits=bits, standings_step=50)
    text2, _bits2 = saga_graph._digest(state2)
    assert "at war with House-Rival" in text2


def test_vary_is_deterministic_per_seed_and_not_a_no_op():
    """Same seed -> same phrase every time (reproducible, no hidden randomness leak). Across a spread of
    seeds, MORE than one distinct phrase actually gets used (proves it's not silently collapsing back to
    a single fixed string)."""
    pool = ("alpha", "beta", "gamma")
    first = saga_graph._vary(pool, 7, 100, "drive")
    again = saga_graph._vary(pool, 7, 100, "drive")
    assert first == again, "same seed must reproduce the same choice"
    seen = {saga_graph._vary(pool, hid, age, "drive") for hid in range(20) for age in (100, 200, 300)}
    assert len(seen) > 1, "a spread of seeds must actually exercise more than one pool entry"
    assert seen <= set(pool)


def test_vary_single_item_pool_is_a_passthrough():
    assert saga_graph._vary(("only",), 1, 2, "x") == "only"


def test_scrub_strips_filler_clauses_and_metaphorical():
    """Follow-up (2026-07-26, user report): the chronicler wrote 'launch a direct march against the
    fallen hive without hesitation or metaphorical delay' -- empty hedge-negation filler narrating its
    OWN prose choices, not an event. _scrub must strip the whole clause, leave the real sentence intact,
    and the literal word 'metaphorical' must never survive on its own either."""
    raw = ("Daid-Drais seized this chaos to launch a direct march against the fallen hive without "
           "hesitation or metaphorical delay. Dom-Mus accepted tribute from Geish-Gal.")
    out = saga_graph._scrub(raw)
    assert "without hesitation" not in out
    assert "metaphorical" not in out
    assert "Daid-Drais seized this chaos to launch a direct march against the fallen hive." in out
    assert "Dom-Mus accepted tribute from Geish-Gal." in out

    # a bare 'without further ado' variant must also go
    out2 = saga_graph._scrub("The swarm marched without further ado. It found no food.")
    assert "without further ado" not in out2
    assert "The swarm marched." in out2


def test_saga_cast_narrate_scrubs_filler_clause():
    """The fallback path (saga_cast.narrate) had NO purple-prose/filler scrub at all before this fix --
    verify its own _FILLER_CLAUSE_RE actually strips the reported phrase from a mocked Ollama response."""
    import json as _json
    from unittest.mock import MagicMock, patch as _patch

    def fake_urlopen(req, timeout=None):
        m = MagicMock()
        m.__enter__.return_value.read.return_value = _json.dumps(
            {"response": "The march begins without hesitation or metaphorical delay. War follows."}).encode()
        m.__exit__.return_value = False
        return m

    patcher = _patch("saga_cast.urllib.request.urlopen", side_effect=fake_urlopen)
    patcher.start()
    try:
        prev = {"step": 0, "year": 0, "season": "Dust", "colonies": []}
        cur = {"step": 10, "year": 0, "season": "Dust", "colonies": [], "weather": []}
        text = saga_cast.narrate("127.0.0.1:11434", "qwen3.5-oc:4b", prev, cur, events=[])
        assert "without hesitation" not in text
        assert "metaphorical" not in text
        assert "War follows." in text
    finally:
        patcher.stop()


def test_digest_two_houses_same_bin_do_not_always_get_identical_full_line():
    """Two DIFFERENT houses in the exact same qualitative bin (this was the second root cause: fixed
    'word-mapped signals' meant identical bins always rendered identical substrings) must, across a
    handful of ages, produce at least one differing rendering -- proving the fixed-string mapping was
    actually replaced, not just relabeled."""
    variants = set()
    for step in range(8):
        h1, lbl1 = _house(0, "House-X", drive="aggression", food_word="fed", mood="rally", label="rising")
        h2, lbl2 = _house(1, "House-Y", drive="aggression", food_word="fed", mood="rally", label="rising")
        cur = {"colonies": [{"id": 0, "house": "House-X"}, {"id": 1, "house": "House-Y"}], "step": step}
        state = _state([(h1, lbl1), (h2, lbl2)], cur=cur)
        text, _bits = saga_graph._digest(state)
        lines = text.splitlines()
        x_body = next(l for l in lines if l.startswith("- House-X:")).split(":", 1)[1]
        y_body = next(l for l in lines if l.startswith("- House-Y:")).split(":", 1)[1]
        variants.add(x_body)
        variants.add(y_body)
    assert len(variants) > 1, "identical bins across houses/ages must not always render one fixed phrase"


def _capture_ollama_prompt(monkeypatch_target):
    """Patches urllib.request.urlopen to capture the request body's 'prompt' field, matching the
    fail-soft contract (no live Ollama needed; a mocked 200 response is enough)."""
    captured = {}

    def fake_urlopen(req, timeout=None):
        captured["body"] = json.loads(req.data)
        m = MagicMock()
        m.__enter__.return_value.read.return_value = json.dumps({"response": "a fine age indeed."}).encode()
        m.__exit__.return_value = False
        return m

    patcher = patch(f"{monkeypatch_target}.urllib.request.urlopen", side_effect=fake_urlopen)
    patcher.start()
    return captured, patcher


def test_narrate_fallback_includes_continuity_block_when_prev_saga_given():
    captured, patcher = _capture_ollama_prompt("saga_cast")
    try:
        prev = {"step": 0, "year": 0, "season": "Dust", "colonies": []}
        cur = {"step": 10, "year": 0, "season": "Dust", "colonies": [], "weather": []}
        saga_cast.narrate("127.0.0.1:11434", "qwen3.5-oc:4b", prev, cur, events=[],
                          prev_saga="House-Z burned the granary of House-W.")
        prompt = captured["body"]["prompt"]
        assert "PREVIOUS AGE" in prompt
        assert "do NOT restate it" in prompt
        assert "House-Z burned the granary of House-W." in prompt
    finally:
        patcher.stop()


def test_narrate_fallback_omits_continuity_block_when_no_prev_saga():
    captured, patcher = _capture_ollama_prompt("saga_cast")
    try:
        prev = {"step": 0, "year": 0, "season": "Dust", "colonies": []}
        cur = {"step": 10, "year": 0, "season": "Dust", "colonies": [], "weather": []}
        saga_cast.narrate("127.0.0.1:11434", "qwen3.5-oc:4b", prev, cur, events=[])
        prompt = captured["body"]["prompt"]
        assert "PREVIOUS AGE" not in prompt
    finally:
        patcher.stop()


if __name__ == "__main__":
    test_digest_unchanged_house_renders_terse_not_full()
    test_digest_unchanged_house_still_shows_war_state()
    test_vary_is_deterministic_per_seed_and_not_a_no_op()
    test_vary_single_item_pool_is_a_passthrough()
    test_digest_two_houses_same_bin_do_not_always_get_identical_full_line()
    test_narrate_fallback_includes_continuity_block_when_prev_saga_given()
    test_narrate_fallback_omits_continuity_block_when_no_prev_saga()
    test_scrub_strips_filler_clauses_and_metaphorical()
    test_saga_cast_narrate_scrubs_filler_clause()
    print("test_saga_graph: all passed")
