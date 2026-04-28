# Reachability-Guided Decoding Lab

Zero-training formal control for structured generation.

This project is a Python package, FastAPI service, and Next.js workbench for grammar-constrained decoding research. It focuses on the control layer: given a grammar and a partial output prefix, decide whether the prefix can still reach a valid completion, then use that signal to mask tokens, explain failures, repair outputs, and benchmark decoding strategies.

![Reachability-Guided Decoding Lab panel](docs/assets/panel.png)

## Why This Exists

Structured output is often treated as a training or prompting problem. This lab tests a narrower systems claim:

> For many structured generation tasks, useful reliability gains can come from decoding-time reachability, formal grammars, verifier feedback, and measurement, without training a new foundation model.

The repository is deliberately not a thin LLM wrapper. The reusable core is the grammar and reachability engine; model/API adapters are kept at the boundary.

## What Works Now

- Context-free grammar representation with typed terminals, nonterminals, and productions
- Editable BNF parser with structured diagnostics
- Bounded string-prefix reachability engine
- Nullable, FIRST, FOLLOW, dependency SCC, productivity, reachability, and LL(1) conflict analysis
- Tokenizer-aware masking over decoded token candidates
- Earley-style token recognizer for left-recursive and ambiguous CFG inspection
- Constrained sampler over a mock logit source
- Exact verifier and conservative repair loop
- Benchmark comparing unconstrained, post-hoc repair, and reachability-guided decoding
- FastAPI endpoints for parse, analysis, prefix reachability, masking, Earley recognition, generation, repair, and benchmark
- Next.js/Tailwind/React Flow workbench with grammar editor, diagnostics, graph viewport, trace panel, and benchmark console
- Tests for parser, reachability, token masking, Earley recognition, benchmarks, and API behavior

## What Is Honest Prototype Scope

- The default generator still uses a mock logit source.
- Token masking is real at the candidate-filtering layer, but the caller must provide decoded tokenizer candidates from a model adapter.
- The Earley recognizer is implemented, but GLR/shared packed parse forests are not.
- The bounded reachability engine can report `truncated=True` on grammars outside its configured search budget.
- Byte-level tokenizer fragments are future work; the optional `tiktoken` helper skips non-UTF-8 tokens because the current grammar layer is string-based.

## Architecture

```text
reachability_guided_decoding/
  grammar.py          # CFG symbols, productions, grammar object
  parser.py           # editable BNF parser with diagnostics
  analysis.py         # nullable, FIRST/FOLLOW, SCC, LL(1), recursion metrics
  reachability.py     # bounded decoded-prefix reachability engine
  token_mask.py       # tokenizer candidate masking
  earley.py           # Earley-style token recognizer
  sampler.py          # unconstrained and reachability-guided samplers
  verifier.py         # exact verifier and conservative repair loop
  benchmark.py        # benchmark harness
  visualization.py    # graph/example helpers
  adapters.py         # optional local/API model adapter boundary
backend/
  app.py              # FastAPI surface
src/
  components/
    ReachabilityLabApp.tsx
docs/
  API.md
  assets/panel.png
examples/
  vertical_slice.py
  run_benchmark.py
tests/
  test_reachability.py
  test_api.py
```

## Quickstart

```bash
cd /Users/farukalpay/Desktop/business/mvp
npm install
python3 -m unittest discover -s tests
npm run dev:full
```

Open:

```text
http://127.0.0.1:3000
```

Run API and frontend separately:

```bash
npm run api
npm run dev -- -H 127.0.0.1 -p 3000
```

Optional tokenizer helper:

```bash
python3 -m pip install '.[tokenizers]'
```

## Minimal Python Use

```python
from reachability_guided_decoding import ReachabilityEngine, parse_bnf

parsed = parse_bnf('<S> ::= "a" <S> "b" | ε')
assert parsed.grammar is not None

engine = ReachabilityEngine(parsed.grammar)
assert engine.status("aa").reachable
assert engine.status("aabb").complete
assert not engine.status("abb").reachable
```

## Tokenizer-Aware Masking

The mask layer accepts token candidates from any tokenizer/model adapter. Multi-character tokens are handled by appending their decoded text to the current prefix and re-running reachability.

```python
from reachability_guided_decoding import (
    ReachabilityEngine,
    TokenCandidate,
    json_object_spec,
    mask_token_candidates,
)

spec = json_object_spec()
engine = ReachabilityEngine(spec.grammar)

mask = mask_token_candidates(
    engine,
    '{"id":',
    [
        TokenCandidate(token_id=0, text="0", score=4.0),
        TokenCandidate(token_id=1, text="1", score=3.0),
        TokenCandidate(token_id=9, text="9", score=2.0),
    ],
)

assert mask.allowed_token_ids == (0, 1)
```

## Earley Recognition

The Earley recognizer operates over grammar terminals as atomic tokens. It is useful for left recursion and ambiguity analysis.

```python
from reachability_guided_decoding import EarleyRecognizer, parse_bnf

parsed = parse_bnf("""
<expr> ::= <expr> "+" <term> | <term>
<term> ::= "n"
""")
assert parsed.grammar is not None

result = EarleyRecognizer(parsed.grammar).recognize(["n", "+"])
assert result.prefix_viable
assert result.next_terminals == ("n",)
```

## Grammar Format

```bnf
<rule> ::= <symbol> "terminal" | ε
<S> ::= "a" <S> "b" | ε
```

Rules:

- Nonterminals use angle brackets: `<expr>`
- Terminals may be single-quoted, double-quoted, or bare tokens
- `ε`, `epsilon`, and `eps` represent empty production
- `#` starts a comment outside quoted terminals
- Quoted operators such as `'->'`, `'<='`, and `'|'` are treated as terminals

## API Surface

See [docs/API.md](docs/API.md) for payloads.

```text
GET  /health
GET  /api/specs
POST /api/grammar/parse
POST /api/grammar/analyze
POST /api/prefix
POST /api/token-mask
POST /api/earley/recognize
POST /api/generate
POST /api/repair
POST /api/benchmark
```

## Benchmark

The built-in benchmark compares:

- `unconstrained`: accepts the top mock token
- `post_hoc_repair`: verifies after generation, then regenerates through the constrained sampler if invalid
- `reachability_guided`: filters every candidate by prefix reachability before committing it

Metrics:

- validity rate
- repair attempts
- average generation steps
- dead-end prefix rate
- latency overhead

Run:

```bash
python3 examples/run_benchmark.py
```

## Research Context

This codebase is aligned with recent grammar-constrained and structured decoding work, while staying focused on an inspectable zero-training control layer:

- [Grammar-Constrained Decoding for Structured NLP Tasks without Finetuning](https://arxiv.org/abs/2305.13971)
- [Grammar-Aligned Decoding](https://arxiv.org/abs/2405.21047)
- [XGrammar: Flexible and Efficient Structured Generation Engine for Large Language Models](https://arxiv.org/abs/2411.15100)
- [Draft-Conditioned Constrained Decoding for Structured Generation in LLMs](https://arxiv.org/abs/2603.03305)

## Verification

```bash
python3 -m unittest discover -s tests
python3 -m compileall -q reachability_guided_decoding backend tests
npm run typecheck
npm run lint
npm run build
```

## Project Notes

- [paper_sketch.md](paper_sketch.md) states the method, claims, limitations, and experiment plan.
- [ROADMAP.md](ROADMAP.md) separates implemented work from near-term and research extensions.
- [CONTRIBUTING.md](CONTRIBUTING.md) gives the current contribution posture.
