"""Benchmark harness for decoding-control strategies."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from typing import Callable

from .reachability import ReachabilityEngine
from .sampler import ConstrainedSampler, MockLogitModel, SamplingResult, UnconstrainedSampler
from .verifier import VerifierRepairLoop


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    """Aggregate benchmark metrics for one strategy."""

    strategy: str
    validity_rate: float
    repair_attempts: float
    average_generation_steps: float
    dead_end_prefix_rate: float
    latency_overhead_ms: float
    examples: tuple[str, ...]


class BenchmarkRunner:
    """Compare unconstrained, post-hoc repair, and reachability-guided decoding."""

    def __init__(
        self,
        engine: ReachabilityEngine,
        model_factory: Callable[[int], MockLogitModel],
        trials: int = 20,
    ) -> None:
        self.engine = engine
        self.model_factory = model_factory
        self.trials = trials

    def run(self) -> tuple[BenchmarkResult, ...]:
        unconstrained = [
            UnconstrainedSampler(self.model_factory(seed), self.engine).generate()
            for seed in range(self.trials)
        ]
        repaired = [self._repair(seed) for seed in range(self.trials)]
        constrained = [
            ConstrainedSampler(self.model_factory(seed), self.engine).generate()
            for seed in range(self.trials)
        ]
        baseline_latency = mean(result.latency_ms for result in unconstrained)

        return (
            self._summarize("unconstrained", unconstrained, baseline_latency),
            self._summarize("post_hoc_repair", repaired, baseline_latency),
            self._summarize("reachability_guided", constrained, baseline_latency),
        )

    def _repair(self, seed: int) -> SamplingResult:
        model = self.model_factory(seed)
        initial = UnconstrainedSampler(model, self.engine).generate()
        repair = VerifierRepairLoop(self.engine, model).repair(initial.text)
        return SamplingResult(
            text=repair.text,
            valid=repair.valid,
            steps=initial.steps,
            dead_end_prefixes=initial.dead_end_prefixes,
            latency_ms=initial.latency_ms,
            repair_attempts=repair.attempts,
        )

    def _summarize(
        self,
        strategy: str,
        results: list[SamplingResult],
        baseline_latency_ms: float,
    ) -> BenchmarkResult:
        return BenchmarkResult(
            strategy=strategy,
            validity_rate=mean(1.0 if result.valid else 0.0 for result in results),
            repair_attempts=mean(result.repair_attempts for result in results),
            average_generation_steps=mean(result.steps for result in results),
            dead_end_prefix_rate=mean(1.0 if result.dead_end_prefixes else 0.0 for result in results),
            latency_overhead_ms=mean(result.latency_ms for result in results) - baseline_latency_ms,
            examples=tuple(result.text for result in results[:3]),
        )
