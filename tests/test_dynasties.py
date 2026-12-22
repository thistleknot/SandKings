"""Acceptance tests for SPEC_DYNASTIES.md (D1-D7).

Failure modes covered: nameless colonies from old checkpoints, chronicle
unbounded growth, epithets judged on another reign's rows, kin fratricide
in target selection, grudges forgotten at respawn, saga misattribution
after a slot changes hands.
"""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))

import numpy as np

from chronicle import (
    FOUNDER_EPITHET, ROW_CAP, derive_epithet, house_label, make_house_name,
    prune, saga_rows, salience_of,
)
from sandkings import SandKingsSimulation, VoxelType


def make_sim(seed: int = 55) -> SandKingsSimulation:
    random.seed(seed)
    np.random.seed(seed)
    sim = SandKingsSimulation(width=48, height=36, depth=12, num_colonies=3)
    sim.harsh = True
    return sim


def test_founding_houses_named_and_labeled():
    sim = make_sim()
    names = {sim._house_name(c) for c in sim.colonies}
    assert len(names) == 3, "three distinct founding houses"
    assert all("-" in n for n in names), "two-part grammar"
    c = sim.colonies[0]
    assert house_label(c.house, 1) == c.house, "gen 1 shows no numeral"
    assert house_label(c.house, 2).endswith(" II")
    assert "Oath" in house_label(c.house, 1, "the Oath-Broken")


def test_chronicle_captures_and_substitutes_houses():
    sim = make_sim()
    house = sim._house_name(sim.colonies[1])
    sim._log_event("Colony 1 declares war on Colony 0!")
    step, text, sal = sim._chronicle()[-1]
    assert f"House {house}" in text, "write-time substitution"
    assert sal == 7, "war declarations are salient"
    assert salience_of("Colony 0 has fallen!") == 10
    assert salience_of("some minor thing") == 1


def test_chronicle_prunes_low_salience_first():
    rows = [(i, "Keeper scatter", 1) for i in range(ROW_CAP + 100)]
    rows += [(9999, "Colony 1 has fallen!", 10)]
    kept = prune(rows)
    assert len(kept) <= ROW_CAP
    assert (9999, "Colony 1 has fallen!", 10) in kept, "history keeps deaths"


def test_epithet_judges_only_this_reign():
    rows = [(10, "House Vex betrays House Kar!", 9),         # previous reign
            (500, "House Vex reaps its first harvest", 5),
            (600, "House Vex reaps its first harvest", 5)]
    assert derive_epithet(rows, "Vex", founded_step=100) == "the Farmer-King"
    assert derive_epithet(rows, "Vex", founded_step=0) == "the Oath-Broken", \
        "one betrayal brands harder than two harvests"
    assert derive_epithet(rows, "Kar", founded_step=700) == FOUNDER_EPITHET


def test_succession_earns_epithet_and_cadet_inherits():
    sim = make_sim()
    victim = sim.colonies[1]
    house = sim._house_name(victim)
    sim._log_event(f"Colony {victim.colony_id} declares war on Colony 0!")
    victim.maw.alive = False
    sim._check_maw_deaths()
    assert sim._house_epithets()[house] == "the Warlord"
    assert any("will be remembered" in m for _, m in sim.events)
    sim._respawn_colony(victim.colony_id)
    cadet = sim.colonies[1]
    parent_bases = {c.house for c in sim.colonies
                    if c.colony_id != victim.colony_id}
    # cadet inherits the parent's BASE dynasty (kin) ...
    assert cadet.house in parent_bases, "cadet of a living house (same base dynasty)"
    # ... but its display disambiguates via the generation numeral (no
    # "House X trades with House X"): its rendered name is NOT a bare parent name.
    assert sim._house_name(cadet) not in {c.house for c in sim.colonies
                                          if c.colony_id != victim.colony_id}
    assert sim._house_name(cadet).endswith(" II")
    assert cadet.generation >= 2
    assert cadet.founded_step == sim.step_count


def test_kin_never_targeted_and_feud_flares():
    sim = make_sim()
    a, b, c = sim.colonies
    # make b kin to a; c the ancient betrayer of a's house
    b.house, b.generation = sim._house_name(a), 2
    sim._house_grudges()[(sim._house_name(a), sim._house_name(c))] = 0
    for col in sim.colonies:
        col.maw.food_stored = 500
    random.seed(3)
    target = sim._select_war_target(a)
    assert target == c.colony_id, "kin spared; the feud directs the spear"
    assert any("blood feud" in m for _, m in sim.events)


def test_saga_builder_reads_history():
    sim = make_sim()
    sim._log_event("Colony 0 declares war on Colony 1!")
    sim._log_event("Colony 1 has fallen!")
    from live_view import build_saga_entries
    lines = [t for t, _c in build_saga_entries(sim)]
    assert any("SAGA" in ln for ln in lines)
    assert any("has fallen" in ln for ln in lines)
    assert any("House" in ln for ln in lines), "history speaks in houses"


def test_dynasty_state_pickles_and_old_checkpoints_guarded():
    import pickle
    sim = make_sim()
    sim._log_event("Colony 0 strikes copper!")
    for _ in range(20):
        sim.step()
    # simulate a pre-dynasty checkpoint: strip the new state
    for c in sim.colonies:
        c.house = ""
    del sim.chronicle
    revived = pickle.loads(pickle.dumps(sim))
    revived.step()
    assert revived._house_name(revived.colonies[0]), "lazily re-founded"
    assert isinstance(revived._chronicle(), list)


def _tribute_sim(food=600.0):
    """Gate on; giver (loyalty 1.0 so the choice always sends) with a worker and a rich recipient."""
    import sandkings
    from sandkings import SandKing, UnitType
    sandkings.COLONY_KNOWLEDGE_ENABLED = True
    sim = make_sim()
    for c in sim.colonies:
        c.units.clear()
    giver, recipient = sim.colonies[0], sim.colonies[1]
    giver.maw.food_stored = food
    giver.genome.loyalty = 1.0
    mx, my, mz = giver.maw.position
    worker = SandKing(giver.colony_id, (mx + 1, my, mz), UnitType.WORKER)
    giver.units.append(worker)
    return sim, giver, recipient, worker


def _gate_off():
    import sandkings
    sandkings.COLONY_KNOWLEDGE_ENABLED = False


def _run_until_resolved(sim, worker):
    for _ in range(600):
        sim._resolve_diplomacy()
        if worker.gift_to < 0:
            break
    assert worker.gift_to < 0


def test_gift_decision_accepted_links_exact_debit_and_trust_delta():
    try:
        sim, giver, recipient, worker = _tribute_sim()
        house_at_creation = sim._label_of(giver)
        assert sim._dispatch_gift(giver, recipient.colony_id)
        (rec,) = sim._decisions()['records']
        assert rec['outcome'] is None and rec['delivered'] is None, "pending until observed"
        assert rec['sender'] == (giver.colony_id, giver.founded_step)
        assert rec['recipient'] == (recipient.colony_id, recipient.founded_step)
        assert rec['food'] == 600.0 and rec['debit'] == 60.0 and giver.maw.food_stored == 540.0
        giver.house = "Changed-After"                         # labels were captured at decision time
        rx, ry, rz = recipient.maw.position
        worker.position = (rx + 1, ry, rz)
        before = sim._diplomacy().trust(recipient.colony_id, giver.colony_id)
        _run_until_resolved(sim, worker)
        assert rec['outcome'] == 'accepted' and rec['delivered'] == 60.0
        assert rec['trust_delta'] == sim._diplomacy().trust(recipient.colony_id, giver.colony_id) - before == 12.0
        assert rec['trust_edge'] == 'recipient->sender'
        assert rec['sender_house'] == house_at_creation
        assert not sim._decisions()['pending']
    finally:
        _gate_off()


def test_gift_decision_refused_records_actual_trust_change_and_no_delivery():
    try:
        sim, giver, recipient, worker = _tribute_sim()
        assert sim._dispatch_gift(giver, recipient.colony_id)
        sim._diplomacy().war_target[recipient.colony_id] = giver.colony_id
        rx, ry, rz = recipient.maw.position
        worker.position = (rx + 1, ry, rz)
        rec_food = recipient.maw.food_stored
        _run_until_resolved(sim, worker)
        (rec,) = sim._decisions()['records']
        assert rec['outcome'] == 'refused' and rec['delivered'] == 0.0 and rec['trust_delta'] == -25.0
        assert rec['trust_edge'] == 'sender->recipient' and recipient.maw.food_stored == rec_food
    finally:
        _gate_off()


def test_gift_decision_lost_when_envoy_vanishes_marks_once_with_unavailable_delta():
    try:
        sim, giver, recipient, worker = _tribute_sim()
        assert sim._dispatch_gift(giver, recipient.colony_id)
        giver.units.remove(worker)                            # killed or converted: no longer ours
        sim._resolve_diplomacy()
        (rec,) = sim._decisions()['records']
        assert rec['outcome'] == 'lost' and rec['delivered'] is None and rec['trust_delta'] is None
        closed = rec['closed_step']
        sim.step_count += 5
        assert sim._close_gift_decision(rec['id'], 'accepted', 60.0, 12.0) is False, "terminal: never twice"
        sim._resolve_diplomacy()
        assert rec['outcome'] == 'lost' and rec['closed_step'] == closed
    finally:
        _gate_off()


def test_gift_decision_lost_on_slot_reuse_cancels_the_envoy():
    try:
        sim, giver, recipient, worker = _tribute_sim()
        assert sim._dispatch_gift(giver, recipient.colony_id)
        recipient.founded_step += 777                          # same slot, different founding identity
        sim._resolve_diplomacy()
        (rec,) = sim._decisions()['records']
        assert rec['outcome'] == 'lost' and worker.gift_to == -1 and worker.gift_amount == 0.0
    finally:
        _gate_off()


def test_gift_decision_lost_when_recipient_slot_deactivated():
    try:
        sim, giver, recipient, worker = _tribute_sim()
        assert sim._dispatch_gift(giver, recipient.colony_id)
        sim._deactivate_slot(recipient.colony_id)
        (rec,) = sim._decisions()['records']
        assert rec['outcome'] == 'lost' and not sim._decisions()['pending']
    finally:
        _gate_off()


def test_gift_decision_history_is_bounded_oldest_first_and_pickles():
    import pickle
    try:
        sim, giver, recipient, worker = _tribute_sim()
        choice = sim._gift_choice(giver, recipient.colony_id,
                                  sim._diplomacy().rel(giver.colony_id, recipient.colony_id), 60.0)
        choice['action'] = 'send'
        ids = [sim._record_gift_decision(choice, envoy=worker, debit=60.0) for _ in range(ROW_CAP + 25)]
        records = sim._decisions()['records']
        assert len(records) == ROW_CAP == 800
        assert records[0]['id'] == ids[25] and records[-1]['id'] == ids[-1], "oldest 25 evicted"
        assert sorted(sim._decisions()['pending']) == [r['id'] for r in records], "no evicted id left pending"
        clone = pickle.loads(pickle.dumps(sim))
        assert len(clone._decisions()['records']) == 800
        del clone._colony_decisions                           # an old save carries none
        assert clone._decisions()['records'] == []
    finally:
        _gate_off()


def _every_status_sim():
    """One decision per status: declined, pending, accepted, refused, lost (real record + close paths)."""
    sim, giver, recipient, worker = _tribute_sim()
    rel = sim._diplomacy().rel(giver.colony_id, recipient.colony_id)
    base = sim._gift_choice(giver, recipient.colony_id, rel, 60.0)
    sim.step_count = 130
    declined = dict(base, action='decline', amount=20.0)
    sim._record_gift_decision(declined)
    ids = {}
    for status in ('pending', 'accepted', 'refused', 'lost'):
        ids[status] = sim._record_gift_decision(dict(base, action='send'), envoy=worker, debit=60.0)
    sim._close_gift_decision(ids['accepted'], 'accepted', 60.0, 12.0, 'recipient->sender')
    sim._close_gift_decision(ids['refused'], 'refused', 0.0, -25.0, 'sender->recipient')
    sim._close_gift_decision(ids['lost'], 'lost')
    return sim


def test_saga_screen_shows_every_outcome_status_with_context():
    from live_view import build_saga_entries
    try:
        sim = _every_status_sim()
        lines = [t for t, _c in build_saga_entries(sim)]
        text = "\n".join(lines)
        assert "-- Tributes weighed --" in text
        for verdict in ("tribute withheld, 0 spent", "sent 60 food, outcome unavailable",
                        "sent 60 food, accepted", "sent 60 food, refused", "sent 60 food, lost in transit"):
            assert verdict in text, verdict
        assert "result: delivered 60, trust +12.0 (recipient->sender)" in text
        assert "result: nothing delivered, trust -25.0 (sender->recipient)" in text
        assert "result: not delivered; trust change unavailable" in text
        assert "result: unavailable, no outcome observed yet" in text
        assert "given: food 600, loyalty 1.00, trust +0, benefit 1.000, cost 0.000" in text
        assert all(len(ln) <= 76 for ln in lines), "no line needs truncation to keep the verdict"
    finally:
        _gate_off()


def test_saga_screen_caps_records_but_export_keeps_every_record(tmp_path=None):
    import tempfile
    from chronicle import describe_decision, write_saga
    from live_view import SAGA_DECISION_LIMIT, build_saga_entries
    try:
        sim = _every_status_sim()
        worker = sim.colonies[0].units[0]
        base = sim._decisions()['records'][1]
        for _ in range(10):
            sim._record_gift_decision(dict(base, action='send'), envoy=worker, debit=60.0)
        total = len(sim._decisions()['records'])
        shown = [t for t, _c in build_saga_entries(sim) if "sent 60 food" in t or "withheld" in t]
        assert len(shown) == SAGA_DECISION_LIMIT < total
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "saga.txt")
            write_saga(sim, path)
            text = open(path, encoding="utf-8").read()
        assert "The tributes weighed, and what came of each:" in text
        assert text.count("given: food") == total, "the book keeps what the screen elides"
        head, context, result = describe_decision(sim._decisions()['records'][2])
        assert head in text and context in text and result in text
        assert sim._decisions()['records'][1]['sender_house'] in head
    finally:
        _gate_off()


def test_saga_without_decisions_is_unchanged_for_old_saves():
    import tempfile
    from chronicle import write_saga
    from live_view import build_saga_entries
    sim = make_sim()
    sim._log_event("Colony 1 has fallen!")
    assert not hasattr(sim, '_colony_decisions')
    lines = [t for t, _c in build_saga_entries(sim)]
    assert not any("Tributes" in ln for ln in lines)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "saga.txt")
        write_saga(sim, path)
        assert "tributes" not in open(path, encoding="utf-8").read().lower()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("all dynasty tests passed")
