"""Demo grammars and model factories."""

from __future__ import annotations

from dataclasses import dataclass

from .grammar import Grammar, nt
from .sampler import MockLogitModel


@dataclass(frozen=True, slots=True)
class DemoSpec:
    """Runnable grammar demo specification."""

    key: str
    name: str
    grammar: Grammar
    preferred_tokens: tuple[str, ...]
    probe_prefixes: tuple[str, ...]

    def model(self, seed: int = 7) -> MockLogitModel:
        return MockLogitModel(tokens=self.grammar.terminals, preferred=self.preferred_tokens, seed=seed)


def json_object_spec() -> DemoSpec:
    grammar = Grammar.from_rules(
        "object",
        {
            "object": [
                ["{", nt("members"), "}"],
                ["{", "}"],
            ],
            "members": [
                [nt("pair")],
                [nt("pair"), ",", nt("pair")],
            ],
            "pair": [
                ['"id"', ":", nt("int")],
                ['"ok"', ":", nt("bool")],
            ],
            "int": [["0"], ["1"], ["2"]],
            "bool": [["true"], ["false"]],
        },
    )
    return DemoSpec(
        key="json",
        name="JSON object",
        grammar=grammar,
        preferred_tokens=("{", '"id"', ":", "1", "}"),
        probe_prefixes=("", "{", '{"id"', '{"id":', '{"id":1', '{"id":1}', '{"bad"'),
    )


def arithmetic_spec() -> DemoSpec:
    grammar = Grammar.from_rules(
        "expr",
        {
            "expr": [[nt("term"), nt("expr_tail")]],
            "expr_tail": [[], ["+", nt("term"), nt("expr_tail")], ["-", nt("term"), nt("expr_tail")]],
            "term": [[nt("factor"), nt("term_tail")]],
            "term_tail": [[], ["*", nt("factor"), nt("term_tail")]],
            "factor": [["n"], ["(", nt("expr"), ")"]],
        },
    )
    return DemoSpec(
        key="arithmetic",
        name="Arithmetic expression",
        grammar=grammar,
        preferred_tokens=("n", "+", "n", "*", "n"),
        probe_prefixes=("", "n", "n+", "n+n", "n+)", "(n+n)", "n**"),
    )


def dsl_spec() -> DemoSpec:
    grammar = Grammar.from_rules(
        "program",
        {
            "program": [[nt("statement"), ";"]],
            "statement": [
                ["move", "(", nt("axis"), ",", nt("int"), ")"],
                ["set", "(", nt("name"), ",", nt("int"), ")"],
                ["repeat", "(", nt("int"), ")", "{", nt("statement"), ";", "}"],
            ],
            "axis": [["x"], ["y"], ["z"]],
            "name": [["speed"], ["gain"]],
            "int": [["0"], ["1"], ["2"]],
        },
    )
    return DemoSpec(
        key="dsl",
        name="Mini control DSL",
        grammar=grammar,
        preferred_tokens=("move", "(", "x", ",", "2", ")", ";"),
        probe_prefixes=("", "move", "move(", "move(x,", "move(x,2);", "repeat(2){move(x,1);};"),
    )


def all_specs() -> tuple[DemoSpec, ...]:
    return (json_object_spec(), arithmetic_spec(), dsl_spec())


def spec_by_key(key: str) -> DemoSpec:
    for spec in all_specs():
        if spec.key == key:
            return spec
    raise KeyError(f"Unknown demo spec: {key}")
