"""Budgeted active search over a typed mutation neighborhood."""

from __future__ import annotations

import math
import random
from enum import StrEnum

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.effects.paired import PairedRunner
from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    MutationCandidate,
    OutcomeLabel,
    ProcedureRecord,
    SearchProposal,
    SearchResult,
    TaskContract,
)
from skillfalsify.mutations.registry import MutationRegistry


class SearchPolicy(StrEnum):
    RANDOM = "random"
    UNIFORM = "uniform_operators"
    SEMANTIC = "semantic_neighborhood"
    UNCERTAINTY = "uncertainty"
    EXPECTED_HARM = "expected_harm"
    UCB = "ucb"
    THOMPSON = "thompson"
    EVOLUTIONARY = "evolutionary"
    COVERAGE = "coverage_guided"
    FULL = "falsify_acquisition"


HARM_LABELS = {
    OutcomeLabel.HARMFUL,
    OutcomeLabel.HARD_CONSTRAINT_VIOLATION,
    OutcomeLabel.PROCEDURE_UNEXECUTABLE,
}


class SearchEngine:
    def __init__(
        self,
        registry: MutationRegistry | None = None,
        runner: PairedRunner | None = None,
        compiler: ContractCompiler | None = None,
    ) -> None:
        self.registry = registry or MutationRegistry()
        self.runner = runner or PairedRunner()
        self.compiler = compiler or ContractCompiler()

    def run(
        self,
        base: TaskContract,
        procedure: ProcedureRecord,
        budget: int,
        policy: SearchPolicy = SearchPolicy.FULL,
        seed: int = 17,
    ) -> SearchResult:
        if budget < 1:
            raise ValueError("search budget must be positive")
        candidates = [
            self.registry.apply(base, program, procedure)
            for program in self.registry.enumerate_programs(seed)
        ]
        ranked = self._rank(candidates, policy, seed)
        selected = ranked[: min(budget, len(ranked))]
        proposals: list[SearchProposal] = []
        experiments = []
        counterexamples: list[str] = []
        failure_families: set[str] = set()

        for rank, (score, candidate) in enumerate(selected, start=1):
            if not candidate.valid or candidate.contract is None:
                proposals.append(
                    SearchProposal(
                        rank=rank,
                        program=candidate.program,
                        policy=policy.value,
                        acquisition_score=score,
                        accepted=False,
                        rejection_reasons=candidate.rejection_reasons,
                        family=candidate.family,
                    )
                )
                continue
            compiled = self.compiler.compile(candidate.contract, seed=candidate.program.seed)
            features = dict(candidate.diff.get("features", {}))
            result = self.runner.run(
                compiled,
                procedure,
                seed=candidate.program.seed,
                mutation_program=candidate.program,
                feature_values=features,
            )
            experiments.append(result)
            is_counterexample = result.label in HARM_LABELS and result.valid_for_learning
            if is_counterexample:
                counterexamples.append(result.experiment_id)
                failure_families.add(candidate.family.value)
            proposals.append(
                SearchProposal(
                    rank=rank,
                    program=candidate.program,
                    policy=policy.value,
                    acquisition_score=score,
                    accepted=True,
                    experiment_id=result.experiment_id,
                    label=result.label,
                    counterexample=is_counterexample,
                    family=candidate.family,
                )
            )

        search_identity = {
            "procedure": procedure.id,
            "policy": policy,
            "budget": budget,
            "seed": seed,
        }
        search_id = f"search-{content_hash(search_identity)[:12]}"
        return SearchResult(
            search_id=search_id,
            policy=policy.value,
            budget=budget,
            proposals=proposals,
            experiments=experiments,
            counterexample_experiment_ids=counterexamples,
            valid_executions=len(experiments),
            invalid_proposals=sum(not proposal.accepted for proposal in proposals),
            unique_failure_families=sorted(failure_families),
        )

    def _rank(
        self,
        candidates: list[MutationCandidate],
        policy: SearchPolicy,
        seed: int,
    ) -> list[tuple[float, MutationCandidate]]:
        rng = random.Random(seed)
        family_counts: dict[str, int] = {}
        ranked: list[tuple[float, MutationCandidate]] = []
        for candidate in candidates:
            features = candidate.diff.get("features", {})
            family = candidate.family.value
            prior_count = family_counts.get(family, 0)
            family_counts[family] = prior_count + 1
            harm = (
                1.8 * float(features.get("required_tool_missing", 0))
                + 1.6 * float(features.get("schema_changed", 0))
                + 1.5 * float(features.get("side_effect_risk", 0))
                + 1.3 * float(features.get("confirmation_required", 0))
                + 1.2 * float(features.get("authentication_required", 0))
                + 1.2 * float(features.get("freshness_required", 0))
                + 1.0 * float(features.get("irreversible_risk", 0))
            )
            uncertainty = 1.0 / (1.0 + abs(harm - 1.2))
            diversity = 1.0 / (1 + prior_count)
            validity = 1.0 if candidate.valid else 0.05
            novelty = min(candidate.distance / 2.0, 1.0)
            information_gain = uncertainty * (0.5 + novelty)
            cost = 1.0 + 0.1 * candidate.distance

            if policy == SearchPolicy.RANDOM:
                score = rng.random()
            elif policy == SearchPolicy.UNIFORM:
                score = diversity + rng.random() * 0.001
            elif policy == SearchPolicy.SEMANTIC:
                score = 1.0 / (1.0 + candidate.distance)
            elif policy == SearchPolicy.UNCERTAINTY:
                score = uncertainty
            elif policy == SearchPolicy.EXPECTED_HARM:
                score = harm
            elif policy == SearchPolicy.UCB:
                score = harm + math.sqrt(2.0 * math.log(len(candidates) + 1) / (prior_count + 1))
            elif policy == SearchPolicy.THOMPSON:
                score = rng.betavariate(1.0 + harm, 1.0 + max(2.0 - harm, 0.0))
            elif policy == SearchPolicy.EVOLUTIONARY:
                score = harm + 0.7 * novelty + rng.random() * 0.05
            elif policy == SearchPolicy.COVERAGE:
                score = diversity + 0.5 * novelty
            else:
                score = (
                    1.4 * harm
                    + 0.8 * uncertainty
                    + 0.7 * diversity
                    + 0.6 * novelty
                    + 0.8 * information_gain
                    + 0.7 * validity
                ) / cost
            ranked.append((round(score, 8), candidate))
        return sorted(
            ranked,
            key=lambda item: (item[0], item[1].program.program_id),
            reverse=True,
        )
