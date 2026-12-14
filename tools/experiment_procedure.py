"""AIP-style experiment & guardrail runner for Sand Kings (drq).

Thesis:
    Enforce the objective.md guardrails (Q1 battery green -> Q2/Q3 headless
    measure_objective within perf budget -> Q4 GA preserved) as an auditable
    deterministic procedure, while exposing a NOOA-style read-only
    pass-by-reference `SimRunView` for post-run analysis agents.

Necessary conditions:
    - `sim/` tick loop and `tools/measure_objective.py` remain 100% free of
      LLM/agent overhead.
    - Guardrail steps execute in strict topological order with fail-fast
      mandatory enforcement (`ProcedureError`).
    - Post-run analysis agents inspect simulation outputs via bounded
      read-only references (`preview_metrics()`, `read_log_slice()`) rather than
      loading raw logs into context.

Components:
    - `ProcedureStep`, `StepAuditRecord`, `ProcedureError`, `ExperimentProcedure`
    - `SimRunView`: frozen read-only handle over a run's log file and metrics
    - `parse_metrics_json`: deterministic parser for `METRICS_JSON {...}` lines
    - `ExperimentProcedure.build_guardrail_procedure`: Q1 -> Q2/Q3 -> Q4 pipeline
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import islice
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import MappingProxyType
from typing import Any, Callable, Literal, Mapping, Sequence


StepMode = Literal["deterministic", "llm"]
StepStatus = Literal["passed", "failed"]


@dataclass(frozen=True)
class ProcedureStep:
    """One declarative step in an enforced experiment procedure.

    Require: `name` is unique within a procedure; `fn` accepts a shared `state` dict.
    Guarantee: `required_prior` names steps that must have status `passed` first.
    """

    name: str
    mode: StepMode
    fn: Callable[[dict[str, Any]], Any]
    required_prior: tuple[str, ...] = ()
    mandatory: bool = True


@dataclass(frozen=True)
class StepAuditRecord:
    """Immutable audit entry recorded for every executed procedure step."""

    step_name: str
    mode: StepMode
    status: StepStatus
    duration_s: float
    summary: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dict representation."""
        return asdict(self)


class ProcedureError(RuntimeError):
    """Raised when a mandatory AIP step fails or preconditions are violated."""


@dataclass(frozen=True)
class CommandResult:
    """Captured result of a subprocess or injected command runner."""

    returncode: int
    stdout: str
    stderr: str
    duration_s: float


@dataclass(frozen=True)
class SimRunView:
    """NOOA-style read-only pass-by-reference view over a headless sim run.

    Require: `log_path` points to the captured run log; `metrics` is a JSON
             mapping parsed from `METRICS_JSON`.
    Guarantee: `metrics` is wrapped in an immutable `MappingProxyType`, and
               `read_log_slice` reads only the requested line window.
    """

    log_path: Path
    metrics: Mapping[str, Any]
    steps: int = 0
    seed: int = 0
    duration_s: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "log_path", Path(self.log_path))
        object.__setattr__(self, "metrics", MappingProxyType(dict(self.metrics)))

    def preview_metrics(self) -> dict[str, Any]:
        """Return a fresh shallow copy of the parsed `METRICS_JSON` dict."""
        return dict(self.metrics)

    def read_log_slice(self, start_line: int = 0, limit: int = 50) -> list[str]:
        """Return a bounded slice `[start_line, start_line + limit)` of log lines."""
        if start_line < 0:
            raise ValueError(f"start_line must be >= 0, got {start_line}")
        if limit < 0:
            raise ValueError(f"limit must be >= 0, got {limit}")
        if limit == 0:
            return []
        with self.log_path.open("r", encoding="utf-8", errors="replace") as fh:
            return [line.rstrip("\r\n") for line in islice(fh, start_line, start_line + limit)]


def parse_metrics_json(output: str) -> dict[str, Any]:
    """Extract and parse the `METRICS_JSON {...}` line from `measure_objective.py`."""
    prefix = "METRICS_JSON "
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line.startswith(prefix):
            payload = line[len(prefix):].strip()
            data = json.loads(payload)
            if not isinstance(data, dict):
                raise ValueError(f"METRICS_JSON payload must be a JSON object, got {type(data).__name__}")
            return data
    raise ValueError("METRICS_JSON line not found in output")


def _default_runner(cmd: Sequence[str], cwd: Path) -> CommandResult:
    """Execute a command via subprocess without shell overhead."""
    t0 = time.monotonic()
    proc = subprocess.run(
        list(cmd),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    return CommandResult(
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        duration_s=round(time.monotonic() - t0, 4),
    )


class ExperimentProcedure:
    """Enforced, auditable step runner for Sand Kings guardrail & experiment runs.

    Require: steps are registered in valid topological order with unique names.
    Guarantee: no step runs unless all `required_prior` steps passed; every
               execution appends a `StepAuditRecord` to `self.audit_log`.
    Maintain: `state` holds intermediate artifacts (including `SimRunView`).
    Assert: a failed mandatory step or missing prior raises `ProcedureError`.
    """

    def __init__(self, steps: Sequence[ProcedureStep]) -> None:
        seen: set[str] = set()
        for step in steps:
            if step.name in seen:
                raise ValueError(f"Duplicate procedure step: {step.name}")
            seen.add(step.name)
        self.steps = list(steps)
        self.audit_log: list[StepAuditRecord] = []

    def run(self, initial_state: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute all steps in order, enforcing preconditions and recording audits."""
        state: dict[str, Any] = dict(initial_state or {})
        passed: set[str] = set()
        self.audit_log = []

        for step in self.steps:
            missing = [req for req in step.required_prior if req not in passed]
            if missing:
                msg = f"Step '{step.name}' blocked; missing prior steps: {missing}"
                self.audit_log.append(
                    StepAuditRecord(
                        step_name=step.name,
                        mode=step.mode,
                        status="failed",
                        duration_s=0.0,
                        error=msg,
                    )
                )
                raise ProcedureError(msg)

            t0 = time.monotonic()
            try:
                out = step.fn(state)
                dt = round(time.monotonic() - t0, 4)
                summary = f"type={type(out).__name__}"
                if isinstance(out, dict) and "summary" in out:
                    summary = str(out["summary"])
                self.audit_log.append(
                    StepAuditRecord(
                        step_name=step.name,
                        mode=step.mode,
                        status="passed",
                        duration_s=dt,
                        summary=summary,
                    )
                )
                passed.add(step.name)
            except Exception as ex:
                dt = round(time.monotonic() - t0, 4)
                err = f"{type(ex).__name__}: {ex}"
                self.audit_log.append(
                    StepAuditRecord(
                        step_name=step.name,
                        mode=step.mode,
                        status="failed",
                        duration_s=dt,
                        error=err,
                    )
                )
                if step.mandatory:
                    raise ProcedureError(f"Mandatory step '{step.name}' failed: {err}") from ex

        return state

    def export_audit(self) -> list[dict[str, Any]]:
        """Return the full step audit trail as JSON-serializable dicts."""
        return [rec.to_dict() for rec in self.audit_log]

    @classmethod
    def build_guardrail_procedure(
        cls,
        *,
        repo_root: Path | str | None = None,
        python_exe: str = sys.executable,
        steps: int = 1700,
        seed: int = 7,
        max_s_per_100_steps: float = 30.0,
        ga_suites: Sequence[str] = ("test_evolution", "test_neat", "test_neat_adapter"),
        log_dir: Path | str | None = None,
        runner: Callable[[Sequence[str], Path], CommandResult] | None = None,
        post_run_analyzer: Callable[[dict[str, Any]], Any] | None = None,
    ) -> ExperimentProcedure:
        """Build the standard Q1 -> Q2/Q3 -> Q4 guardrail pipeline."""
        if steps <= 0:
            raise ValueError(f"steps must be > 0, got {steps}")
        if max_s_per_100_steps <= 0:
            raise ValueError(f"max_s_per_100_steps must be > 0, got {max_s_per_100_steps}")

        root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent.parent
        exec_fn = runner or _default_runner

        def q1_battery_green(state: dict[str, Any]) -> dict[str, Any]:
            res = exec_fn([python_exe, str(root / "run_tests.py")], root)
            state["q1_result"] = res
            if res.returncode != 0:
                raise RuntimeError(f"Q1 battery failed (exit={res.returncode}): {res.stderr or res.stdout}")
            return {"summary": f"Q1 battery green in {res.duration_s:.2f}s"}

        def q2_q3_measure_objective(state: dict[str, Any]) -> dict[str, Any]:
            cmd = [
                python_exe,
                str(root / "tools" / "measure_objective.py"),
                str(steps),
                str(seed),
            ]
            res = exec_fn(cmd, root)
            state["q2_q3_result"] = res

            target_dir = Path(log_dir) if log_dir is not None else Path(state.get("log_dir") or tempfile.gettempdir())
            target_dir.mkdir(parents=True, exist_ok=True)
            log_path = target_dir / f"sim_run_steps{steps}_seed{seed}.log"
            combined_log = res.stdout
            if res.stderr:
                combined_log = f"{combined_log}\n--- STDERR ---\n{res.stderr}" if combined_log else res.stderr
            log_path.write_text(combined_log, encoding="utf-8")

            if res.returncode != 0:
                raise RuntimeError(f"Q2 headless sim failed (exit={res.returncode}): {res.stderr or res.stdout}")

            metrics = parse_metrics_json(res.stdout)
            if metrics.get("any_nan", False):
                raise RuntimeError("Q2 NaN detected in directive tensors (any_nan=True)")

            sec_per_100 = res.duration_s / (steps / 100.0)
            if sec_per_100 > max_s_per_100_steps:
                raise RuntimeError(
                    f"Q3 perf budget exceeded: {sec_per_100:.2f}s/100 steps > {max_s_per_100_steps:.2f}s"
                )

            view = SimRunView(
                log_path=log_path,
                metrics=metrics,
                steps=steps,
                seed=seed,
                duration_s=res.duration_s,
            )
            state["sim_run_view"] = view
            state["metrics"] = dict(metrics)
            return {
                "summary": f"Q2/Q3 ok: {sec_per_100:.2f}s/100steps, G1_alive={metrics.get('G1_alive')}"
            }

        def q4_ga_preserved(state: dict[str, Any]) -> dict[str, Any]:
            results: dict[str, CommandResult] = {}
            for suite in ga_suites:
                res = exec_fn([python_exe, str(root / "run_tests.py"), suite], root)
                results[suite] = res
                if res.returncode != 0:
                    raise RuntimeError(
                        f"Q4 GA suite '{suite}' failed (exit={res.returncode}): {res.stderr or res.stdout}"
                    )
            state["q4_results"] = results
            return {"summary": f"Q4 GA preserved ({len(ga_suites)} suites green)"}

        proc_steps: list[ProcedureStep] = [
            ProcedureStep(
                name="Q1_battery_green",
                mode="deterministic",
                fn=q1_battery_green,
                required_prior=(),
                mandatory=True,
            ),
            ProcedureStep(
                name="Q2_Q3_measure_objective",
                mode="deterministic",
                fn=q2_q3_measure_objective,
                required_prior=("Q1_battery_green",),
                mandatory=True,
            ),
            ProcedureStep(
                name="Q4_ga_preserved",
                mode="deterministic",
                fn=q4_ga_preserved,
                required_prior=("Q2_Q3_measure_objective",),
                mandatory=True,
            ),
        ]

        if post_run_analyzer is not None:
            proc_steps.append(
                ProcedureStep(
                    name="post_run_analysis",
                    mode="llm",
                    fn=post_run_analyzer,
                    required_prior=("Q4_ga_preserved",),
                    mandatory=False,
                )
            )

        return cls(proc_steps)
