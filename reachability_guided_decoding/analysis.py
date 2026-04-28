"""Grammar analysis helpers for API and documentation surfaces."""

from __future__ import annotations

from dataclasses import dataclass, asdict

from .grammar import Grammar, Nonterminal, Production, Symbol, Terminal


@dataclass(frozen=True, slots=True)
class BranchingRow:
    """Branching and FIRST-set summary for one nonterminal."""

    nonterminal: str
    alternatives: int
    first_terminals: tuple[str, ...]
    follow_terminals: tuple[str, ...]
    ll1_conflicts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GrammarAnalysis:
    """JSON-friendly static grammar analysis."""

    start: str
    nonterminal_count: int
    terminal_count: int
    production_count: int
    nonterminals: tuple[str, ...]
    terminals: tuple[str, ...]
    nullable_nonterminals: tuple[str, ...]
    first_sets: dict[str, tuple[str, ...]]
    follow_sets: dict[str, tuple[str, ...]]
    productive_nonterminals: tuple[str, ...]
    unreachable_nonterminals: tuple[str, ...]
    strongly_connected_components: tuple[tuple[str, ...], ...]
    ll1_conflicts: dict[str, tuple[str, ...]]
    directly_recursive_rules: tuple[str, ...]
    indirectly_recursive_nonterminals: tuple[str, ...]
    branching: tuple[BranchingRow, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable dictionary."""

        data = asdict(self)
        data["branching"] = [asdict(row) for row in self.branching]
        return data


def analyze_grammar(grammar: Grammar) -> GrammarAnalysis:
    """Compute reusable grammar-level metrics."""

    nullable = compute_nullable(grammar)
    first_sets = compute_first_sets(grammar, nullable)
    follow_sets = compute_follow_sets(grammar, nullable, first_sets)
    productive = productive_nonterminals(grammar)
    reachable = reachable_nonterminals(grammar)
    dependencies = dependency_map(grammar)
    sccs = tuple(component for component in strongly_connected_components(grammar.nonterminals, dependencies))
    indirect = indirectly_recursive_nonterminals(grammar, dependencies)
    conflicts = ll1_conflicts(grammar, nullable, first_sets, follow_sets)
    direct_rules = tuple(
        production.render()
        for production in grammar.productions
        if any(isinstance(symbol, Nonterminal) and symbol.name == production.lhs for symbol in production.rhs)
    )

    branching = tuple(
        BranchingRow(
            nonterminal=nonterminal,
            alternatives=len(grammar.by_lhs().get(nonterminal, ())),
            first_terminals=tuple(sorted(first_sets.get(nonterminal, set()), key=lambda value: (len(value), value))),
            follow_terminals=tuple(sorted(follow_sets.get(nonterminal, set()), key=lambda value: (len(value), value))),
            ll1_conflicts=conflicts.get(nonterminal, ()),
        )
        for nonterminal in grammar.nonterminals
    )

    return GrammarAnalysis(
        start=grammar.start,
        nonterminal_count=len(grammar.nonterminals),
        terminal_count=len(grammar.terminals),
        production_count=len(grammar.productions),
        nonterminals=grammar.nonterminals,
        terminals=grammar.terminals,
        nullable_nonterminals=tuple(sorted(nullable)),
        first_sets={
            nonterminal: tuple(sorted(values, key=lambda value: (len(value), value)))
            for nonterminal, values in first_sets.items()
        },
        follow_sets={
            nonterminal: tuple(sorted(values, key=lambda value: (len(value), value)))
            for nonterminal, values in follow_sets.items()
        },
        productive_nonterminals=tuple(sorted(productive)),
        unreachable_nonterminals=tuple(sorted(set(grammar.nonterminals) - reachable)),
        strongly_connected_components=sccs,
        ll1_conflicts=conflicts,
        directly_recursive_rules=direct_rules,
        indirectly_recursive_nonterminals=tuple(sorted(indirect)),
        branching=branching,
    )


def compute_nullable(grammar: Grammar) -> set[str]:
    """Compute nullable nonterminals."""

    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            if production.lhs in nullable:
                continue
            if _sequence_nullable(production.rhs, nullable):
                nullable.add(production.lhs)
                changed = True
    return nullable


def compute_first_sets(grammar: Grammar, nullable: set[str] | None = None) -> dict[str, set[str]]:
    """Compute terminal FIRST sets for all nonterminals."""

    nullable_set = nullable if nullable is not None else compute_nullable(grammar)
    first: dict[str, set[str]] = {nonterminal: set() for nonterminal in grammar.nonterminals}
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            target = first.setdefault(production.lhs, set())
            before = len(target)
            target.update(first_for_sequence(production.rhs, first, nullable_set))
            changed = changed or len(target) != before
    return first


def compute_follow_sets(
    grammar: Grammar,
    nullable: set[str] | None = None,
    first_sets: dict[str, set[str]] | None = None,
) -> dict[str, set[str]]:
    """Compute FOLLOW sets using the standard least fixed point equations."""

    nullable_set = nullable if nullable is not None else compute_nullable(grammar)
    first = first_sets if first_sets is not None else compute_first_sets(grammar, nullable_set)
    follow: dict[str, set[str]] = {nonterminal: set() for nonterminal in grammar.nonterminals}
    follow.setdefault(grammar.start, set()).add("$")
    changed = True

    while changed:
        changed = False
        for production in grammar.productions:
            trailer = set(follow.get(production.lhs, set()))
            for symbol in reversed(production.rhs):
                if isinstance(symbol, Terminal):
                    trailer = {symbol.value}
                    continue

                target = follow.setdefault(symbol.name, set())
                before = len(target)
                target.update(trailer)
                changed = changed or len(target) != before

                if symbol.name in nullable_set:
                    trailer = trailer | first.get(symbol.name, set())
                else:
                    trailer = set(first.get(symbol.name, set()))

    return follow


def first_for_sequence(
    sequence: tuple[Symbol, ...],
    first_sets: dict[str, set[str]],
    nullable: set[str],
) -> set[str]:
    """Compute FIRST terminals for a symbol sequence."""

    values: set[str] = set()
    for symbol in sequence:
        if isinstance(symbol, Terminal):
            values.add(symbol.value)
            return values
        values.update(first_sets.get(symbol.name, set()))
        if symbol.name not in nullable:
            return values
    return values


def dependency_map(grammar: Grammar) -> dict[str, set[str]]:
    """Map each nonterminal to referenced nonterminals."""

    dependencies: dict[str, set[str]] = {nonterminal: set() for nonterminal in grammar.nonterminals}
    for production in grammar.productions:
        for symbol in production.rhs:
            if isinstance(symbol, Nonterminal):
                dependencies.setdefault(production.lhs, set()).add(symbol.name)
    return dependencies


def productive_nonterminals(grammar: Grammar) -> set[str]:
    """Return nonterminals that can derive a terminal-only string."""

    productive: set[str] = set()
    changed = True
    while changed:
        changed = False
        for production in grammar.productions:
            if production.lhs in productive:
                continue
            if all(isinstance(symbol, Terminal) or symbol.name in productive for symbol in production.rhs):
                productive.add(production.lhs)
                changed = True
    return productive


def reachable_nonterminals(grammar: Grammar) -> set[str]:
    """Return nonterminals reachable from the start symbol."""

    dependencies = dependency_map(grammar)
    reachable = {grammar.start}
    queue = [grammar.start]
    while queue:
        current = queue.pop(0)
        for target in dependencies.get(current, set()):
            if target not in reachable:
                reachable.add(target)
                queue.append(target)
    return reachable


def ll1_conflicts(
    grammar: Grammar,
    nullable: set[str] | None = None,
    first_sets: dict[str, set[str]] | None = None,
    follow_sets: dict[str, set[str]] | None = None,
) -> dict[str, tuple[str, ...]]:
    """Detect FIRST/FIRST and nullable FIRST/FOLLOW conflicts."""

    nullable_set = nullable if nullable is not None else compute_nullable(grammar)
    first = first_sets if first_sets is not None else compute_first_sets(grammar, nullable_set)
    follow = follow_sets if follow_sets is not None else compute_follow_sets(grammar, nullable_set, first)
    conflicts: dict[str, list[str]] = {}

    for nonterminal, productions in grammar.by_lhs().items():
        seen: dict[str, str] = {}
        rows: list[str] = []
        for production in productions:
            production_first = first_for_sequence(production.rhs, first, nullable_set)
            for terminal in production_first:
                if terminal in seen:
                    rows.append(f"FIRST/FIRST on {terminal!r}: {seen[terminal]} vs {production.render()}")
                else:
                    seen[terminal] = production.render()
            if _sequence_nullable(production.rhs, nullable_set):
                overlap = production_first | follow.get(nonterminal, set())
                for terminal in overlap:
                    if terminal in seen and seen[terminal] != production.render():
                        rows.append(f"nullable FOLLOW conflict on {terminal!r}: {production.render()}")
        if rows:
            conflicts[nonterminal] = tuple(dict.fromkeys(rows))

    return conflicts


def indirectly_recursive_nonterminals(
    grammar: Grammar,
    dependencies: dict[str, set[str]] | None = None,
) -> set[str]:
    """Return nonterminals participating in multi-node dependency cycles."""

    graph = dependencies if dependencies is not None else dependency_map(grammar)
    return {
        nonterminal
        for component in strongly_connected_components(grammar.nonterminals, graph)
        if len(component) > 1
        for nonterminal in component
    }


def _sequence_nullable(sequence: tuple[Symbol, ...], nullable: set[str]) -> bool:
    return not sequence or all(
        isinstance(symbol, Nonterminal) and symbol.name in nullable for symbol in sequence
    )


def strongly_connected_components(
    nodes: tuple[str, ...],
    edges: dict[str, set[str]],
) -> list[tuple[str, ...]]:
    index = 0
    index_by_node: dict[str, int] = {}
    lowlink_by_node: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    components: list[tuple[str, ...]] = []

    def visit(node: str) -> None:
        nonlocal index
        index_by_node[node] = index
        lowlink_by_node[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for target in edges.get(node, set()):
            if target not in index_by_node:
                visit(target)
                lowlink_by_node[node] = min(lowlink_by_node[node], lowlink_by_node[target])
            elif target in on_stack:
                lowlink_by_node[node] = min(lowlink_by_node[node], index_by_node[target])

        if lowlink_by_node[node] == index_by_node[node]:
            component: list[str] = []
            while stack:
                current = stack.pop()
                on_stack.remove(current)
                component.append(current)
                if current == node:
                    break
            components.append(tuple(sorted(component)))

    for node in nodes:
        if node not in index_by_node:
            visit(node)

    return components
