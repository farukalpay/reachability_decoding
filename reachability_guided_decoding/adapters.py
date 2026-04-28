"""Optional model adapters.

The prototype does not depend on an LLM API. This module defines the boundary
for future local or OpenAI-compatible integrations that can expose ranked token
candidates. Many hosted chat APIs do not expose logits; such adapters should
provide candidate tokens explicitly or use a local model endpoint that can.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from urllib import request


@dataclass(frozen=True, slots=True)
class OpenAICompatibleConfig:
    """Configuration for an OpenAI-compatible candidate endpoint."""

    base_url: str
    model: str
    api_key: str | None = None


class OpenAICompatibleCandidateAdapter:
    """Adapter boundary for endpoints that return ranked token candidates.

    The first implementation accepts an injectable transport so tests and local
    prototypes can exercise the interface without committing to one provider's
    nonstandard logits shape.
    """

    def __init__(
        self,
        config: OpenAICompatibleConfig,
        transport: Callable[[str, dict[str, object]], tuple[tuple[str, float], ...]] | None = None,
    ) -> None:
        self.config = config
        self.transport = transport or self._unsupported_transport

    def ranked_tokens(self, prefix: str) -> tuple[tuple[str, float], ...]:
        payload = {"model": self.config.model, "prefix": prefix}
        return self.transport(prefix, payload)

    def _unsupported_transport(
        self,
        _prefix: str,
        _payload: dict[str, object],
    ) -> tuple[tuple[str, float], ...]:
        raise NotImplementedError(
            "Provide a transport for a local/OpenAI-compatible endpoint that exposes ranked token candidates."
        )


def post_json(url: str, payload: bytes, api_key: str | None = None) -> bytes:
    """Small stdlib helper for future adapter transports."""

    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    req = request.Request(url, data=payload, headers=headers, method="POST")
    with request.urlopen(req, timeout=30) as response:
        return response.read()
