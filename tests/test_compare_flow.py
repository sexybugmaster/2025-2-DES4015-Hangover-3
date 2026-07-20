import importlib.util
from pathlib import Path
import unittest

from fastapi import HTTPException
from pydantic import ValidationError


def load_graduation_api():
    module_path = Path(__file__).resolve().parents[1] / "fastapi" / "main.py"
    spec = importlib.util.spec_from_file_location("graduation_fastapi_main", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GraduationCompareFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = load_graduation_api()

    def valid_payload(self):
        return {
            "student": {
                "id": "s1",
                "program": "computer",
                "catalog_year": 2023,
                "flags": {"toeic": 750},
            },
            "completed": {
                "total_credits": 130,
                "courses": [
                    {
                        "code": "INC2033",
                        "credits": 3,
                        "category": "major",
                        "english": True,
                    }
                ],
                "exemptions": [],
            },
            "rules": {"rules": [{"id": "TOTAL_CR", "type": "min_credits", "value": 120}]},
        }

    def compare(self, payload):
        request = self.api.CompareRequest(**payload)
        return self.api.compare(request)

    def test_compare_accepts_valid_payload_and_keeps_response_schema(self):
        result = self.compare(self.valid_payload())

        self.assertTrue(result["pass"])
        self.assertEqual(result["summary"]["earned_credits"], 130.0)
        self.assertEqual(result["summary"]["required_credits"], 120)
        self.assertIn("by_rule", result)
        self.assertIn("todo", result)
        self.assertIn("echo", result)

    def test_compare_returns_failure_details_for_insufficient_credits(self):
        payload = self.valid_payload()
        payload["completed"]["total_credits"] = 90

        result = self.compare(payload)

        self.assertFalse(result["pass"])
        self.assertEqual(result["by_rule"][0]["rule_id"], "TOTAL_CR")
        self.assertEqual(result["by_rule"][0]["missing"], 30.0)

    def test_compare_rejects_missing_required_payload_fields(self):
        payload = self.valid_payload()
        payload.pop("student")

        with self.assertRaises(ValidationError):
            self.api.CompareRequest(**payload)

    def test_unknown_rule_type_is_reported_in_response(self):
        payload = self.valid_payload()
        payload["rules"] = {"rules": [{"id": "UNKNOWN", "type": "not_supported"}]}

        result = self.compare(payload)

        self.assertFalse(result["pass"])
        self.assertEqual(result["by_rule"][0]["rule_id"], "UNKNOWN")
        self.assertIn("unknown type", result["by_rule"][0]["error"])

    def test_recommend_without_openai_returns_service_unavailable(self):
        original_client = self.api.client
        self.api.client = None
        request = self.api.RecommendRequest(
            taken_courses=["INC2033"],
            keywords="backend",
            all_courses=["INC2028"],
        )
        try:
            with self.assertRaises(HTTPException) as context:
                self.api.recommend_any(request)
        finally:
            self.api.client = original_client

        self.assertEqual(context.exception.status_code, 503)
        self.assertIn("OPENAI_API_KEY", context.exception.detail)


if __name__ == "__main__":
    unittest.main()
