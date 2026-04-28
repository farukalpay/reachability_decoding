# Contributing

This is a research-engineering prototype. Contributions should preserve the separation between the formal control layer and product-facing UI/API code.

## Development

```bash
npm install
python3 -m unittest discover -s tests
npm run typecheck
npm run lint
```

## Design Rules

- Keep grammar and reachability logic in `reachability_guided_decoding/`.
- Keep FastAPI endpoints thin.
- Do not add provider-specific logic to the reachability engine.
- Prefer explicit diagnostics over silent fallback behavior.
- Mark bounded or approximate analysis as bounded or approximate.

## Before Opening A PR

Run:

```bash
python3 -m unittest discover -s tests
python3 -m compileall -q reachability_guided_decoding backend tests
npm run typecheck
npm run lint
npm run build
```
