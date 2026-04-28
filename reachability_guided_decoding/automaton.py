"""Automaton-style grammar dependency construction.

This is not yet the prefix recognizer. It is the first structural automaton
layer used by visualization, diagnostics, and future parser-state analysis.
"""

from __future__ import annotations

from dataclasses import dataclass

from .grammar import Grammar, Nonterminal


@dataclass(frozen=True, slots=True)
class DependencyEdge:
    """Directed dependency between nonterminals."""

    source: str
    target: str
    weight: int


@dataclass(frozen=True, slots=True)
class DependencyAutomaton:
    """Compact graph of nonterminal reachability through productions."""

    states: tuple[str, ...]
    edges: tuple[DependencyEdge, ...]


def build_dependency_automaton(grammar: Grammar) -> DependencyAutomaton:
    """Build a weighted nonterminal dependency graph from a grammar."""

    weights: dict[tuple[str, str], int] = {}
    for production in grammar.productions:
        for symbol in production.rhs:
            if isinstance(symbol, Nonterminal):
                edge = (production.lhs, symbol.name)
                weights[edge] = weights.get(edge, 0) + 1

    edges = tuple(
        DependencyEdge(source=source, target=target, weight=weight)
        for (source, target), weight in sorted(weights.items())
    )
    return DependencyAutomaton(states=grammar.nonterminals, edges=edges)
