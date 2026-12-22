#!/usr/bin/env python
"""Single-process test runner for the Sand Kings battery.

Why this exists: running each tests/test_*.py as its own `python file.py`
re-imports torch (via sandkings -> neural_hive) once PER FILE — ~38 cold torch
imports, minutes of wall-clock. This runner imports the heavy deps ONCE, then
executes every suite in-process.

It handles BOTH test styles in this repo:
  - plain module-level `test_*` functions with an `if __name__ == "__main__"`
    self-runner (most suites), and
  - `unittest.TestCase` classes (e.g. tests/test_wages.py).

Default-neutral hygiene: the feature gates that some suites flip
(CAPTURE_CHANCE, WAGE_ENABLED) are snapshotted at import and RESET before every
suite, so a suite that enables a feature cannot pollute the next one's
byte-identity assertions. The per-process battery remains the stricter final
gate if ever in doubt, but this is sound for iteration and CI.

Usage:  python run_tests.py            # run all suites
        python run_tests.py test_wages # run one suite by stem/substring
Exit code is nonzero if any suite fails.
"""
import importlib.util
import inspect
import io
import os
import random
import sys
import threading
import traceback
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.join(ROOT, "tests")
SIM = os.path.join(ROOT, "sim")
if SIM not in sys.path:
    sys.path.insert(0, SIM)

import sandkings  # torch imported exactly once here (via neural_hive)
import neat        # SPEC_NEAT gate lives in its own module (not a sandkings attr)
import ensemble_embed  # SPEC_ENSEMBLE_EMBED gate likewise lives in its own module
import tongue           # SPEC_VOCAB_EXTEND gate lives here (off ⇒ 42-anchor vocab, byte-identical)
import fol_tongue        # SPEC_FOL_TONGUE gate lives here (off ⇒ bag-of-words Tongue, byte-identical)

# Feature gates suites may flip; reset before each suite for isolation.
_GATE_NAMES = ("CAPTURE_CHANCE", "WAGE_ENABLED", "BARGAIN_ENABLED",
               "HYDRO_SOURCES_ENABLED", "MAW_RL_ENABLED", "GUPPIES_ENABLED",
               "CRICKETS_ENABLED", "SNARES_ENABLED", "FISHING_ENABLED",
               "SHRUBS_ENABLED", "WINTER_BITE_ENABLED", "HOARD_PLANNING_ENABLED",
               "SCARCITY_WAR_ENABLED", "SUZERAIN_ENABLED", "REPRESSION_ENABLED",
               "DIFFUSE_RESISTANCE_ENABLED", "FITNESS_SELECTION_ENABLED",
               "GUPPY_PREDATOR_ENABLED", "DOMESTICATION_ENABLED", "EFFECTS_ENABLED",
               "MADNESS_ENABLED", "POISON_ENABLED", "STIGMERGY_ENABLED",
               "SIEGE_ENGINES_ENABLED", "REVELATION_ENABLED", "PRIESTHOOD_ENABLED",
               "AFFORDANCES_ENABLED", "TONGUE_ENABLED", "BREATH_ENABLED", "JLENS_ENABLED",
               "MITE_STORM_ENABLED", "MITE_HERBAL_ENABLED", "COMPREHENSION_RL_ENABLED",
               "SKIRMISH_ANTENNA_ENABLED", "FLOOD_REFUGEE_ENABLED",
               "BRAINS_MAW_ENABLED", "BRAINS_LLM_ENABLED", "BRAINS_WORKSHOPS_ENABLED",
               "SKIRMISH_TACTICS_ENABLED", "COLONY_KNOWLEDGE_ENABLED",
               "MAW_WORKING_MEMORY_ENABLED", "MAW_MOTIF_ENABLED", "MAW_POLARITY_ENABLED", "SPAWN_WORKING_MEMORY_ENABLED",
               "CASTRUM_PLAYS_ENABLED", "CASTRUM_DEPLOYMENT_ENABLED", "DYNAMIC_POPULATION",
               "SUN_JITTER_SD", "SUN_OSC_AMP", "CAPTURE_TEMP", "BARGAIN_TEMP")
_GATE_DEFAULTS = {n: getattr(sandkings, n) for n in _GATE_NAMES if hasattr(sandkings, n)}


def _reset_gates():
    for name, value in _GATE_DEFAULTS.items():
        setattr(sandkings, name, value)
    neat.NEAT_ENABLED = False        # SPEC_NEAT: off by default (byte-identical); reset registry for suite isolation
    neat.reset_registry()
    ensemble_embed.ENSEMBLE_EMBED_ENABLED = False   # SPEC_ENSEMBLE_EMBED: off by default (byte-identical)
    tongue.VOCAB_EXTEND_ENABLED = False              # SPEC_VOCAB_EXTEND: off by default (42-anchor vocab)
    tongue.NEG_SAMPLING = False                      # off ⇒ dense masked-prediction (byte-identical)
    fol_tongue.FOL_TONGUE_ENABLED = False            # SPEC_FOL_TONGUE: off ⇒ bag-of-words Tongue (byte-identical)
    import neural_hive
    neural_hive.LEARNED_BASIS_ENABLED = False
    for th in threading.enumerate():
        if type(th).__name__ == "CasterThread" and hasattr(th, "stop"):
            th.stop()


def _seed():
    random.seed(0)
    np.random.seed(0)
    tmod = sys.modules.get("torch")
    if tmod is not None:
        tmod.manual_seed(0)


def run_suite(path):
    """Import one test module and run its suites. Returns (ok, detail)."""
    stem = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[stem] = mod
    _seed()
    spec.loader.exec_module(mod)  # module import must not raise

    # 1) unittest.TestCase classes defined in this module
    cases = [obj for _, obj in inspect.getmembers(mod, inspect.isclass)
             if issubclass(obj, unittest.TestCase) and obj.__module__ == stem]
    if cases:
        suite = unittest.TestSuite()
        loader = unittest.TestLoader()
        for case in cases:
            for name in loader.getTestCaseNames(case):
                suite.addTest(case(name))
        _reset_gates()
        _seed()
        try:
            result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        finally:
            _reset_gates()
        if not result.wasSuccessful():
            bits = []
            for kind, items in (("FAIL", result.failures), ("ERROR", result.errors)):
                for test, tb in items:
                    last = tb.strip().splitlines()[-1] if tb.strip() else ""
                    bits.append(f"{kind} {test}: {last}")
            return False, "; ".join(bits)

    # 2) plain module-level test_* functions
    fns = [obj for name, obj in inspect.getmembers(mod, inspect.isfunction)
           if name.startswith("test_") and obj.__module__ == stem]
    for fn in fns:
        _reset_gates()
        _seed()
        try:
            fn()
        finally:
            _reset_gates()

    if not cases and not fns:
        return False, "no tests found"
    return True, "ok"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    argv_filter = args[0] if args else None
    files = sorted(f for f in os.listdir(TESTS)
                   if f.startswith("test_") and f.endswith(".py")
                   and (argv_filter is None or argv_filter in f))
    if not files:
        print(f"FAIL: no test suites matched filter {argv_filter!r}")
        sys.exit(1)
    if "--reverse" in flags:
        files.reverse()
    elif "--shuffle" in flags:
        random.Random(0).shuffle(files)
    npass = nfail = 0
    for f in files:
        _reset_gates()
        _seed()
        try:
            ok, detail = run_suite(os.path.join(TESTS, f))
        except Exception as exc:  # import-time or uncaught in-test failure
            ok, detail = False, f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
        if ok:
            npass += 1
        else:
            nfail += 1
            print(f"FAIL {f}: {detail}")
    print(f"==== passed={npass} failed={nfail} ====")
    sys.exit(1 if nfail else 0)


if __name__ == "__main__":
    main()
