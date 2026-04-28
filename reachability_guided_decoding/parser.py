"""Small BNF parser for editable lab grammars."""

from __future__ import annotations

from dataclasses import dataclass

from .grammar import Grammar, Nonterminal, Production, Symbol, Terminal

EPSILON = {"ε", "epsilon", "eps"}
SEPARATORS = ("::=", "->")


@dataclass(frozen=True, slots=True)
class ParseDiagnostic:
    """Parse diagnostic for a user-provided grammar."""

    line: int | None
    message: str


@dataclass(frozen=True, slots=True)
class ParsedGrammar:
    """Result of parsing editable BNF."""

    grammar: Grammar | None
    diagnostics: tuple[ParseDiagnostic, ...]


def parse_bnf(source: str) -> ParsedGrammar:
    """Parse a compact BNF grammar.

    Supported form:

    ``<expr> ::= <term> | <expr> "+" <term>``

    Terminals may be single-quoted, double-quoted, or bare tokens. Epsilon is
    written as ``ε`` or ``epsilon``.
    """

    raw_rules: list[tuple[str, list[str], int]] = []
    lhs_order: list[str] = []
    lhs_set: set[str] = set()
    diagnostics: list[ParseDiagnostic] = []

    for line_number, line in enumerate(source.splitlines(), start=1):
        stripped = _strip_comment(line).strip()
        if not stripped:
            continue

        production_parts = _split_production(stripped)
        if production_parts is None:
            diagnostics.append(ParseDiagnostic(line_number, "Expected ::= or -> in production."))
            continue

        lhs_raw, rhs_raw = production_parts
        lhs = _normalize_nonterminal(lhs_raw.strip())
        if not lhs:
            diagnostics.append(ParseDiagnostic(line_number, "Missing nonterminal on the left-hand side."))
            continue

        if lhs not in lhs_set:
            lhs_set.add(lhs)
            lhs_order.append(lhs)
        raw_rules.append((lhs, _split_alternatives(rhs_raw), line_number))

    if not raw_rules:
        if diagnostics:
            return ParsedGrammar(grammar=None, diagnostics=tuple(diagnostics))
        return ParsedGrammar(grammar=None, diagnostics=(ParseDiagnostic(None, "No productions found."),))

    productions: list[Production] = []
    for lhs, alternatives, line_number in raw_rules:
        for index, alternative in enumerate(alternatives):
            tokens = _tokenize(alternative, line_number, diagnostics)
            if len(tokens) == 1 and isinstance(tokens[0], Terminal) and tokens[0].value.lower() in EPSILON:
                tokens = []
            productions.append(Production(lhs=lhs, rhs=tuple(tokens), name=f"{lhs}:{line_number}:{index}"))

    if diagnostics:
        return ParsedGrammar(grammar=None, diagnostics=tuple(diagnostics))

    referenced = {
        symbol.name
        for production in productions
        for symbol in production.rhs
        if isinstance(symbol, Nonterminal)
    }
    undefined = sorted(referenced - lhs_set)
    if undefined:
        return ParsedGrammar(
            grammar=None,
            diagnostics=tuple(ParseDiagnostic(None, f"Undefined nonterminal <{name}>.") for name in undefined),
        )

    return ParsedGrammar(grammar=Grammar(start=lhs_order[0], productions=tuple(productions)), diagnostics=())


def _split_production(line: str) -> tuple[str, str] | None:
    quote: str | None = None
    escaped = False
    index = 0

    while index < len(line):
        char = line[index]
        if escaped:
            escaped = False
            index += 1
            continue
        if char == "\\":
            escaped = True
            index += 1
            continue
        if quote:
            if char == quote:
                quote = None
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            index += 1
            continue
        for separator in SEPARATORS:
            if line.startswith(separator, index):
                return line[:index], line[index + len(separator) :]
        index += 1

    return None


def _strip_comment(line: str) -> str:
    quote: str | None = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char == "#":
            return line[:index]
    return line


def _split_alternatives(rhs: str) -> list[str]:
    alternatives: list[str] = []
    quote: str | None = None
    escaped = False
    current: list[str] = []

    for char in rhs:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            current.append(char)
            escaped = True
            continue
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            current.append(char)
            continue
        if char == "|":
            alternatives.append("".join(current).strip())
            current = []
            continue
        current.append(char)

    alternatives.append("".join(current).strip())
    return alternatives


def _tokenize(source: str, line_number: int, diagnostics: list[ParseDiagnostic]) -> list[Symbol]:
    stripped = source.strip()
    if not stripped or stripped.lower() in EPSILON:
        return []

    symbols: list[Symbol] = []
    index = 0
    while index < len(source):
        char = source[index]
        if char.isspace():
            index += 1
            continue

        if char == "<":
            end = source.find(">", index + 1)
            if end == -1:
                diagnostics.append(ParseDiagnostic(line_number, "Unclosed nonterminal reference."))
                return symbols
            name = _normalize_nonterminal(source[index : end + 1])
            if name:
                symbols.append(Nonterminal(name))
            index = end + 1
            continue

        if char in {"'", '"'}:
            token, next_index = _read_quoted(source, index, line_number, diagnostics)
            symbols.append(Terminal(token))
            index = next_index
            continue

        end = index
        while end < len(source) and not source[end].isspace():
            end += 1
        token = source[index:end]
        if token.lower() not in EPSILON:
            symbols.append(Terminal(token))
        index = end

    return symbols


def _read_quoted(
    source: str,
    start: int,
    line_number: int,
    diagnostics: list[ParseDiagnostic],
) -> tuple[str, int]:
    quote = source[start]
    escaped = False
    value: list[str] = []

    for index in range(start + 1, len(source)):
        char = source[index]
        if escaped:
            value.append({"n": "\n", "r": "\r", "t": "\t"}.get(char, char))
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == quote:
            return "".join(value), index + 1
        value.append(char)

    diagnostics.append(ParseDiagnostic(line_number, "Unclosed quoted terminal."))
    return "".join(value), len(source)


def _normalize_nonterminal(raw: str) -> str | None:
    value = raw.strip()
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1].strip()
    return value or None
