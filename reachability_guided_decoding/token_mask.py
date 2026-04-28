"""Tokenizer-aware candidate masking for reachability-guided decoding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol

from .reachability import ReachabilityEngine


@dataclass(frozen=True, slots=True)
class TokenCandidate:
    """One tokenizer candidate surfaced by a model adapter."""

    token_id: int
    text: str
    score: float = 0.0


@dataclass(frozen=True, slots=True)
class TokenMaskResult:
    """Masking result for one prefix and a finite candidate set."""

    prefix: str
    prefix_reachable: bool
    prefix_complete: bool
    next_terminals: tuple[str, ...]
    allowed: tuple[TokenCandidate, ...]
    blocked: tuple[TokenCandidate, ...]

    @property
    def allowed_token_ids(self) -> tuple[int, ...]:
        """Return token ids that remain admissible after reachability filtering."""

        return tuple(candidate.token_id for candidate in self.allowed)

    @property
    def mask_size(self) -> int:
        """Return the number of admissible tokenizer candidates."""

        return len(self.allowed)


class CandidateProvider(Protocol):
    """Adapter protocol for model/tokenizer candidate providers."""

    def candidates(self, prefix: str) -> Iterable[TokenCandidate]:
        """Return candidate tokens for the current decoded prefix."""


@dataclass(frozen=True, slots=True)
class StaticVocabulary:
    """Small inspectable vocabulary provider used by examples and tests."""

    tokens: tuple[TokenCandidate, ...]

    @classmethod
    def from_mapping(cls, values: dict[int, str]) -> "StaticVocabulary":
        """Build a vocabulary from ``token_id -> decoded text``."""

        return cls(tuple(TokenCandidate(token_id=token_id, text=text) for token_id, text in values.items()))

    def candidates(self, prefix: str) -> tuple[TokenCandidate, ...]:
        """Return all static candidates regardless of prefix."""

        return self.tokens


class TiktokenVocabulary:
    """Optional vocabulary provider backed by a ``tiktoken`` encoding.

    The core package does not require ``tiktoken``. Install the optional
    tokenizer extra before constructing this class. Non-UTF-8 byte tokens are
    skipped because the current grammar layer operates on decoded Python
    strings; byte-level grammar execution is a future extension.
    """

    def __init__(self, encoding_name: str = "cl100k_base", token_ids: Iterable[int] | None = None) -> None:
        try:
            import tiktoken
        except ImportError as exc:
            raise ImportError(
                "TiktokenVocabulary requires the optional tokenizer dependency: "
                "pip install 'reachability-guided-decoding-lab[tokenizers]'"
            ) from exc

        self._encoding = tiktoken.get_encoding(encoding_name)
        self._token_ids = tuple(token_ids) if token_ids is not None else tuple(range(self._encoding.n_vocab))

    def candidates(self, prefix: str) -> tuple[TokenCandidate, ...]:
        """Decode tokenizer ids into text candidates."""

        candidates: list[TokenCandidate] = []
        for token_id in self._token_ids:
            try:
                raw = self._encoding.decode_single_token_bytes(token_id)
                text = raw.decode("utf-8")
            except (KeyError, UnicodeDecodeError):
                continue
            if text:
                candidates.append(TokenCandidate(token_id=token_id, text=text))
        return tuple(candidates)


def mask_token_candidates(
    engine: ReachabilityEngine,
    prefix: str,
    candidates: Iterable[TokenCandidate],
) -> TokenMaskResult:
    """Filter tokenizer candidates by whether they preserve reachability.

    Candidate text is concatenated to the decoded prefix exactly as a tokenizer
    adapter supplies it. This supports multi-character and multi-terminal tokens
    such as ``{"id":``; the grammar engine decides whether the resulting string
    still has at least one valid completion.
    """

    prefix_status = engine.status(prefix)
    allowed: list[TokenCandidate] = []
    blocked: list[TokenCandidate] = []

    for candidate in candidates:
        if candidate.text == "":
            blocked.append(candidate)
            continue
        candidate_status = engine.status(prefix + candidate.text)
        if candidate_status.reachable:
            allowed.append(candidate)
        else:
            blocked.append(candidate)

    return TokenMaskResult(
        prefix=prefix,
        prefix_reachable=prefix_status.reachable,
        prefix_complete=prefix_status.complete,
        next_terminals=prefix_status.next_terminals,
        allowed=tuple(allowed),
        blocked=tuple(blocked),
    )
