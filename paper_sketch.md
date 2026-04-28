# Paper Sketch: Reachability-Guided Decoding Without Training

## Working Title

Reachability-Guided Decoding: Formal Prefix Control for Structured Generation Without Model Training

## Motivation

Structured generation is often framed as a model capability problem. This prototype tests a different hypothesis: many useful gains can be obtained by controlling the decoding process with formal language constraints, verifier feedback, and prefix reachability analysis, without training or fine-tuning a model.

## Method

Given a context-free grammar, maintain a bounded set of reachable sentential forms for the emitted prefix. At each decoding step:

1. Query a token/logit source for candidate emissions.
2. Append each candidate to the current prefix.
3. Use the reachability engine to reject candidates whose prefix has no valid completion.
4. Select from the remaining candidates.
5. Verify final membership and optionally run a repair loop.

The key distinction from post-hoc validation is that reachability is checked before committing tokens, so invalid branches can be pruned while generation is still controllable.

The prototype now contains two complementary recognizers:

- A bounded string-prefix reachability engine for decoded candidate strings and tokenizer masking.
- An Earley-style token recognizer for parser-theoretic inspection of left-recursive and ambiguous CFGs.

Static grammar analysis computes nullable symbols, FIRST/FOLLOW sets, dependency SCCs, productive/unreachable symbols, and LL(1) conflict hotspots. These are used as inspectable control signals rather than learned classifier labels.

## Claims To Test

- Reachability-guided decoding can raise validity rate relative to unconstrained generation.
- It can reduce dead-end prefix rate by construction under the configured grammar budget.
- It can reduce dependence on post-hoc repair.
- The latency overhead is measurable and can be traded against stronger validity guarantees.
- The same control layer can apply across JSON-like schemas, expression grammars, and domain-specific languages.

## Current Experiments

Implemented demos:

- JSON object generation under a small schema-like CFG
- Arithmetic expression generation under a right-recursive CFG
- Small control DSL generation

Implemented benchmark strategies:

- Unconstrained mock generation
- Post-hoc verifier repair
- Reachability-guided constrained generation

Metrics:

- Validity rate
- Repair attempts
- Average generation steps
- Dead-end prefix rate
- Latency overhead

Additional implemented analysis surfaces:

- Tokenizer-aware candidate masking over decoded token candidates
- Earley chart sizes and admissible token frontiers
- FIRST/FOLLOW and LL(1) conflict diagnostics
- Dependency SCCs for recursive grammar regions

## Limitations

- The bounded reachability engine is still budgeted and can report `truncated=True`.
- The Earley recognizer operates on grammar terminals as atomic tokens; it is not yet a packed parse forest or GLR implementation.
- Tokenizer masking is implemented over supplied decoded token candidates. A caller or adapter must provide logits/candidates from a real model.
- Byte-level token fragments that do not decode to UTF-8 are skipped by the optional `tiktoken` vocabulary helper.
- The benchmark is a toy harness intended to validate the control surface, not make empirical claims about production LLMs.
- Repair is conservative regeneration through the constrained sampler, not a learned or semantic editor.

## Next Extensions

- GLR-style packed parse forest for highly ambiguous grammars.
- Byte-level tokenizer grammar execution.
- JSON Schema to grammar compilation.
- OpenAI-compatible adapter behind the existing `LogitModel` protocol.
- Counterexample logging for invalid generations.
- Larger benchmark suite with grammar families, ambiguity levels, and recursion depth sweeps.
- Visualization of reachable state growth over decoding time.
