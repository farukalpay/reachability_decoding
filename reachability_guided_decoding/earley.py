"""Earley-style token recognizer for context-free grammars."""

from __future__ import annotations

from dataclasses import dataclass

from .grammar import Grammar, Nonterminal, Symbol, Terminal

_AUGMENTED_START = "$accept"


@dataclass(frozen=True, slots=True)
class EarleyItem:
    """One dotted Earley item.

    ``origin`` is the chart position where this item started. ``dot`` marks how
    many symbols in ``rhs`` have already been recognized.
    """

    lhs: str
    rhs: tuple[Symbol, ...]
    dot: int
    origin: int

    @property
    def complete(self) -> bool:
        """Return whether the item has consumed its full right-hand side."""

        return self.dot >= len(self.rhs)

    @property
    def next_symbol(self) -> Symbol | None:
        """Return the next expected symbol, if any."""

        if self.complete:
            return None
        return self.rhs[self.dot]

    def advance(self) -> "EarleyItem":
        """Return the same item after consuming one symbol."""

        return EarleyItem(lhs=self.lhs, rhs=self.rhs, dot=self.dot + 1, origin=self.origin)

    def render(self) -> str:
        """Render the item in a compact debug format."""

        symbols = [symbol.render() for symbol in self.rhs]
        symbols.insert(self.dot, "•")
        body = " ".join(symbols) if symbols else "•"
        return f"<{self.lhs}> ::= {body} [{self.origin}]"


@dataclass(frozen=True, slots=True)
class EarleyResult:
    """Recognition result for a token prefix."""

    tokens: tuple[str, ...]
    accepted: bool
    prefix_viable: bool
    next_terminals: tuple[str, ...]
    chart_sizes: tuple[int, ...]
    active_items: tuple[str, ...]


class EarleyRecognizer:
    """Recognize token sequences with the Earley algorithm.

    This recognizer operates over grammar terminals as atomic tokens. It is
    useful for left-recursive and ambiguous grammars where naive stack
    expansion can hit a bounded search budget. Character/tokenizer masking can
    still use :class:`ReachabilityEngine`; this class gives a parser-theoretic
    companion for token-level experiments.
    """

    def __init__(self, grammar: Grammar) -> None:
        self.grammar = grammar
        self._by_lhs = grammar.by_lhs()
        self._seed = EarleyItem(
            lhs=_AUGMENTED_START,
            rhs=(Nonterminal(grammar.start),),
            dot=0,
            origin=0,
        )

    def recognize(self, tokens: tuple[str, ...] | list[str]) -> EarleyResult:
        """Recognize whether ``tokens`` are a complete or viable prefix."""

        token_tuple = tuple(tokens)
        chart: list[set[EarleyItem]] = [set() for _ in range(len(token_tuple) + 1)]
        chart[0].add(self._seed)

        for index in range(len(token_tuple)):
            self._close_chart(chart, index)
            for item in tuple(chart[index]):
                symbol = item.next_symbol
                if isinstance(symbol, Terminal) and symbol.value == token_tuple[index]:
                    chart[index + 1].add(item.advance())

        self._close_chart(chart, len(token_tuple))
        final_items = chart[len(token_tuple)]
        accepted = EarleyItem(
            lhs=_AUGMENTED_START,
            rhs=(Nonterminal(self.grammar.start),),
            dot=1,
            origin=0,
        ) in final_items
        next_terminals = {
            symbol.value
            for item in final_items
            if isinstance((symbol := item.next_symbol), Terminal)
        }

        return EarleyResult(
            tokens=token_tuple,
            accepted=accepted,
            prefix_viable=bool(final_items),
            next_terminals=tuple(sorted(next_terminals, key=lambda value: (len(value), value))),
            chart_sizes=tuple(len(items) for items in chart),
            active_items=tuple(sorted(item.render() for item in final_items)),
        )

    def _close_chart(self, chart: list[set[EarleyItem]], index: int) -> None:
        agenda = list(chart[index])
        cursor = 0

        while cursor < len(agenda):
            item = agenda[cursor]
            cursor += 1
            symbol = item.next_symbol

            if isinstance(symbol, Nonterminal):
                for production in self._by_lhs.get(symbol.name, ()):
                    self._add(
                        chart[index],
                        agenda,
                        EarleyItem(lhs=production.lhs, rhs=production.rhs, dot=0, origin=index),
                    )
                continue

            if item.complete:
                completed = Nonterminal(item.lhs)
                for origin_item in tuple(chart[item.origin]):
                    if origin_item.next_symbol == completed:
                        self._add(chart[index], agenda, origin_item.advance())

    @staticmethod
    def _add(target: set[EarleyItem], agenda: list[EarleyItem], item: EarleyItem) -> None:
        if item in target:
            return
        target.add(item)
        agenda.append(item)
