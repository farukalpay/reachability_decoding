"""Sampler interfaces and zero-training mock generation models."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Protocol

from .reachability import PrefixStatus, ReachabilityEngine

EOS = "<EOS>"


class LogitModel(Protocol):
    """Minimal token scoring interface used by samplers."""

    def ranked_tokens(self, prefix: str) -> tuple[tuple[str, float], ...]:
        """Return candidate emitted tokens ranked by descending score."""


@dataclass(frozen=True, slots=True)
class SamplingResult:
    """Generated output and decoding telemetry."""

    text: str
    valid: bool
    steps: int
    dead_end_prefixes: int
    latency_ms: float
    repair_attempts: int = 0
    trace: tuple[PrefixStatus, ...] = ()


class MockLogitModel:
    """Small stochastic model used to demonstrate decoding control.

    It intentionally knows only a token alphabet and a preferred stream. Invalid
    tokens are still scored often enough for unconstrained sampling to fail.
    """

    def __init__(
        self,
        tokens: tuple[str, ...],
        preferred: tuple[str, ...],
        noise_tokens: tuple[str, ...] = ("?", "}", "(", "bad"),
        seed: int = 7,
    ) -> None:
        self.tokens = tuple(dict.fromkeys((*tokens, *noise_tokens, EOS)))
        self.preferred = preferred
        self._random = random.Random(seed)

    def ranked_tokens(self, prefix: str) -> tuple[tuple[str, float], ...]:
        index = self._position(prefix)
        target = self.preferred[index] if index < len(self.preferred) else EOS
        scored: list[tuple[str, float]] = []

        for token in self.tokens:
            base = (
                0.72 + self._random.uniform(0.0, 0.18)
                if token == target
                else self._random.uniform(0.0, 1.0)
            )
            if token == EOS and index < len(self.preferred):
                base *= 0.25
            scored.append((token, base))

        return tuple(sorted(scored, key=lambda item: item[1], reverse=True))

    def _position(self, prefix: str) -> int:
        cursor = ""
        for index, token in enumerate(self.preferred):
            if cursor == prefix:
                return index
            cursor += token
        return len(self.preferred)


class UnconstrainedSampler:
    """Sampler that trusts the model's top-ranked token."""

    def __init__(self, model: LogitModel, verifier: ReachabilityEngine, max_steps: int = 80) -> None:
        self.model = model
        self.verifier = verifier
        self.max_steps = max_steps

    def generate(self) -> SamplingResult:
        start = time.perf_counter()
        prefix = ""
        dead_ends = 0
        steps = 0

        for steps in range(1, self.max_steps + 1):
            token = self.model.ranked_tokens(prefix)[0][0]
            if token == EOS:
                break
            prefix += token
            if not self.verifier.is_reachable(prefix):
                dead_ends += 1
                break

        latency = (time.perf_counter() - start) * 1_000
        return SamplingResult(
            text=prefix,
            valid=self.verifier.is_complete(prefix),
            steps=steps,
            dead_end_prefixes=dead_ends,
            latency_ms=latency,
        )


class ConstrainedSampler:
    """Sampler that filters model candidates by CFG reachability."""

    def __init__(self, model: LogitModel, engine: ReachabilityEngine, max_steps: int = 80) -> None:
        self.model = model
        self.engine = engine
        self.max_steps = max_steps

    def generate(self) -> SamplingResult:
        start = time.perf_counter()
        prefix = ""
        trace: list[PrefixStatus] = []
        dead_ends = 0
        steps = 0

        for steps in range(1, self.max_steps + 1):
            status = self.engine.status(prefix)
            trace.append(status)
            ranked = self.model.ranked_tokens(prefix)
            allowed = []

            if status.complete:
                allowed.append((EOS, 1.0))

            for token, score in ranked:
                if token == EOS:
                    continue
                if self.engine.status(prefix + token).reachable:
                    allowed.append((token, score))

            if not allowed:
                dead_ends += 1
                break

            token = sorted(allowed, key=lambda item: item[1], reverse=True)[0][0]
            if token == EOS:
                break
            prefix += token

        latency = (time.perf_counter() - start) * 1_000
        return SamplingResult(
            text=prefix,
            valid=self.engine.is_complete(prefix),
            steps=steps,
            dead_end_prefixes=dead_ends,
            latency_ms=latency,
            trace=tuple(trace),
        )
