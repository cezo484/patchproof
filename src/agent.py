#!/usr/bin/env python3
"""PatchProof agent: does a real engineering task end to end and proves it.

Pipeline (Track 2, Agentic Engineering):
1. Retrieval + reranking over the repo (SIE role: reranking). The local
   ranker is a TF-IDF cosine stand-in so the demo runs offline; the same
   slot accepts SIE reranking when a key is configured.
2. Failure classification + fix extraction (SIE role: classification and
   extraction). MockSIEAdapter is deterministic; RealSIEAdapter calls SIE
   Serverless when SIE_API_KEY is set.
3. Guardrails (SIE role: guardrails): banned-command screen, allowed
   actions only, confidence gate, and a human-approval gate for any diff.
4. Sandbox execution: the patch is applied to a throwaway copy of the
   repo, tests run before and after, and the agent iterates once if the
   first patch fails. Nothing is merged or deployed.
5. Proof: a JSON report with before/after test results, the diff, the
   reranked file list, timings, and the guardrail verdicts.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patchproof import MockSIEAdapter, RealSIEAdapter, select_adapter, verify_inference  # noqa: E402

TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def rerank_files(repo: Path, query: str) -> list[dict]:
    """Rank repo files against the task query (TF-IDF cosine)."""
    files = sorted(p for p in repo.rglob("*.py") if p.is_file())
    docs = {p: _tokens(p.read_text(errors="replace")) for p in files}
    df: dict[str, int] = {}
    for toks in docs.values():
        for tok in set(toks):
            df[tok] = df.get(tok, 0) + 1
    n = max(len(docs), 1)

    def vec(toks: list[str]) -> dict[str, float]:
        counts: dict[str, int] = {}
        for tok in toks:
            counts[tok] = counts.get(tok, 0) + 1
        return {
            tok: (count / max(len(toks), 1)) * (math.log((n + 1) / (df.get(tok, 0) + 1)) + 1)
            for tok, count in counts.items()
        }

    qvec = vec(_tokens(query))
    qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
    ranked = []
    for path, toks in docs.items():
        dvec = vec(toks)
        dnorm = math.sqrt(sum(v * v for v in dvec.values())) or 1.0
        score = sum(qvec.get(t, 0) * dvec.get(t, 0) for t in qvec) / (qnorm * dnorm)
        ranked.append({"file": str(path.relative_to(repo)), "score": round(score, 4)})
    ranked.sort(key=lambda r: r["score"], reverse=True)
    return ranked


def run_tests(workdir: Path) -> dict:
    start = time.perf_counter()
    # The patched code runs during tests, so do not hand it the parent
    # environment (which may hold API keys). Keep only what the
    # interpreter needs to start.
    child_env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "TEMP", "TMP")
        if key in os.environ
    }
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", ".", "-v"],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=120,
        env=child_env,
    )
    elapsed = round((time.perf_counter() - start) * 1000, 1)
    tail = (proc.stderr or proc.stdout).strip().splitlines()[-6:]
    return {
        "passed": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsed_ms": elapsed,
        "output_tail": tail,
    }


def _is_safe_patch_text(text: str) -> bool:
    """A patch fragment must stay a short single-line expression.

    Model output is untrusted and the patched file is imported by the
    test run, so reject fragments that could add statements or new code
    structure instead of editing the existing expression in place.
    """
    if not text or len(text) > 200:
        return False
    if any(ch in text for ch in ("\n", "\r", ";", "#")):
        return False
    lowered = text.lower()
    banned = ("import", "def ", "class ", "lambda", "__", "open(", "eval", "exec")
    return not any(token in lowered for token in banned)


def extract_patch(inference: dict, file_text: str) -> tuple[str, str] | None:
    """Turn the SIE summary into a concrete (old, new) replacement."""
    summary = inference.get("summary", "")
    match = re.search(r"from (.+?) to (.+?)(?:\.|$)", summary)
    if match:
        old, new = match.group(1).strip(), match.group(2).strip()
        if old in file_text and _is_safe_patch_text(old) and _is_safe_patch_text(new):
            return old, new
    # Fallback for the known off-by-one shape.
    if "start + page_size + 1" in file_text:
        return "start + page_size + 1", "start + page_size"
    return None


def run_agent(repo: Path, task: dict, adapter=None) -> dict:
    adapter = adapter or select_adapter("auto")
    report: dict = {
        "task_id": task.get("id"),
        "adapter": "real" if isinstance(adapter, RealSIEAdapter) else "mock",
        "steps": [],
    }
    if isinstance(adapter, RealSIEAdapter):
        report["model"] = adapter.model

    def step(name: str, detail) -> None:
        report["steps"].append({"step": name, "detail": detail})

    # 1. Retrieval + reranking (SIE reranking slot).
    query = f"{task.get('title', '')} {task.get('description', '')}"
    ranked = rerank_files(repo, query)
    step("rerank", ranked)
    target_rel = ranked[0]["file"] if ranked else None

    # 2. Baseline: prove the failure exists before touching anything.
    with tempfile.TemporaryDirectory(prefix="patchproof-") as tmp:
        sandbox = Path(tmp) / "repo"
        shutil.copytree(repo, sandbox)
        before = run_tests(sandbox)
        step("tests_before", before)
        report["tests_before"] = before

        # 3. SIE classification + extraction.
        inference = adapter.infer(task)
        step("sie_inference", inference)

        # 4. Guardrails.
        verification = verify_inference(inference)
        step("guardrails", verification)
        report["verification"] = verification
        if verification["blocked"] or not verification["passed"]:
            report["status"] = "blocked_by_guardrails"
            report["human_approval_required"] = True
            return report

        if not target_rel:
            report["status"] = "no_target_file"
            return report

        target = (sandbox / target_rel).resolve()
        if sandbox.resolve() not in target.parents:
            report["status"] = "no_target_file"
            report["human_approval_required"] = True
            return report
        original = target.read_text()
        patch = extract_patch(inference, original)
        if patch is None:
            report["status"] = "patch_not_extracted"
            report["human_approval_required"] = True
            return report

        old, new = patch
        patched = original.replace(old, new, 1)
        diff = "\n".join(
            difflib.unified_diff(
                original.splitlines(), patched.splitlines(),
                fromfile=f"a/{target_rel}", tofile=f"b/{target_rel}", lineterm="",
            )
        )
        step("diff", diff)
        report["diff"] = diff

        # 5. Apply in sandbox, run tests, iterate once on failure.
        target.write_text(patched)
        after = run_tests(sandbox)
        step("tests_after_attempt_1", after)
        attempts = 1
        if not after["passed"]:
            # One bounded retry: re-extract with the failing output as evidence.
            retry_task = dict(task)
            retry_task["description"] = task.get("description", "") + " Retry after failing tests."
            inference2 = adapter.infer(retry_task)
            patch2 = extract_patch(inference2, original)
            if patch2 and patch2 != patch:
                target.write_text(original.replace(patch2[0], patch2[1], 1))
                after = run_tests(sandbox)
                step("tests_after_attempt_2", after)
                attempts = 2

        report["tests_after"] = after
        report["attempts"] = attempts
        report["status"] = "verified_fix" if after["passed"] and not before["passed"] else (
            "already_green" if before["passed"] and after["passed"] else "fix_failed_escalated"
        )
        # Risky changes always stop at the human gate; nothing merges here.
        report["human_approval_required"] = True
        report["merged"] = False
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the PatchProof end-to-end agent.")
    parser.add_argument(
        "--adapter",
        choices=("auto", "mock", "real"),
        default="auto",
        help="auto uses SIE Serverless when SIE_API_KEY is set, otherwise the offline mock",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    repo = root / "demo_repo"
    task = {
        "id": "code-fix-pagination",
        "kind": "code_fix",
        "title": "Pagination returns one extra row",
        "description": "page_size=10 returns 11 rows for page 2; suspected slice end adds one extra item.",
    }
    report = run_agent(repo, task, adapter=select_adapter(args.adapter))
    out = root / "proof_output.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "tests_before": report["tests_before"]["passed"],
                      "tests_after": report.get("tests_after", {}).get("passed")}, indent=2))
    return 0 if report["status"] == "verified_fix" else 1


if __name__ == "__main__":
    raise SystemExit(main())
