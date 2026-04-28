"""Verifier and repair loop abstractions."""

from __future__ import annotations

from dataclasses import dataclass

from .reachability import ReachabilityEngine
from .sampler import ConstrainedSampler, LogitModel


@dataclass(frozen=True, slots=True)
class RepairResult:
    """Outcome of verifier-mediated repair."""

    text: str
    valid: bool
    attempts: int


class ExactVerifier:
    """Membership verifier backed by the reachability engine."""

    def __init__(self, engine: ReachabilityEngine) -> None:
        self.engine = engine

    def is_valid(self, text: str) -> bool:
        return self.engine.is_complete(text)


class VerifierRepairLoop:
    """Minimal verifier feedback loop.

    The first version is intentionally conservative: it does not guess a
    topic-specific edit. If the candidate is invalid, it asks the constrained
    sampler for a new member of the grammar and reports one repair attempt.
    """

    def __init__(self, engine: ReachabilityEngine, model: LogitModel, max_attempts: int = 1) -> None:
        self.engine = engine
        self.model = model
        self.max_attempts = max_attempts

    def repair(self, text: str) -> RepairResult:
        if self.engine.is_complete(text):
            return RepairResult(text=text, valid=True, attempts=0)

        if self.max_attempts <= 0:
            return RepairResult(text=text, valid=False, attempts=0)

        regenerated = ConstrainedSampler(self.model, self.engine).generate()
        return RepairResult(text=regenerated.text, valid=regenerated.valid, attempts=1)
