# API Reference

Base URL:

```text
http://127.0.0.1:8000
```

All request bodies are JSON.

## Grammar Request Shape

Most endpoints accept:

```json
{
  "spec": "json",
  "grammar_text": "<S> ::= \"a\" <S> \"b\" | ε"
}
```

`grammar_text` is optional. If omitted, `spec` selects a built-in grammar.

## `GET /health`

Returns:

```json
{ "status": "ok" }
```

## `GET /api/specs`

Lists built-in demo grammars and graph data.

## `POST /api/grammar/parse`

Parses a grammar and returns normalized grammar text, terminals, nonterminals, production count, DOT, and graph data.

Error response:

```json
{
  "detail": [
    { "line": 3, "message": "Expected ::= or -> in production." }
  ]
}
```

## `POST /api/grammar/analyze`

Returns parse output plus static analysis:

- nullable nonterminals
- FIRST sets
- FOLLOW sets
- productive nonterminals
- unreachable nonterminals
- strongly connected components
- LL(1) conflict rows
- direct recursive rules
- indirect recursive nonterminals
- branching rows

## `POST /api/prefix`

Request:

```json
{
  "grammar_text": "<S> ::= \"a\" <S> \"b\" | ε",
  "prefix": "aa"
}
```

Returns:

- `reachable`
- `complete`
- `next_terminals`
- active productions
- graph
- static analysis
- example completions

## `POST /api/generate`

Runs mock generation.

```json
{
  "spec": "json",
  "constrained": true,
  "seed": 7
}
```

## `POST /api/repair`

Verifies a candidate and regenerates through the constrained sampler if invalid.

```json
{
  "spec": "json",
  "text": "{\"bad\""
}
```

## `POST /api/benchmark`

Runs the benchmark.

```json
{
  "spec": "json",
  "trials": 24
}
```

## `POST /api/token-mask`

Filters tokenizer/model candidates by prefix reachability.

```json
{
  "spec": "json",
  "prefix": "{\"id\":",
  "candidates": [
    { "token_id": 0, "text": "0", "score": 4.0 },
    { "token_id": 1, "text": "1", "score": 3.0 },
    { "token_id": 9, "text": "9", "score": 2.0 }
  ]
}
```

Returns:

- `allowed_token_ids`
- `mask_size`
- `allowed`
- `blocked`
- current prefix status fields

This endpoint expects decoded tokenizer text. The backend does not call an LLM;
it masks a candidate set supplied by an adapter or client.

## `POST /api/earley/recognize`

Runs the Earley-style token recognizer over grammar terminals as atomic tokens.

```json
{
  "grammar_text": "<S> ::= \"a\" <S> \"b\" | ε",
  "tokens": ["a", "a"]
}
```

Returns:

- `accepted`
- `prefix_viable`
- `next_terminals`
- `chart_sizes`
- `active_items`
