"""Smallest working reachability-guided decoding demo."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reachability_guided_decoding import (
    ConstrainedSampler,
    EarleyRecognizer,
    ReachabilityEngine,
    TokenCandidate,
    json_object_spec,
    mask_token_candidates,
    parse_bnf,
)


def main() -> None:
    spec = json_object_spec()
    engine = ReachabilityEngine(spec.grammar)

    for prefix in spec.probe_prefixes:
        status = engine.status(prefix)
        print(f"{prefix!r:12} reachable={status.reachable} complete={status.complete} next={status.next_terminals}")

    result = ConstrainedSampler(spec.model(seed=11), engine).generate()
    print("\nconstrained generation")
    print(f"text={result.text!r} valid={result.valid} steps={result.steps}")

    mask = mask_token_candidates(
        engine,
        '{"id":',
        (
            TokenCandidate(token_id=0, text="0", score=4.0),
            TokenCandidate(token_id=1, text="1", score=3.0),
            TokenCandidate(token_id=9, text="9", score=2.0),
        ),
    )
    print("\ntokenizer-aware mask")
    print(f"allowed_token_ids={mask.allowed_token_ids} mask_size={mask.mask_size}")

    parsed = parse_bnf('<S> ::= "a" <S> "b" | ε')
    assert parsed.grammar is not None
    earley = EarleyRecognizer(parsed.grammar).recognize(["a", "a"])
    print("\nearley prefix recognizer")
    print(f"accepted={earley.accepted} viable={earley.prefix_viable} next={earley.next_terminals}")


if __name__ == "__main__":
    main()
