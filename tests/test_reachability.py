import unittest

from reachability_guided_decoding import (
    BenchmarkRunner,
    ConstrainedSampler,
    EarleyRecognizer,
    ReachabilityEngine,
    TokenCandidate,
    analyze_grammar,
    arithmetic_spec,
    dsl_spec,
    json_object_spec,
    mask_token_candidates,
    parse_bnf,
)


class ReachabilityTests(unittest.TestCase):
    def test_json_prefix_reachability(self) -> None:
        spec = json_object_spec()
        engine = ReachabilityEngine(spec.grammar)

        self.assertTrue(engine.status('{"id":').reachable)
        self.assertTrue(engine.status('{"id":1}').complete)
        self.assertFalse(engine.status('{"bad"').reachable)

    def test_arithmetic_prefix_reachability(self) -> None:
        spec = arithmetic_spec()
        engine = ReachabilityEngine(spec.grammar)

        self.assertTrue(engine.status("n+").reachable)
        self.assertTrue(engine.status("n+n").complete)
        self.assertFalse(engine.status("n+)").reachable)

    def test_dsl_prefix_reachability(self) -> None:
        spec = dsl_spec()
        engine = ReachabilityEngine(spec.grammar)

        self.assertTrue(engine.status("move(x,").reachable)
        self.assertTrue(engine.status("move(x,2);").complete)
        self.assertFalse(engine.status("jump(").reachable)

    def test_constrained_sampler_returns_valid_member(self) -> None:
        spec = json_object_spec()
        engine = ReachabilityEngine(spec.grammar)
        result = ConstrainedSampler(spec.model(seed=4), engine).generate()

        self.assertTrue(result.valid)
        self.assertTrue(engine.is_complete(result.text))

    def test_benchmark_reports_three_strategies(self) -> None:
        spec = json_object_spec()
        engine = ReachabilityEngine(spec.grammar)
        results = BenchmarkRunner(engine, spec.model, trials=4).run()

        self.assertEqual([result.strategy for result in results], [
            "unconstrained",
            "post_hoc_repair",
            "reachability_guided",
        ])

    def test_editable_bnf_parser_feeds_reachability(self) -> None:
        parsed = parse_bnf('<S> ::= "a" <S> "b" | ε')

        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        engine = ReachabilityEngine(parsed.grammar)
        self.assertTrue(engine.status("aa").reachable)
        self.assertTrue(engine.status("aabb").complete)
        self.assertFalse(engine.status("abb").reachable)

    def test_parser_keeps_quoted_operators_as_terminals(self) -> None:
        parsed = parse_bnf(
            "\n".join(
                [
                    "<S> ::= <arrow> <lte> <pipe>",
                    "<arrow> ::= '->'",
                    "<lte> ::= '<='",
                    "<pipe> ::= '|'",
                ]
            )
        )

        self.assertEqual(parsed.diagnostics, ())
        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        engine = ReachabilityEngine(parsed.grammar)
        self.assertTrue(engine.status("-><=").reachable)
        self.assertTrue(engine.status("-><=|").complete)

    def test_large_nullable_frontier_uses_first_set_without_blowing_budget(self) -> None:
        parsed = parse_bnf(
            "\n".join(
                [
                    "<program> ::= <top-list>",
                    "<top-list> ::= <top> <top-list>",
                    "<top-list> ::= ε",
                    "<top> ::= <module-decl>",
                    "<top> ::= <transition-decl>",
                    "<module-decl> ::= 'module' <id> ';'",
                    "<transition-decl> ::= 'transition' <id> ':' <id> '->' <id> ';'",
                    "<id> ::= IDENT",
                ]
            )
        )

        self.assertEqual(parsed.diagnostics, ())
        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        status = ReachabilityEngine(parsed.grammar).status("")
        self.assertTrue(status.reachable)
        self.assertIn("module", status.next_terminals)
        self.assertIn("transition", status.next_terminals)
        self.assertFalse(status.truncated)

    def test_analysis_reports_follow_conflicts_and_cycles(self) -> None:
        parsed = parse_bnf(
            "\n".join(
                [
                    '<S> ::= <A> "z" | <R>',
                    '<A> ::= "x" | "x" "y" | ε',
                    '<R> ::= <Q> | "r"',
                    '<Q> ::= <R> | "q"',
                    '<U> ::= "u"',
                ]
            )
        )

        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        analysis = analyze_grammar(parsed.grammar)
        self.assertIn("z", analysis.follow_sets["A"])
        self.assertIn("A", analysis.nullable_nonterminals)
        self.assertIn("U", analysis.unreachable_nonterminals)
        self.assertIn(("Q", "R"), analysis.strongly_connected_components)
        self.assertEqual(set(analysis.indirectly_recursive_nonterminals), {"Q", "R"})
        self.assertTrue(any("FIRST/FIRST" in row for row in analysis.ll1_conflicts["A"]))

    def test_token_mask_accepts_multi_character_tokenizer_candidates(self) -> None:
        spec = json_object_spec()
        engine = ReachabilityEngine(spec.grammar)
        candidates = (
            TokenCandidate(token_id=10, text='{"id":'),
            TokenCandidate(token_id=11, text='{"bad"'),
            TokenCandidate(token_id=12, text=""),
        )

        result = mask_token_candidates(engine, "", candidates)

        self.assertEqual(result.allowed_token_ids, (10,))
        self.assertEqual([candidate.token_id for candidate in result.blocked], [11, 12])
        self.assertEqual(result.mask_size, 1)

    def test_token_mask_filters_next_logits_after_prefix(self) -> None:
        spec = json_object_spec()
        engine = ReachabilityEngine(spec.grammar)
        candidates = (
            TokenCandidate(token_id=0, text="0", score=4.0),
            TokenCandidate(token_id=1, text="1", score=3.0),
            TokenCandidate(token_id=9, text="9", score=2.0),
            TokenCandidate(token_id=99, text="}", score=1.0),
        )

        result = mask_token_candidates(engine, '{"id":', candidates)

        self.assertEqual(result.allowed_token_ids, (0, 1))
        self.assertEqual([candidate.token_id for candidate in result.blocked], [9, 99])

    def test_earley_recognizer_handles_left_recursion(self) -> None:
        parsed = parse_bnf(
            "\n".join(
                [
                    '<expr> ::= <expr> "+" <term> | <term>',
                    '<term> ::= "n"',
                ]
            )
        )

        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        recognizer = EarleyRecognizer(parsed.grammar)
        self.assertTrue(recognizer.recognize(["n", "+", "n"]).accepted)
        self.assertFalse(recognizer.recognize(["+", "n"]).prefix_viable)
        partial = recognizer.recognize(["n", "+"])
        self.assertTrue(partial.prefix_viable)
        self.assertEqual(partial.next_terminals, ("n",))

    def test_earley_recognizer_reports_prefix_frontier_for_nested_grammar(self) -> None:
        parsed = parse_bnf('<S> ::= "a" <S> "b" | ε')

        self.assertIsNotNone(parsed.grammar)
        assert parsed.grammar is not None
        recognizer = EarleyRecognizer(parsed.grammar)
        self.assertTrue(recognizer.recognize(["a", "a", "b", "b"]).accepted)
        partial = recognizer.recognize(["a", "a"])
        self.assertTrue(partial.prefix_viable)
        self.assertEqual(set(partial.next_terminals), {"a", "b"})


if __name__ == "__main__":
    unittest.main()
