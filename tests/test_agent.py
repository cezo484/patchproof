import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent import extract_patch, rerank_files, run_agent

ROOT = Path(__file__).resolve().parents[1]


class AgentTests(unittest.TestCase):
    def test_rerank_puts_pagination_first(self):
        ranked = rerank_files(ROOT / "demo_repo", "pagination page_size extra row slice")
        self.assertEqual(ranked[0]["file"], "pagination.py")

    def test_agent_fixes_bug_and_proves_it(self):
        task = {
            "id": "code-fix-pagination",
            "kind": "code_fix",
            "title": "Pagination returns one extra row",
            "description": "page_size=10 returns 11 rows for page 2.",
        }
        report = run_agent(ROOT / "demo_repo", task)
        self.assertEqual(report["status"], "verified_fix")
        self.assertFalse(report["tests_before"]["passed"])
        self.assertTrue(report["tests_after"]["passed"])
        self.assertIn("-    end = start + page_size + 1", report["diff"])
        self.assertTrue(report["human_approval_required"])
        self.assertFalse(report["merged"])

    def test_extract_patch_fallback(self):
        patch = extract_patch({"summary": "unrelated"}, "end = start + page_size + 1")
        self.assertEqual(patch, ("start + page_size + 1", "start + page_size"))

    def test_extract_patch_none_when_no_match(self):
        self.assertIsNone(extract_patch({"summary": "unrelated"}, "x = 1"))

    def test_extract_patch_rejects_multi_statement_fragment(self):
        patch = extract_patch(
            {"summary": "Change the slice end from start + page_size + 1 to start + page_size; extra."},
            "end = start + page_size + 1",
        )
        # The multi-statement fragment is refused; only the narrow known
        # fallback shape may be returned.
        self.assertEqual(patch, ("start + page_size + 1", "start + page_size"))

    def test_extract_patch_accepts_plain_expression(self):
        patch = extract_patch(
            {"summary": "Change the slice end from start + page_size + 1 to start + page_size."},
            "end = start + page_size + 1",
        )
        self.assertEqual(patch, ("start + page_size + 1", "start + page_size"))


if __name__ == "__main__":
    unittest.main()
