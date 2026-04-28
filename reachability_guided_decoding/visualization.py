"""Small visualization helpers for grammars and reachability traces."""

from __future__ import annotations

from .automaton import build_dependency_automaton
from collections import deque

from .grammar import Grammar, Nonterminal, Symbol, Terminal
from .reachability import PrefixStatus


def grammar_to_dot(grammar: Grammar) -> str:
    """Render nonterminal dependencies as Graphviz DOT."""

    lines = ["digraph grammar {", '  rankdir="LR";']
    for production in grammar.productions:
        for symbol in production.rhs:
            if isinstance(symbol, Nonterminal):
                lines.append(f'  "{production.lhs}" -> "{symbol.name}";')
    lines.append("}")
    return "\n".join(lines)


def grammar_dependency_graph(grammar: Grammar) -> dict[str, object]:
    """Return a JSON-friendly nonterminal dependency graph."""

    automaton = build_dependency_automaton(grammar)
    nodes = [
        {
            "id": nonterminal,
            "label": f"<{nonterminal}>",
            "examples": grammar_examples(grammar, nonterminal, limit=3),
        }
        for nonterminal in automaton.states
    ]
    edges = [
        {"id": f"{edge.source}->{edge.target}", "source": edge.source, "target": edge.target, "weight": edge.weight}
        for edge in automaton.edges
    ]
    return {"nodes": nodes, "edges": edges}


def grammar_examples(
    grammar: Grammar,
    start: str | None = None,
    limit: int = 3,
    max_expansions: int = 1_500,
    max_symbols: int = 36,
    max_chars: int = 120,
) -> tuple[str, ...]:
    """Generate a few bounded example strings for a nonterminal."""

    by_lhs = grammar.by_lhs()
    queue: deque[tuple[Symbol, ...]] = deque([(Nonterminal(start or grammar.start),)])
    seen: set[tuple[str, ...]] = set()
    examples: list[str] = []
    expansions = 0

    while queue and len(examples) < limit and expansions < max_expansions:
        symbols = queue.popleft()
        key = tuple(_symbol_key(symbol) for symbol in symbols)
        if key in seen:
            continue
        seen.add(key)

        terminal_text = _terminal_prefix(symbols)
        if len(terminal_text) > max_chars or len(symbols) > max_symbols:
            continue

        nonterminal_index = next(
            (index for index, symbol in enumerate(symbols) if isinstance(symbol, Nonterminal)),
            None,
        )
        if nonterminal_index is None:
            if terminal_text not in examples:
                examples.append(terminal_text)
            continue

        nonterminal = symbols[nonterminal_index]
        assert isinstance(nonterminal, Nonterminal)
        for production in by_lhs.get(nonterminal.name, ()):
            expansions += 1
            queue.append(symbols[:nonterminal_index] + production.rhs + symbols[nonterminal_index + 1 :])

    return tuple(examples)


def completion_examples(grammar: Grammar, prefix: str, limit: int = 3) -> tuple[str, ...]:
    """Return bounded complete strings matching the current prefix."""

    examples = grammar_examples(
        grammar,
        limit=max(limit * 8, 16),
        max_expansions=4_000,
        max_symbols=48,
        max_chars=max(160, len(prefix) + 80),
    )
    matches = [example for example in examples if example.startswith(prefix)]
    if prefix == "":
        matches = [example for example in matches if example]
    return tuple(matches[:limit])


def trace_to_rows(trace: tuple[PrefixStatus, ...]) -> list[dict[str, object]]:
    """Convert sampler reachability trace to JSON-friendly rows."""

    return [
        {
            "prefix": status.prefix,
            "reachable": status.reachable,
            "complete": status.complete,
            "next_terminals": status.next_terminals,
            "explored_states": status.explored_states,
            "truncated": status.truncated,
        }
        for status in trace
    ]


def _terminal_prefix(symbols: tuple[Symbol, ...]) -> str:
    return "".join(symbol.value for symbol in symbols if isinstance(symbol, Terminal))


def _symbol_key(symbol: Symbol) -> str:
    if isinstance(symbol, Terminal):
        return f"T:{symbol.value}"
    return f"N:{symbol.name}"
