"""Grammar representation for reachability-guided decoding.

The representation is intentionally small: terminals are emitted strings,
nonterminals name production groups, and productions hold ordered symbols.
This keeps the package independent of a tokenizer or LLM provider.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class Terminal:
    """A terminal string emitted by the decoder."""

    value: str

    def render(self) -> str:
        return repr(self.value)


@dataclass(frozen=True, slots=True)
class Nonterminal:
    """A nonterminal symbol naming a production group."""

    name: str

    def render(self) -> str:
        return f"<{self.name}>"


Symbol = Terminal | Nonterminal


@dataclass(frozen=True, slots=True)
class Production:
    """One context-free production."""

    lhs: str
    rhs: tuple[Symbol, ...]
    name: str = ""

    def render(self) -> str:
        body = " ".join(symbol.render() for symbol in self.rhs) if self.rhs else "ε"
        return f"<{self.lhs}> ::= {body}"


@dataclass(frozen=True, slots=True)
class Grammar:
    """A context-free grammar with explicit start nonterminal."""

    start: str
    productions: tuple[Production, ...]

    @classmethod
    def from_rules(
        cls,
        start: str,
        rules: Mapping[str, Sequence[Sequence[Symbol | str]]],
    ) -> "Grammar":
        """Construct a grammar from a compact rule mapping.

        Strings are interpreted as terminals. Use :func:`nt` for nonterminals.
        Empty alternatives represent epsilon productions.
        """

        productions: list[Production] = []
        for lhs, alternatives in rules.items():
            for index, alternative in enumerate(alternatives):
                rhs: list[Symbol] = []
                for symbol in alternative:
                    rhs.append(symbol if isinstance(symbol, (Terminal, Nonterminal)) else Terminal(symbol))
                productions.append(Production(lhs=lhs, rhs=tuple(rhs), name=f"{lhs}:{index}"))
        return cls(start=start, productions=tuple(productions))

    @property
    def nonterminals(self) -> tuple[str, ...]:
        defined = dict.fromkeys(production.lhs for production in self.productions)
        return tuple(defined)

    @property
    def terminals(self) -> tuple[str, ...]:
        values = {
            symbol.value
            for production in self.productions
            for symbol in production.rhs
            if isinstance(symbol, Terminal)
        }
        return tuple(sorted(values, key=lambda item: (len(item), item)))

    def by_lhs(self) -> dict[str, tuple[Production, ...]]:
        grouped: dict[str, list[Production]] = {}
        for production in self.productions:
            grouped.setdefault(production.lhs, []).append(production)
        return {lhs: tuple(values) for lhs, values in grouped.items()}

    def render(self) -> str:
        return "\n".join(production.render() for production in self.productions)


def nt(name: str) -> Nonterminal:
    """Create a nonterminal reference."""

    return Nonterminal(name)


def t(value: str) -> Terminal:
    """Create a terminal value."""

    return Terminal(value)


def terminals(values: Iterable[str]) -> list[Terminal]:
    """Create terminal symbols for several emitted strings."""

    return [Terminal(value) for value in values]
