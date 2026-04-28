# Roadmap

## Done

- Editable BNF parser with diagnostics
- CFG grammar object
- Prefix reachability engine
- FIRST/nullable shortcut for large nullable grammars
- Mock constrained sampler
- Verifier and repair loop
- FastAPI API surface
- Next.js workbench UI
- Benchmark harness
- Tokenizer-aware masking over decoded token candidates
- Earley-style token recognizer for left-recursive and ambiguous CFGs
- FOLLOW sets, productivity, reachability, SCC, and LL(1) conflict analysis
- Unit tests and API tests

## Near Term

- Add column-level parser diagnostics
- Add grammar normalization and unused-rule rewrite plans
- Add bounded counterexample traces for dead prefixes
- Add frontend API panel with raw request/response inspection
- Surface tokenizer mask and Earley chart inspection in the workbench
- Add downloadable benchmark JSON reports

## Research Extensions

- GLR-style handling for highly ambiguous grammars
- JSON Schema to CFG compiler
- Local model adapter with ranked candidate tokens
- Grammar stress suite with recursion and ambiguity sweeps
- Byte-level tokenizer grammar execution for non-UTF-8 token fragments

## Production Extensions

- Persistent benchmark runs
- CI workflow
- Package publishing metadata
- Versioned API schemas
- Full documentation site
