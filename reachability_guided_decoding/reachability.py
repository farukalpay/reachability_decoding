"""Bounded reachability analysis for CFG-constrained prefixes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .grammar import Grammar, Nonterminal, Production, Symbol, Terminal


@dataclass(frozen=True, slots=True)
class ReachabilityLimits:
    """Search limits for bounded CFG frontier expansion."""

    max_states: int = 4_000
    max_expansions: int = 12_000
    max_stack_depth: int = 48


@dataclass(frozen=True, slots=True)
class PrefixStatus:
    """Reachability result for a partial emitted string."""

    prefix: str
    reachable: bool
    complete: bool
    next_terminals: tuple[str, ...]
    active_productions: tuple[Production, ...]
    explored_states: int
    expansions: int
    truncated: bool

    @property
    def dead_end(self) -> bool:
        return not self.reachable


@dataclass(frozen=True, slots=True)
class _State:
    stack: tuple[Symbol, ...]
    offset: int
    production_names: frozenset[str]


class ReachabilityEngine:
    """Analyze whether prefixes remain extendable to grammar-valid strings.

    The engine performs a bounded breadth-first exploration over sentential
    forms. For grammars and prefixes that fit within the limits, the result is
    exact. For highly recursive or left-recursive grammars, ``truncated=True``
    means the result is conservative and should be interpreted as an analysis
    budget limit rather than a proof of unreachability.
    """

    def __init__(self, grammar: Grammar, limits: ReachabilityLimits | None = None) -> None:
        self.grammar = grammar
        self.limits = limits or ReachabilityLimits()
        self._by_lhs = grammar.by_lhs()
        self._production_by_name = {production.name: production for production in grammar.productions}
        self._nullable = self._compute_nullable()
        self._first = self._compute_first_sets()

    def status(self, prefix: str) -> PrefixStatus:
        """Return reachability, completion, and next-terminal information."""

        if prefix == "":
            next_terminals = tuple(sorted(self._first.get(self.grammar.start, ()), key=lambda value: (len(value), value)))
            complete = self.grammar.start in self._nullable
            return PrefixStatus(
                prefix=prefix,
                reachable=complete or bool(next_terminals),
                complete=complete,
                next_terminals=next_terminals,
                active_productions=self._frontier_productions(self.grammar.start),
                explored_states=0,
                expansions=0,
                truncated=False,
            )

        initial = _State(
            stack=(Nonterminal(self.grammar.start),),
            offset=0,
            production_names=frozenset(),
        )
        queue: list[_State] = [initial]
        seen: set[tuple[int, tuple[str, ...]]] = {self._state_shape(initial)}
        frontier: dict[tuple[int, tuple[str, ...]], _State] = {}
        explored_states = 0
        expansions = 0
        truncated = False

        while queue:
            if explored_states >= self.limits.max_states or expansions >= self.limits.max_expansions:
                truncated = True
                break

            state = queue.pop(0)
            explored_states += 1
            closure = self._close_nonterminals(
                state,
                self.limits.max_expansions - expansions,
                prefix[state.offset :],
            )
            expansions += closure.expansions
            truncated = truncated or closure.truncated

            for closed in closure.states:
                if closed.offset == len(prefix):
                    self._merge(frontier, closed)
                    continue

                top = closed.stack[0] if closed.stack else None
                if not isinstance(top, Terminal):
                    continue

                remaining = prefix[closed.offset :]
                if remaining.startswith(top.value):
                    candidate = _State(
                        stack=closed.stack[1:],
                        offset=closed.offset + len(top.value),
                        production_names=closed.production_names,
                    )
                    if self._sequence_can_match_prefix(candidate.stack, prefix[candidate.offset :]):
                        self._enqueue(candidate, queue, seen)
                elif top.value.startswith(remaining):
                    self._merge(frontier, closed)

        next_terminals = self._next_terminals(frontier.values())
        active_productions = self._active_productions(frontier.values())
        complete = any(not state.stack and state.offset == len(prefix) for state in frontier.values())

        return PrefixStatus(
            prefix=prefix,
            reachable=bool(frontier),
            complete=complete,
            next_terminals=next_terminals,
            active_productions=active_productions,
            explored_states=explored_states,
            expansions=expansions,
            truncated=truncated,
        )

    def is_reachable(self, prefix: str) -> bool:
        """Return whether at least one valid completion remains reachable."""

        return self.status(prefix).reachable

    def is_complete(self, candidate: str) -> bool:
        """Return whether the string is a complete grammar member."""

        return self.status(candidate).complete

    def allowed_terminals(self, prefix: str, candidates: Iterable[str] | None = None) -> tuple[str, ...]:
        """Filter candidate terminal emissions by reachability."""

        values = tuple(candidates) if candidates is not None else self.grammar.terminals
        allowed = [value for value in values if self.status(prefix + value).reachable]
        return tuple(allowed)

    def _close_nonterminals(self, initial: _State, budget: int, remaining_prefix: str) -> "_Closure":
        queue: list[_State] = [initial]
        seen: set[tuple[int, tuple[str, ...]]] = {self._state_shape(initial)}
        closed: dict[tuple[int, tuple[str, ...]], _State] = {}
        expansions = 0
        truncated = False

        while queue:
            if expansions >= budget:
                truncated = True
                break

            state = queue.pop(0)
            top = state.stack[0] if state.stack else None
            if not isinstance(top, Nonterminal):
                self._merge(closed, state)
                continue

            for production in self._by_lhs.get(top.name, ()):
                if expansions >= budget:
                    truncated = True
                    break
                next_stack = production.rhs + state.stack[1:]
                if not self._sequence_can_match_prefix(next_stack, remaining_prefix):
                    continue
                if len(next_stack) > self.limits.max_stack_depth:
                    truncated = True
                    continue
                expansions += 1
                candidate = _State(
                    stack=next_stack,
                    offset=state.offset,
                    production_names=frozenset((*state.production_names, production.name)),
                )
                self._enqueue(candidate, queue, seen)

        return _Closure(states=tuple(closed.values()), expansions=expansions, truncated=truncated)

    def _compute_nullable(self) -> set[str]:
        nullable: set[str] = set()
        changed = True

        while changed:
            changed = False
            for production in self.grammar.productions:
                if production.lhs in nullable:
                    continue
                if not production.rhs or all(
                    isinstance(symbol, Nonterminal) and symbol.name in nullable
                    for symbol in production.rhs
                ):
                    nullable.add(production.lhs)
                    changed = True

        return nullable

    def _compute_first_sets(self) -> dict[str, set[str]]:
        first: dict[str, set[str]] = {nonterminal: set() for nonterminal in self.grammar.nonterminals}
        changed = True

        while changed:
            changed = False
            for production in self.grammar.productions:
                target = first.setdefault(production.lhs, set())
                before = len(target)
                target.update(self._first_for_sequence(production.rhs, first))
                changed = changed or len(target) != before

        return first

    def _first_for_sequence(self, sequence: tuple[Symbol, ...], first: dict[str, set[str]]) -> set[str]:
        values: set[str] = set()
        for symbol in sequence:
            if isinstance(symbol, Terminal):
                values.add(symbol.value)
                return values
            values.update(first.get(symbol.name, set()))
            if symbol.name not in self._nullable:
                return values
        return values

    def _sequence_can_match_prefix(self, sequence: tuple[Symbol, ...], remaining_prefix: str) -> bool:
        if remaining_prefix == "":
            return True

        for symbol in sequence:
            if isinstance(symbol, Terminal):
                return remaining_prefix.startswith(symbol.value) or symbol.value.startswith(remaining_prefix)

            first = self._first.get(symbol.name, set())
            if any(remaining_prefix.startswith(value) or value.startswith(remaining_prefix) for value in first):
                return True
            if symbol.name not in self._nullable:
                return False

        return False

    def _frontier_productions(self, start: str) -> tuple[Production, ...]:
        visited: set[str] = set()
        queue = [start]
        active: list[Production] = []

        while queue:
            nonterminal = queue.pop(0)
            if nonterminal in visited:
                continue
            visited.add(nonterminal)

            for production in self._by_lhs.get(nonterminal, ()):
                if self._first_for_sequence(production.rhs, self._first) or not production.rhs:
                    active.append(production)
                for symbol in production.rhs:
                    if isinstance(symbol, Terminal):
                        break
                    queue.append(symbol.name)
                    if symbol.name not in self._nullable:
                        break

        return tuple(active)

    def _next_terminals(self, states: Iterable[_State]) -> tuple[str, ...]:
        values = {
            state.stack[0].value
            for state in states
            if state.stack and isinstance(state.stack[0], Terminal)
        }
        return tuple(sorted(values, key=lambda value: (len(value), value)))

    def _active_productions(self, states: Iterable[_State]) -> tuple[Production, ...]:
        names = sorted({name for state in states for name in state.production_names})
        return tuple(self._production_by_name[name] for name in names if name in self._production_by_name)

    def _enqueue(self, state: _State, queue: list[_State], seen: set[tuple[int, tuple[str, ...]]]) -> None:
        shape = self._state_shape(state)
        if shape in seen:
            return
        seen.add(shape)
        queue.append(state)

    def _merge(self, states: dict[tuple[int, tuple[str, ...]], _State], state: _State) -> None:
        shape = self._state_shape(state)
        existing = states.get(shape)
        if existing is None:
            states[shape] = state
            return
        states[shape] = _State(
            stack=existing.stack,
            offset=existing.offset,
            production_names=existing.production_names | state.production_names,
        )

    def _state_shape(self, state: _State) -> tuple[int, tuple[str, ...]]:
        return state.offset, tuple(_symbol_key(symbol) for symbol in state.stack)


@dataclass(frozen=True, slots=True)
class _Closure:
    states: tuple[_State, ...]
    expansions: int
    truncated: bool


def _symbol_key(symbol: Symbol) -> str:
    if isinstance(symbol, Terminal):
        return f"T:{symbol.value}"
    return f"N:{symbol.name}"
