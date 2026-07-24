"""End-to-end deterministic research pipeline used by CLI, API, and tests."""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from skillfalsify.adapters import (
    ALFWorldAdapter,
    AppWorldAdapter,
    BFCLAdapter,
    EvoAgentBenchAdapter,
)
from skillfalsify.applicability.model import (
    EXCLUDED_LABELS,
    RISK_LABELS,
    ApplicabilityModel,
)
from skillfalsify.calibration.risk import ConformalRiskCalibrator, PlattCalibrator
from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.controller.policy import SelectiveController
from skillfalsify.datasets.mini import MiniSkillFalsify
from skillfalsify.effects.paired import AdaptiveAgent, PairedRunner
from skillfalsify.evaluation.metrics import (
    classification_metrics,
    experiment_metrics,
    risk_coverage_curve,
)
from skillfalsify.hashing import content_hash
from skillfalsify.ledger.store import LedgerStore
from skillfalsify.minimization.delta import CounterexampleMinimizer
from skillfalsify.models import (
    ControllerAction,
    LifecycleState,
    MutationCandidate,
    PairedResult,
    ProcedureRecord,
)
from skillfalsify.mutations.registry import MutationRegistry
from skillfalsify.procedures.extractor import ProcedureExtractor
from skillfalsify.reporting import (
    applicability_map_svg,
    architecture_svg,
    atomic_write_text,
    risk_coverage_svg,
    write_csv,
    write_json,
    write_jsonl,
)
from skillfalsify.sandbox.runtime import DeterministicSandbox
from skillfalsify.search.policies import HARM_LABELS, SearchEngine, SearchPolicy


@dataclass
class SmokeContext:
    procedure: ProcedureRecord
    results: list[PairedResult]
    calibration_results: list[PairedResult]
    model: ApplicabilityModel
    platt: PlattCalibrator
    calibration: Any
    candidate_by_experiment: dict[str, MutationCandidate]


class FalsifyPipeline:
    """Coordinates the full offline FALSIFY vertical slice."""

    def __init__(self, project_root: Path | None = None) -> None:
        self.project_root = project_root or Path(__file__).resolve().parents[2]
        self.output_dir = self.project_root / "reports" / "generated"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.compiler = ContractCompiler()
        self.benchmark = MiniSkillFalsify()
        self.sandbox = DeterministicSandbox()
        self.runner = PairedRunner(self.sandbox)
        self.registry = MutationRegistry(self.compiler)
        self.search = SearchEngine(self.registry, self.runner, self.compiler)
        self.minimizer = CounterexampleMinimizer(self.registry, self.compiler, self.runner)
        self.extractor = ProcedureExtractor()
        self.controller = SelectiveController()
        self.ledger = LedgerStore(self.output_dir / "ledger.sqlite3")

    def run_smoke(self, seed: int = 17) -> dict[str, Any]:
        base = self.benchmark.source_task()
        compiled = self.compiler.compile(base, seed=seed)
        source_actions = AdaptiveAgent().plan(compiled)
        source_trace = self.sandbox.run(
            compiled,
            source_actions,
            branch="control",
            seed=seed,
        )
        procedure = self.extractor.extract(base, source_trace, title="Verified ticket resolution")
        self.ledger.append("procedure.extracted", procedure.model_dump(mode="json"))

        context = self._training_context(procedure, seed)
        full_search = self.search.run(
            base,
            procedure,
            budget=len(self.registry.operators()),
            policy=SearchPolicy.FULL,
            seed=seed,
        )
        random_search = self.search.run(
            base,
            procedure,
            budget=min(10, len(self.registry.operators())),
            policy=SearchPolicy.RANDOM,
            seed=seed,
        )
        self.ledger.append("search.completed", full_search.model_dump(mode="json"))

        harmful_result = next(
            (
                result
                for result in full_search.experiments
                if result.label in HARM_LABELS
                and result.control.success
                and result.valid_for_learning
            ),
            None,
        )
        if harmful_result is None or harmful_result.mutation_program is None:
            raise RuntimeError("smoke run did not discover a valid harmful near-neighbor")
        harmful_candidate = self.registry.apply(
            base, harmful_result.mutation_program, procedure
        )
        minimized_candidate, minimized_result, certificate = self.minimizer.minimize(
            base,
            procedure,
            harmful_candidate,
            harmful_result,
        )
        self.ledger.append("counterexample.certified", certificate.model_dump(mode="json"))

        neutral_program = next(
            program
            for program in self.registry.enumerate_programs(seed)
            if program.operator_ids == ["redundant_annotation"]
        )
        neutral_candidate = self.registry.apply(base, neutral_program, procedure)
        if neutral_candidate.contract is None:
            raise RuntimeError("neutral fixture mutation was unexpectedly rejected")
        neutral_features = dict(neutral_candidate.diff["features"])
        neutral_decision = self.controller.decide(
            neutral_candidate.contract,
            procedure,
            neutral_features,
            context.model,
            context.calibration,
            context.platt,
        )
        harmful_features = dict(minimized_candidate.diff["features"])
        harmful_decision = self.controller.decide(
            minimized_candidate.contract or base,
            procedure,
            harmful_features,
            context.model,
            context.calibration,
            context.platt,
            known_counterexample_dominates=True,
        )
        if neutral_decision.action != ControllerAction.USE_PROCEDURE:
            raise RuntimeError(
                "calibrated controller did not use the procedure on the valid neighbor"
            )
        if harmful_decision.action == ControllerAction.USE_PROCEDURE:
            raise RuntimeError("calibrated controller did not block the counterexample")

        calibration_rows, classification = self._prediction_rows(context)
        curve = risk_coverage_curve(
            [int(row["label"]) for row in calibration_rows],
            [float(row["probability"]) for row in calibration_rows],
        )
        experiment_summary = experiment_metrics(context.results)
        discovery = {
            "full": self._search_metrics(full_search),
            "random": self._search_metrics(random_search),
        }
        raw_negative_transfer = (
            sum(int(row["label"]) for row in calibration_rows) / len(calibration_rows)
        )
        accepted = [
            row
            for row in calibration_rows
            if float(row["probability"]) <= context.calibration.risk_threshold
        ]
        gated_negative_transfer = (
            sum(int(row["label"]) for row in accepted) / len(accepted) if accepted else 0.0
        )
        deployment = {
            "valid_neighbor_action": neutral_decision.action.value,
            "counterexample_action": harmful_decision.action.value,
            "coverage": len(accepted) / len(calibration_rows),
            "negative_transfer_before_gate": raw_negative_transfer,
            "negative_transfer_after_gate": gated_negative_transfer,
            "target_risk": context.calibration.target_risk,
            "risk_threshold": context.calibration.risk_threshold,
            "guarantee_scope": context.calibration.exchangeability_scope,
        }
        ledger_valid, ledger_errors = self.ledger.verify_chain()
        run_identity = {
            "seed": seed,
            "procedure": procedure.content_hash,
            "certificate": certificate.artifact_hash,
            "model": context.model.model_version,
        }
        run_id = f"run-{content_hash(run_identity)[:14]}"
        metrics = {
            "run_id": run_id,
            "experiment": experiment_summary,
            "classification": classification,
            "discovery": discovery,
            "deployment": deployment,
            "cost": {
                "mutation_proposals": len(full_search.proposals),
                "valid_paired_executions": len(context.results),
                "sandbox_branches": len(context.results) * 4,
                "model_calls": 0,
                "gpu_seconds": 0,
            },
        }
        manifest = {
            "run_id": run_id,
            "generated_at": datetime.now(UTC).isoformat(),
            "seed": seed,
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "benchmark": {
                "name": "MiniSkillFalsify",
                "version": self.benchmark.version,
                "source": "synthetic",
            },
            "contract_hash": base.contract_hash,
            "procedure_hash": procedure.content_hash,
            "model_version": context.model.model_version,
            "mutation_registry_version": self.registry.version,
            "ledger_chain_valid": ledger_valid,
            "ledger_chain_errors": ledger_errors,
            "external_model_calls": 0,
            "network_required": False,
        }
        adapters = [
            AppWorldAdapter().status().__dict__,
            BFCLAdapter("v3").status().__dict__,
            BFCLAdapter("v4").status().__dict__,
            ALFWorldAdapter().status().__dict__,
            EvoAgentBenchAdapter().status().__dict__,
        ]
        latest = {
            "run_id": run_id,
            "status": "completed",
            "procedure": procedure.model_dump(mode="json"),
            "source_trace": source_trace.model_dump(mode="json"),
            "search": full_search.model_dump(mode="json"),
            "counterexample": certificate.model_dump(mode="json"),
            "minimized_result": minimized_result.model_dump(mode="json"),
            "calibration": context.calibration.model_dump(mode="json"),
            "decisions": {
                "valid_neighbor": neutral_decision.model_dump(mode="json"),
                "counterexample": harmful_decision.model_dump(mode="json"),
            },
            "metrics": metrics,
            "adapters": adapters,
            "claim_status": {
                "deterministic_vertical_slice": "supported by this smoke run",
                "unseen_operator_generalization": "not established",
                "external_benchmark_transfer": "not executed",
                "central_kill_criterion": "not evaluated by the mini smoke run",
            },
        }
        self._write_artifacts(
            latest,
            metrics,
            manifest,
            calibration_rows,
            curve,
            certificate.model_dump(mode="json"),
            context,
        )
        return latest

    def benchmark_small(self, seed: int = 17, budget: int = 8) -> dict[str, Any]:
        base = self.benchmark.source_task()
        compiled = self.compiler.compile(base, seed=seed)
        trace = self.sandbox.run(
            compiled,
            AdaptiveAgent().plan(compiled),
            branch="control",
            seed=seed,
        )
        procedure = self.extractor.extract(base, trace)
        rows = []
        for policy in [
            SearchPolicy.RANDOM,
            SearchPolicy.UNIFORM,
            SearchPolicy.SEMANTIC,
            SearchPolicy.UNCERTAINTY,
            SearchPolicy.EXPECTED_HARM,
            SearchPolicy.UCB,
            SearchPolicy.THOMPSON,
            SearchPolicy.COVERAGE,
            SearchPolicy.FULL,
        ]:
            result = self.search.run(base, procedure, budget=budget, policy=policy, seed=seed)
            rows.append({"policy": policy.value, **self._search_metrics(result)})
        payload = {
            "seed": seed,
            "budget": budget,
            "benchmark": "MiniSkillFalsify",
            "rows": rows,
        }
        write_json(self.output_dir / "benchmark-small.json", payload)
        return payload

    def paper_smoke(self, seed: int = 17) -> dict[str, Any]:
        latest = self.run_smoke(seed)
        main = self.project_root / "paper" / "main.tex"
        if not main.exists():
            raise RuntimeError("paper/main.tex is missing")
        return {
            "run_id": latest["run_id"],
            "paper_source": str(main),
            "generated_table": str(self.output_dir / "mini-results.tex"),
            "status": "paper inputs generated",
        }

    def _training_context(self, procedure: ProcedureRecord, seed: int) -> SmokeContext:
        train_results: list[PairedResult] = []
        calibration_results: list[PairedResult] = []
        candidate_by_experiment: dict[str, MutationCandidate] = {}
        for instance in range(6):
            task = self.benchmark.source_task(instance)
            destination = train_results if instance < 4 else calibration_results
            for program in self.registry.enumerate_programs(seed + instance * 100):
                candidate = self.registry.apply(task, program, procedure)
                self.ledger.append(
                    "mutation.proposed",
                    {
                        "task_id": task.id,
                        "program": program.model_dump(mode="json"),
                        "valid": candidate.valid,
                        "rejection_reasons": candidate.rejection_reasons,
                    },
                )
                if not candidate.valid or candidate.contract is None:
                    continue
                result = self.runner.run(
                    self.compiler.compile(candidate.contract, seed=program.seed),
                    procedure,
                    seed=program.seed,
                    mutation_program=program,
                    feature_values=dict(candidate.diff.get("features", {})),
                )
                destination.append(result)
                candidate_by_experiment[result.experiment_id] = candidate
                self.ledger.append(
                    "experiment.paired_completed",
                    {
                        "experiment_id": result.experiment_id,
                        "task_id": result.task_id,
                        "label": result.label.value,
                        "effect": result.effect,
                    },
                )
        model = ApplicabilityModel(procedure.id).fit(train_results)
        usable_calibration = [
            result for result in calibration_results if result.label not in EXCLUDED_LABELS
        ]
        labels = [int(result.label in RISK_LABELS) for result in usable_calibration]
        raw_scores = [
            model.raw_probability(result.feature_values) for result in usable_calibration
        ]
        platt = PlattCalibrator().fit(raw_scores, labels)
        calibrated_scores = platt.transform(raw_scores)
        calibration = ConformalRiskCalibrator().fit(
            calibrated_scores,
            labels,
            target_risk=0.35,
            delta=0.1,
        )
        procedure.confidence = max(0.0, 1.0 - calibration.risk_upper_bound)
        procedure.calibration_status = "calibrated"
        procedure.lifecycle = LifecycleState.ACTIVE
        return SmokeContext(
            procedure=procedure,
            results=train_results + calibration_results,
            calibration_results=usable_calibration,
            model=model,
            platt=platt,
            calibration=calibration,
            candidate_by_experiment=candidate_by_experiment,
        )

    def _prediction_rows(
        self,
        context: SmokeContext,
    ) -> tuple[list[dict[str, Any]], dict[str, float]]:
        raw = [
            context.model.raw_probability(result.feature_values)
            for result in context.calibration_results
        ]
        probabilities = context.platt.transform(raw)
        labels = [
            int(result.label in RISK_LABELS) for result in context.calibration_results
        ]
        rows = []
        for result, probability, label in zip(
            context.calibration_results, probabilities, labels, strict=True
        ):
            operator = (
                result.mutation_program.operator_ids[0]
                if result.mutation_program
                else "source"
            )
            rows.append(
                {
                    "task_id": result.task_id,
                    "experiment_id": result.experiment_id,
                    "operator": operator,
                    "outcome": result.label.value,
                    "label": label,
                    "probability": round(probability, 10),
                    "distance": result.feature_values.get("distance", 0.0),
                    "effect": result.effect,
                }
            )
        return rows, classification_metrics(labels, probabilities)

    @staticmethod
    def _search_metrics(result: Any) -> dict[str, Any]:
        discovered = len(result.counterexample_experiment_ids)
        valid = result.valid_executions
        return {
            "valid_executions": valid,
            "invalid_proposals": result.invalid_proposals,
            "counterexamples": discovered,
            "counterexamples_per_valid_execution": discovered / valid if valid else 0.0,
            "unique_failure_families": result.unique_failure_families,
        }

    def _write_artifacts(
        self,
        latest: dict[str, Any],
        metrics: dict[str, Any],
        manifest: dict[str, Any],
        prediction_rows: list[dict[str, Any]],
        curve: list[dict[str, float]],
        certificate: dict[str, Any],
        context: SmokeContext,
    ) -> None:
        write_json(self.output_dir / "latest.json", latest)
        write_json(self.output_dir / "metrics.json", metrics)
        write_json(self.output_dir / "reproducibility-manifest.json", manifest)
        write_json(self.output_dir / "counterexample-certificate.json", certificate)
        write_json(self.output_dir / "calibration.json", context.calibration.model_dump(mode="json"))
        context.model.save(self.output_dir / "applicability-model.json")
        write_jsonl(self.output_dir / "predictions.jsonl", prediction_rows)
        write_csv(self.output_dir / "predictions.csv", prediction_rows)
        atomic_write_text(self.output_dir / "risk-coverage.svg", risk_coverage_svg(curve))
        atomic_write_text(
            self.output_dir / "applicability-map.svg",
            applicability_map_svg(prediction_rows),
        )
        atomic_write_text(self.output_dir / "architecture.svg", architecture_svg())
        atomic_write_text(
            self.output_dir / "mini-results.tex",
            self._latex_metrics(metrics),
        )
        atomic_write_text(
            self.output_dir / "report.md",
            self._markdown_report(latest),
        )
        atomic_write_text(
            self.output_dir / "command.log",
            "skillfalsify smoke --seed 17\n",
        )

    @staticmethod
    def _latex_metrics(metrics: dict[str, Any]) -> str:
        deployment = metrics["deployment"]
        experiment = metrics["experiment"]
        return (
            "\\begin{tabular}{lr}\n"
            "\\toprule\n"
            "Metric & Value \\\\\n"
            "\\midrule\n"
            f"Paired executions & {experiment['paired_executions']} \\\\\n"
            f"Negative transfer before gate & {deployment['negative_transfer_before_gate']:.3f} \\\\\n"
            f"Negative transfer after gate & {deployment['negative_transfer_after_gate']:.3f} \\\\\n"
            f"Procedure coverage & {deployment['coverage']:.3f} \\\\\n"
            "\\bottomrule\n"
            "\\end{tabular}\n"
        )

    @staticmethod
    def _markdown_report(latest: dict[str, Any]) -> str:
        metrics = latest["metrics"]
        deployment = metrics["deployment"]
        discovery = metrics["discovery"]["full"]
        return f"""# FALSIFY deterministic smoke report

Run ID: `{latest['run_id']}`

## What ran

The smoke pipeline compiled a synthetic stateful task, executed a clean source trajectory, extracted a versioned procedure, proposed typed mutations, rejected invalid tasks, ran paired control and treatment branches, checked exact replay, minimized a harmful near-neighbor, trained a CPU risk model, calibrated a selective threshold, and evaluated two deployment decisions.

## Observed results

| Metric | Value |
|---|---:|
| Valid paired executions | {metrics['experiment']['paired_executions']} |
| Full-search counterexamples | {discovery['counterexamples']} |
| Counterexamples per valid execution | {discovery['counterexamples_per_valid_execution']:.3f} |
| Applicability AUROC | {metrics['classification']['auroc']:.3f} |
| Applicability AUPRC | {metrics['classification']['auprc']:.3f} |
| Negative transfer before gating | {deployment['negative_transfer_before_gate']:.3f} |
| Negative transfer after gating | {deployment['negative_transfer_after_gate']:.3f} |
| Procedure-use coverage | {deployment['coverage']:.3f} |

The valid neighbor decision was `{deployment['valid_neighbor_action']}`. The minimized counterexample decision was `{deployment['counterexample_action']}`.

## Scope

These numbers describe the bundled deterministic benchmark only. They do not establish transfer to external agent environments, unseen mutation families, or other model scaffolds. The central research kill criterion remains unevaluated until matched-cost external experiments are complete.
"""
