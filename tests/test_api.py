import unittest

from fastapi.testclient import TestClient

from backend.app import app


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_parse_custom_grammar(self) -> None:
        response = self.client.post(
            "/api/grammar/parse",
            json={"grammar_text": '<S> ::= "a" <S> "b" | ε'},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["start"], "S")
        self.assertEqual(payload["production_count"], 2)
        self.assertEqual(payload["graph"]["nodes"][0]["id"], "S")

    def test_analyze_reports_nullable_and_first_sets(self) -> None:
        response = self.client.post(
            "/api/grammar/analyze",
            json={"grammar_text": '<S> ::= "a" <S> "b" | ε'},
        )

        self.assertEqual(response.status_code, 200)
        analysis = response.json()["analysis"]
        self.assertIn("S", analysis["nullable_nonterminals"])
        self.assertEqual(analysis["first_sets"]["S"], ["a"])

    def test_parse_error_is_structured(self) -> None:
        response = self.client.post(
            "/api/grammar/parse",
            json={"grammar_text": "<S> 'a'"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["line"], 1)

    def test_repair_endpoint_returns_valid_text(self) -> None:
        response = self.client.post(
            "/api/repair",
            json={"spec": "json", "text": '{"bad"'},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["attempts"], 1)

    def test_token_mask_endpoint_filters_candidate_tokens(self) -> None:
        response = self.client.post(
            "/api/token-mask",
            json={
                "spec": "json",
                "prefix": '{"id":',
                "candidates": [
                    {"token_id": 0, "text": "0", "score": 4.0},
                    {"token_id": 1, "text": "1", "score": 3.0},
                    {"token_id": 9, "text": "9", "score": 2.0},
                ],
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["allowed_token_ids"], [0, 1])
        self.assertEqual(payload["mask_size"], 2)

    def test_earley_endpoint_recognizes_token_prefixes(self) -> None:
        response = self.client.post(
            "/api/earley/recognize",
            json={
                "grammar_text": '<S> ::= "a" <S> "b" | ε',
                "tokens": ["a", "a"],
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["accepted"])
        self.assertTrue(payload["prefix_viable"])
        self.assertEqual(set(payload["next_terminals"]), {"a", "b"})


if __name__ == "__main__":
    unittest.main()
