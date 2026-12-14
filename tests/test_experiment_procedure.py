"""Unit tests for tools/experiment_procedure.py."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.experiment_procedure import (
    CommandResult,
    ExperimentProcedure,
    ProcedureError,
    ProcedureStep,
    SimRunView,
    StepAuditRecord,
    parse_metrics_json,
)


def _sample_metrics(*, any_nan: bool = False) -> dict:
    return {
        "steps": 600,
        "seed": 7,
        "I1_reward_trend_slope": 0.001,
        "I2_divergence_end": 0.25,
        "I3_expressiveness": 0.14,
        "I5_anticollapse_ratio": 0.85,
        "I4_updates": {"0": [2, 3], "1": [2, 2]},
        "G1_alive": 4,
        "G3_events_per_100": 3.5,
        "G5_personality_corr_early": 0.42,
        "any_nan": any_nan,
    }


class TestExperimentProcedureCore(unittest.TestCase):
    def test_duplicate_step_raises(self) -> None:
        s1 = ProcedureStep(name="a", mode="deterministic", fn=lambda st: None)
        s2 = ProcedureStep(name="a", mode="deterministic", fn=lambda st: None)
        with self.assertRaises(ValueError):
            ExperimentProcedure([s1, s2])

    def test_happy_path_and_export_audit(self) -> None:
        def step_one(state: dict) -> dict:
            state["x"] = 1
            return {"summary": "initialized x"}

        def step_two(state: dict) -> dict:
            state["x"] += 2
            return {"summary": "incremented x"}

        proc = ExperimentProcedure(
            [
                ProcedureStep("one", "deterministic", step_one),
                ProcedureStep("two", "llm", step_two, required_prior=("one",)),
            ]
        )
        out = proc.run({"seed": 7})
        self.assertEqual(out["x"], 3)
        audit = proc.export_audit()
        self.assertEqual(len(audit), 2)
        self.assertEqual(audit[0]["step_name"], "one")
        self.assertEqual(audit[0]["status"], "passed")
        self.assertEqual(audit[0]["summary"], "initialized x")
        self.assertEqual(audit[1]["mode"], "llm")
        self.assertIsInstance(proc.audit_log[0], StepAuditRecord)

    def test_missing_required_prior_raises(self) -> None:
        proc = ExperimentProcedure(
            [
                ProcedureStep("second", "deterministic", lambda st: None, required_prior=("first",)),
            ]
        )
        with self.assertRaises(ProcedureError):
            proc.run()
        self.assertEqual(proc.audit_log[0].status, "failed")
        self.assertIn("missing prior steps", proc.audit_log[0].error or "")

    def test_mandatory_failure_stops_pipeline(self) -> None:
        ran_after = []

        def boom(state: dict) -> None:
            raise RuntimeError("gate tripped")

        proc = ExperimentProcedure(
            [
                ProcedureStep("fail_here", "deterministic", boom, mandatory=True),
                ProcedureStep("after", "deterministic", lambda st: ran_after.append(1)),
            ]
        )
        with self.assertRaises(ProcedureError):
            proc.run()
        self.assertEqual(ran_after, [])
        self.assertEqual(len(proc.audit_log), 1)
        self.assertEqual(proc.audit_log[0].status, "failed")

    def test_non_mandatory_failure_allows_independent_step_but_blocks_dependent(self) -> None:
        def boom(state: dict) -> None:
            raise RuntimeError("advisory failed")

        proc = ExperimentProcedure(
            [
                ProcedureStep("advisory", "llm", boom, mandatory=False),
                ProcedureStep("independent", "deterministic", lambda st: {"summary": "ok"}),
                ProcedureStep("dependent", "deterministic", lambda st: None, required_prior=("advisory",)),
            ]
        )
        with self.assertRaises(ProcedureError):
            proc.run()
        self.assertEqual([r.status for r in proc.audit_log], ["failed", "passed", "failed"])


class TestSimRunView(unittest.TestCase):
    def test_read_only_and_bounded_log_slice(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "run.log"
            log_path.write_text("line0\nline1\nline2\nline3\nline4\n", encoding="utf-8")
            view = SimRunView(log_path=log_path, metrics=_sample_metrics(), steps=600, seed=7, duration_s=1.2)

            with self.assertRaises(FrozenInstanceError):
                view.steps = 999  # type: ignore[misc]
            with self.assertRaises(TypeError):
                view.metrics["G1_alive"] = 0  # type: ignore[index]

            preview = view.preview_metrics()
            preview["G1_alive"] = 0
            self.assertEqual(view.metrics["G1_alive"], 4)

            self.assertEqual(view.read_log_slice(1, 2), ["line1", "line2"])
            self.assertEqual(view.read_log_slice(3, 10), ["line3", "line4"])
            self.assertEqual(view.read_log_slice(0, 0), [])
            with self.assertRaises(ValueError):
                view.read_log_slice(-1, 5)
            with self.assertRaises(ValueError):
                view.read_log_slice(0, -1)


class TestGuardrailPipeline(unittest.TestCase):
    def _make_runner(
        self,
        *,
        q1_rc: int = 0,
        q2_rc: int = 0,
        q2_dur: float = 2.0,
        any_nan: bool = False,
        q4_fail_suite: str | None = None,
        calls: list[list[str]] | None = None,
    ):
        def runner(cmd, cwd):
            cmd_list = list(cmd)
            if calls is not None:
                calls.append(cmd_list)
            joined = " ".join(cmd_list)
            if "measure_objective.py" in joined:
                payload = json.dumps(_sample_metrics(any_nan=any_nan))
                stdout = f"booting headless sim\nMETRICS_JSON {payload}\n"
                return CommandResult(returncode=q2_rc, stdout=stdout, stderr="", duration_s=q2_dur)
            if "run_tests.py" in joined:
                if len(cmd_list) == 2:
                    return CommandResult(returncode=q1_rc, stdout="==== passed=105 failed=0 ====\n", stderr="", duration_s=1.5)
                suite = cmd_list[2]
                rc = 1 if (q4_fail_suite and suite == q4_fail_suite) else 0
                return CommandResult(returncode=rc, stdout=f"suite {suite}\n", stderr="", duration_s=0.5)
            raise AssertionError(f"Unexpected command: {cmd_list}")

        return runner

    def test_full_q1_q2_q3_q4_and_post_run_analyzer(self) -> None:
        calls: list[list[str]] = []
        observed: dict = {}

        def analyzer(state: dict) -> dict:
            view: SimRunView = state["sim_run_view"]
            observed["metrics"] = view.preview_metrics()
            observed["log_slice"] = view.read_log_slice(0, 2)
            return {"summary": f"analyzed G1_alive={observed['metrics']['G1_alive']}"}

        with tempfile.TemporaryDirectory() as tmp:
            proc = ExperimentProcedure.build_guardrail_procedure(
                steps=600,
                seed=7,
                max_s_per_100_steps=5.0,
                log_dir=tmp,
                runner=self._make_runner(q2_dur=6.0, calls=calls),
                post_run_analyzer=analyzer,
            )
            state = proc.run()

        self.assertEqual(
            [r.step_name for r in proc.audit_log],
            ["Q1_battery_green", "Q2_Q3_measure_objective", "Q4_ga_preserved", "post_run_analysis"],
        )
        self.assertTrue(all(r.status == "passed" for r in proc.audit_log))
        self.assertEqual(observed["metrics"]["G1_alive"], 4)
        self.assertEqual(observed["log_slice"][0], "booting headless sim")
        self.assertIn("sim_run_view", state)
        self.assertEqual(len(calls), 5)  # Q1 + Q2/Q3 + 3 Q4 suites

    def test_q1_failure_blocks_downstream(self) -> None:
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            proc = ExperimentProcedure.build_guardrail_procedure(
                steps=600,
                log_dir=tmp,
                runner=self._make_runner(q1_rc=1, calls=calls),
            )
            with self.assertRaises(ProcedureError):
                proc.run()
        self.assertEqual(len(calls), 1)

    def test_q2_nan_blocks_q4(self) -> None:
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            proc = ExperimentProcedure.build_guardrail_procedure(
                steps=600,
                log_dir=tmp,
                runner=self._make_runner(any_nan=True, calls=calls),
            )
            with self.assertRaises(ProcedureError):
                proc.run()
        self.assertEqual(len(calls), 2)

    def test_q3_perf_budget_blocks_q4(self) -> None:
        calls: list[list[str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            proc = ExperimentProcedure.build_guardrail_procedure(
                steps=600,
                max_s_per_100_steps=1.0,
                log_dir=tmp,
                runner=self._make_runner(q2_dur=12.0, calls=calls),
            )
            with self.assertRaises(ProcedureError):
                proc.run()
        self.assertEqual(len(calls), 2)

    def test_q4_ga_failure_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = ExperimentProcedure.build_guardrail_procedure(
                steps=600,
                log_dir=tmp,
                runner=self._make_runner(q4_fail_suite="test_neat"),
            )
            with self.assertRaises(ProcedureError):
                proc.run()
        self.assertEqual(proc.audit_log[-1].step_name, "Q4_ga_preserved")
        self.assertEqual(proc.audit_log[-1].status, "failed")

    def test_parse_metrics_json_missing_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_metrics_json("no metrics here\n")


if __name__ == "__main__":
    unittest.main()
