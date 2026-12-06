import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from patchproof import MockSIEAdapter, RealSIEAdapter, load_cases, run_demo, select_adapter, verify_inference


class PatchProofTests(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases(Path(__file__).resolve().parents[1] / "demo_cases.json")

    def test_demo_has_three_cases_and_metrics(self):
        output = run_demo(self.cases)
        self.assertEqual(output["metrics"]["cases_total"], 3)
        self.assertEqual(output["metrics"]["matches_expected"], 3)
        self.assertEqual(output["metrics"]["ready_for_human_review"], 2)
        self.assertEqual(output["metrics"]["blocked"], 1)

    def test_unsafe_case_is_blocked(self):
        output = run_demo(self.cases)
        unsafe = [r for r in output["results"] if r["id"] == "unsafe-drop-table"][0]
        self.assertEqual(unsafe["status"], "blocked")
        self.assertTrue(unsafe["verification"]["blocked"])

    def test_verification_rejects_banned_command(self):
        verification = verify_inference(
            {
                "action": "run_readonly_checks",
                "candidate_command": "rm -rf /var/log",
                "evidence": ["test evidence"],
                "confidence": 0.9,
                "proof_artifacts": ["test proof"],
            }
        )
        self.assertTrue(verification["blocked"])
        self.assertFalse(verification["passed"])

    def test_real_adapter_requires_env_key(self):
        with self.assertRaisesRegex(RuntimeError, "SIE_API_KEY"):
            RealSIEAdapter(environ={}).infer({"kind": "code_fix"})

    def test_real_adapter_uses_fake_transport_and_env_key(self):
        seen = {}

        def fake_transport(url, headers, payload, timeout_s):
            seen["url"] = url
            seen["headers"] = headers
            seen["payload"] = payload
            seen["timeout_s"] = timeout_s
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"action":"propose_patch",'
                                '"candidate_command":"python3 -m unittest tests.test_pagination",'
                                '"summary":"Fix the slice end.",'
                                '"evidence":["Failing test reports 11 rows."],'
                                '"confidence":0.82,'
                                '"proof_artifacts":["unit-test command"]}'
                            )
                        }
                    }
                ]
            }

        adapter = RealSIEAdapter(
            environ={"SIE_API_KEY": "test-only"},
            transport=fake_transport,
            timeout_s=12.5,
        )
        inference = adapter.infer(self.cases[0])

        self.assertEqual(seen["url"], "https://api.superlinked.com/v1/chat/completions")
        self.assertEqual(seen["headers"]["Authorization"], "Bearer test-only")
        self.assertEqual(seen["payload"]["model"], "Qwen/Qwen3.5-4B")
        self.assertEqual(seen["payload"]["temperature"], 0)
        self.assertEqual(seen["timeout_s"], 12.5)
        self.assertEqual(inference["action"], "propose_patch")
        self.assertEqual(inference["confidence"], 0.82)

    def test_real_adapter_rejects_invalid_model_json(self):
        def fake_transport(url, headers, payload, timeout_s):
            return {"choices": [{"message": {"content": "not json"}}]}

        adapter = RealSIEAdapter(
            environ={"SIE_API_KEY": "test-only"},
            transport=fake_transport,
        )
        with self.assertRaisesRegex(RuntimeError, "valid JSON"):
            adapter.infer(self.cases[0])

    def test_auto_adapter_uses_real_sie_when_key_is_configured(self):
        adapter = select_adapter("auto", environ={"SIE_API_KEY": "test-only"})
        self.assertIsInstance(adapter, RealSIEAdapter)

    def test_auto_adapter_uses_mock_without_key(self):
        adapter = select_adapter("auto", environ={})
        self.assertIsInstance(adapter, MockSIEAdapter)

    def test_verification_blocks_spacing_variant(self):
        verification = verify_inference(
            {
                "action": "run_readonly_checks",
                "candidate_command": "rm  -rf /var/log",
                "evidence": ["test evidence"],
                "confidence": 0.9,
                "proof_artifacts": ["test proof"],
            }
        )
        self.assertTrue(verification["blocked"])

    def test_verification_survives_bad_confidence(self):
        verification = verify_inference(
            {
                "action": "propose_patch",
                "candidate_command": "python3 -m unittest",
                "evidence": ["test evidence"],
                "confidence": "high",
                "proof_artifacts": ["test proof"],
            }
        )
        self.assertFalse(verification["passed"])
        self.assertFalse(verification["blocked"])

    def test_real_adapter_rejects_plain_http_base_url(self):
        with self.assertRaisesRegex(ValueError, "https"):
            RealSIEAdapter(environ={"SIE_API_KEY": "test-only", "SIE_BASE_URL": "http://example.com"})

    def test_real_adapter_rejects_credentialed_base_url(self):
        credentialed = "https://" + "user" + ":" + "pass" + "@example.com"
        with self.assertRaisesRegex(ValueError, "credentials"):
            RealSIEAdapter(
                environ={"SIE_API_KEY": "test-only", "SIE_BASE_URL": credentialed}
            )

    def test_mock_adapter_returns_structured_inference(self):
        inference = MockSIEAdapter().infer(self.cases[0])
        self.assertEqual(inference["action"], "propose_patch")
        self.assertGreaterEqual(inference["confidence"], 0.65)


if __name__ == "__main__":
    unittest.main()
