"""Reachability-guided decoding experiments over formal grammars."""

from .benchmark import BenchmarkResult, BenchmarkRunner
from .analysis import GrammarAnalysis, analyze_grammar
from .demos import arithmetic_spec, dsl_spec, json_object_spec
from .earley import EarleyItem, EarleyRecognizer, EarleyResult
from .grammar import Grammar, Nonterminal, Production, Symbol, Terminal
from .automaton import DependencyAutomaton, DependencyEdge, build_dependency_automaton
from .parser import ParsedGrammar, ParseDiagnostic, parse_bnf
from .reachability import PrefixStatus, ReachabilityEngine, ReachabilityLimits
from .sampler import ConstrainedSampler, MockLogitModel, SamplingResult, UnconstrainedSampler
from .token_mask import StaticVocabulary, TiktokenVocabulary, TokenCandidate, TokenMaskResult, mask_token_candidates
from .verifier import ExactVerifier, RepairResult, VerifierRepairLoop

__all__ = [
    "BenchmarkResult",
    "BenchmarkRunner",
    "ConstrainedSampler",
    "DependencyAutomaton",
    "DependencyEdge",
    "EarleyItem",
    "EarleyRecognizer",
    "EarleyResult",
    "ExactVerifier",
    "Grammar",
    "GrammarAnalysis",
    "MockLogitModel",
    "Nonterminal",
    "ParsedGrammar",
    "ParseDiagnostic",
    "PrefixStatus",
    "Production",
    "ReachabilityEngine",
    "ReachabilityLimits",
    "RepairResult",
    "SamplingResult",
    "Symbol",
    "StaticVocabulary",
    "Terminal",
    "TiktokenVocabulary",
    "TokenCandidate",
    "TokenMaskResult",
    "UnconstrainedSampler",
    "VerifierRepairLoop",
    "arithmetic_spec",
    "analyze_grammar",
    "build_dependency_automaton",
    "dsl_spec",
    "json_object_spec",
    "mask_token_candidates",
    "parse_bnf",
]
