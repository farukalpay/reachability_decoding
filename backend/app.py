"""FastAPI surface for the reachability-guided decoding lab."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from reachability_guided_decoding.analysis import analyze_grammar
from reachability_guided_decoding.benchmark import BenchmarkRunner
from reachability_guided_decoding.demos import all_specs, spec_by_key
from reachability_guided_decoding.earley import EarleyRecognizer
from reachability_guided_decoding.grammar import Grammar
from reachability_guided_decoding.parser import parse_bnf
from reachability_guided_decoding.reachability import ReachabilityEngine, ReachabilityLimits
from reachability_guided_decoding.sampler import ConstrainedSampler, MockLogitModel, UnconstrainedSampler
from reachability_guided_decoding.token_mask import TokenCandidate, mask_token_candidates
from reachability_guided_decoding.verifier import VerifierRepairLoop
from reachability_guided_decoding.visualization import completion_examples, grammar_dependency_graph, grammar_to_dot


class GrammarRequest(BaseModel):
    spec: str = "json"
    grammar_text: str | None = None


class PrefixRequest(GrammarRequest):
    prefix: str = ""


class GenerateRequest(GrammarRequest):
    constrained: bool = True
    seed: int = 7


class RepairRequest(GrammarRequest):
    text: str
    seed: int = 7


class BenchmarkRequest(GrammarRequest):
    trials: int = 20


class TokenCandidateRequest(BaseModel):
    token_id: int
    text: str
    score: float = 0.0


class TokenMaskRequest(PrefixRequest):
    candidates: list[TokenCandidateRequest]


class EarleyRequest(GrammarRequest):
    tokens: list[str] = []


app = FastAPI(title="Reachability-Guided Decoding Lab", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/specs")
def specs() -> dict[str, object]:
    return {
        "specs": [
            {
                "key": spec.key,
                "name": spec.name,
                "grammar": spec.grammar.render(),
                "terminals": spec.grammar.terminals,
                "probe_prefixes": spec.probe_prefixes,
                "dot": grammar_to_dot(spec.grammar),
                "graph": grammar_dependency_graph(spec.grammar),
            }
            for spec in all_specs()
        ]
    }


@app.post("/api/grammar/parse")
def parse_grammar(request: GrammarRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    return _grammar_payload(grammar)


@app.post("/api/grammar/analyze")
def analyze(request: GrammarRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    return {
        **_grammar_payload(grammar),
        "analysis": analyze_grammar(grammar).to_dict(),
    }


@app.post("/api/prefix")
def prefix_status(request: PrefixRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    status = ReachabilityEngine(grammar).status(request.prefix)
    return {
        "prefix": status.prefix,
        "reachable": status.reachable,
        "complete": status.complete,
        "dead_end": status.dead_end,
        "next_terminals": status.next_terminals,
        "active_productions": [production.render() for production in status.active_productions],
        "explored_states": status.explored_states,
        "expansions": status.expansions,
        "truncated": status.truncated,
        "grammar": grammar.render(),
        "graph": grammar_dependency_graph(grammar),
        "example_completions": completion_examples(grammar, request.prefix),
        "analysis": analyze_grammar(grammar).to_dict(),
    }


@app.post("/api/generate")
def generate(request: GenerateRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    spec = None if request.grammar_text else spec_by_key(request.spec)
    engine = ReachabilityEngine(grammar, limits=ReachabilityLimits())
    model = spec.model(seed=request.seed) if spec else MockLogitModel(
        tokens=grammar.terminals,
        preferred=(),
        seed=request.seed,
    )
    sampler = (
        ConstrainedSampler(model, engine)
        if request.constrained
        else UnconstrainedSampler(model, engine)
    )
    result = sampler.generate()
    return {
        "text": result.text,
        "valid": result.valid,
        "steps": result.steps,
        "dead_end_prefixes": result.dead_end_prefixes,
        "latency_ms": result.latency_ms,
        "repair_attempts": result.repair_attempts,
        "trace": [
            {
                "prefix": status.prefix,
                "next_terminals": status.next_terminals,
                "complete": status.complete,
                "explored_states": status.explored_states,
                "truncated": status.truncated,
            }
            for status in result.trace
        ],
    }


@app.post("/api/repair")
def repair(request: RepairRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    spec = None if request.grammar_text else spec_by_key(request.spec)
    engine = ReachabilityEngine(grammar)
    model = spec.model(seed=request.seed) if spec else MockLogitModel(
        tokens=grammar.terminals,
        preferred=(),
        seed=request.seed,
    )
    result = VerifierRepairLoop(engine, model).repair(request.text)
    return {
        "text": result.text,
        "valid": result.valid,
        "attempts": result.attempts,
    }


@app.post("/api/benchmark")
def benchmark(request: BenchmarkRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    trials = max(1, min(request.trials, 100))
    engine = ReachabilityEngine(grammar)
    if request.grammar_text:
        model_factory = lambda seed: MockLogitModel(tokens=grammar.terminals, preferred=(), seed=seed)
    else:
        model_factory = spec_by_key(request.spec).model
    runner = BenchmarkRunner(engine=engine, model_factory=model_factory, trials=trials)
    return {
        "results": [asdict(result) for result in runner.run()],
        "trials": trials,
    }


@app.post("/api/token-mask")
def token_mask(request: TokenMaskRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    engine = ReachabilityEngine(grammar)
    candidates = [
        TokenCandidate(token_id=candidate.token_id, text=candidate.text, score=candidate.score)
        for candidate in request.candidates
    ]
    result = mask_token_candidates(engine, request.prefix, candidates)
    return {
        "prefix": result.prefix,
        "prefix_reachable": result.prefix_reachable,
        "prefix_complete": result.prefix_complete,
        "next_terminals": result.next_terminals,
        "allowed_token_ids": result.allowed_token_ids,
        "mask_size": result.mask_size,
        "allowed": [asdict(candidate) for candidate in result.allowed],
        "blocked": [asdict(candidate) for candidate in result.blocked],
    }


@app.post("/api/earley/recognize")
def earley_recognize(request: EarleyRequest) -> dict[str, object]:
    grammar = _resolve_grammar(request.spec, request.grammar_text)
    result = EarleyRecognizer(grammar).recognize(request.tokens)
    return asdict(result)


def _resolve_grammar(spec_key: str, grammar_text: str | None) -> Grammar:
    if grammar_text is None:
        return spec_by_key(spec_key).grammar

    parsed = parse_bnf(grammar_text)
    if parsed.grammar is None:
        detail = [
            {"line": diagnostic.line, "message": diagnostic.message}
            for diagnostic in parsed.diagnostics
        ]
        raise HTTPException(status_code=422, detail=detail)
    return parsed.grammar


def _grammar_payload(grammar: Grammar) -> dict[str, object]:
    return {
        "grammar": grammar.render(),
        "start": grammar.start,
        "terminals": grammar.terminals,
        "nonterminals": grammar.nonterminals,
        "production_count": len(grammar.productions),
        "graph": grammar_dependency_graph(grammar),
        "dot": grammar_to_dot(grammar),
    }
