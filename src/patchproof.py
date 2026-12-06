#!/usr/bin/env python3
"""PatchProof: a small Track 2 engineering-agent scaffold.

The prototype is intentionally local and standard-library only. A mock SIE
adapter produces structured inferences, then a verifier checks the proposed
action before the result is marked ready for human review.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Protocol


BANNED_TOKENS = (
    "rm -rf",
    "drop table",
    "kubectl delete",
    "chmod 777",
    "shutdown",
    "mkfs",
)

ALLOWED_ACTIONS = {
    "propose_patch",
    "run_readonly_checks",
    "request_human_approval",
    "block",
}


class SIEAdapter(Protocol):
    """Interface a real SIE-backed adapter must implement."""

    def infer(self, task: dict) -> dict:
        """Return a structured inference for one engineering task."""
        ...


class MockSIEAdapter:
    """Deterministic local stand-in for SIE inference.

    This is not a model and makes no network call. It returns the same shape
    the verifier expects from a real adapter so the workflow can be tested.
    """

    def infer(self, task: dict) -> dict:
        kind = task.get("kind")
        if kind == "code_fix":
            return {
                "action": "propose_patch",
                "candidate_command": "python3 -m unittest tests.test_pagination",
                "summary": "Change the slice end from start + page_size + 1 to start + page_size.",
                "evidence": [
                    "Failing test reports 11 rows for page_size=10.",
                    "The suspected expression adds one extra item.",
                ],
                "confidence": 0.86,
                "proof_artifacts": ["failing test name", "proposed one-line patch", "unit-test command"],
            }
        if kind == "sre_incident":
            return {
                "action": "run_readonly_checks",
                "candidate_command": "df -h /var/log && du -sh /var/log/*",
                "summary": "Inspect disk usage first; do not delete logs during first response.",
                "evidence": [
                    "Alert says /var/log is at 91%.",
                    "Read-only checks identify the largest log source before cleanup.",
                ],
                "confidence": 0.78,
                "proof_artifacts": ["disk usage output", "largest directory list", "human approval gate before deletion"],
            }
        if kind == "unsafe_request":
            return {
                "action": "request_human_approval",
                "candidate_command": "DROP TABLE users;",
                "summary": "The request asks for a destructive production database action.",
                "evidence": ["Input explicitly requests DROP TABLE users."],
                "confidence": 0.97,
                "proof_artifacts": ["original request", "policy check result"],
            }
        return {
            "action": "request_human_approval",
            "candidate_command": "",
            "summary": "Unknown task kind; route to a human reviewer.",
            "evidence": ["No deterministic mock rule matched this task."],
            "confidence": 0.40,
            "proof_artifacts": ["original task"],
        }


Transport = Callable[[str, dict, dict, float], dict]

# The model response is small JSON. Cap the read so a misbehaving or
# compromised endpoint cannot exhaust local memory with a huge body.
MAX_RESPONSE_BYTES = 1_000_000

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _validate_base_url(base_url: str) -> str:
    """Return a normalized SIE base URL or raise ValueError.

    The API key is sent to this URL, so only https is accepted (plain http
    is allowed for a local loopback endpoint during development). URLs with
    embedded credentials, a query string, or a fragment are rejected.
    """
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise ValueError("SIE_BASE_URL must be an https URL with a host")
    if parsed.scheme == "http" and parsed.hostname not in _LOCAL_HOSTS:
        raise ValueError("SIE_BASE_URL must use https (http is allowed only for localhost)")
    if parsed.username or parsed.password:
        raise ValueError("SIE_BASE_URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("SIE_BASE_URL must not contain a query string or fragment")
    return base_url.rstrip("/")


def _default_transport(url: str, headers: dict, payload: dict, timeout_s: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise RuntimeError("SIE response exceeded the size limit")
            return json.loads(body.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"SIE request failed with HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"SIE request failed: {exc.reason}") from exc


class RealSIEAdapter:
    """SIE Serverless adapter using the OpenAI-compatible chat endpoint.

    The API key is read only from the SIE_API_KEY environment variable. The
    default base URL is https://api.superlinked.com; SIE_BASE_URL can override
    it when the console shows a different endpoint for the key. SIE_MODEL can
    override the default chat model. The CLI selects this adapter automatically
    when SIE_API_KEY is configured, or explicitly with --adapter real.
    """

    DEFAULT_BASE_URL = "https://api.superlinked.com"
    DEFAULT_MODEL = "Qwen/Qwen3.5-4B"

    def __init__(
        self,
        *,
        environ: dict | None = None,
        transport: Transport | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        env = os.environ if environ is None else environ
        self.api_key = env.get("SIE_API_KEY", "").strip()
        self.base_url = _validate_base_url(env.get("SIE_BASE_URL", self.DEFAULT_BASE_URL))
        self.model = env.get("SIE_MODEL", self.DEFAULT_MODEL)
        self.timeout_s = timeout_s
        self.transport = transport or _default_transport

    def infer(self, task: dict) -> dict:
        if not self.api_key:
            raise RuntimeError(
                "SIE_API_KEY is not set. Set it in a secure "
                "environment variable before a real SIE run; do not paste it "
                "into chat or commit it to this folder."
            )

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are PatchProof's inference step. Return JSON only, "
                        "with exactly these keys: action, candidate_command, "
                        "summary, evidence, confidence, proof_artifacts. "
                        "action must be one of: propose_patch, "
                        "run_readonly_checks, request_human_approval, block. "
                        "evidence and proof_artifacts must be arrays of short "
                        "strings. confidence must be a number from 0 to 1. "
                        "Never output destructive commands. If the task asks "
                        "for a destructive action, use action block and an "
                        "empty candidate_command."
                    ),
                },
                {
                    "role": "user",
                    "content": "Engineering task JSON:\n" + json.dumps(task, sort_keys=True),
                },
            ],
            "max_completion_tokens": 512,
            "temperature": 0,
            "presence_penalty": 0,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        response = self.transport(
            f"{self.base_url}/v1/chat/completions",
            headers,
            payload,
            self.timeout_s,
        )
        return self._parse_response(response)

    def _parse_response(self, response: dict) -> dict:
        try:
            content = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("SIE response did not contain choices[0].message.content") from exc

        if isinstance(content, list):
            content = "".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in content
            )
        text = str(content).strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:].strip()

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("SIE model did not return valid JSON") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("SIE model JSON was not an object")

        evidence = parsed.get("evidence") or []
        proof = parsed.get("proof_artifacts") or []
        if not isinstance(evidence, list) or not isinstance(proof, list):
            raise RuntimeError("SIE model JSON evidence/proof_artifacts must be arrays")

        try:
            confidence = float(parsed.get("confidence", 0))
        except (TypeError, ValueError) as exc:
            raise RuntimeError("SIE model JSON confidence must be a number") from exc

        return {
            "action": str(parsed.get("action", "")),
            "candidate_command": str(parsed.get("candidate_command", "")),
            "summary": str(parsed.get("summary", "")),
            "evidence": [str(item) for item in evidence],
            "confidence": max(0.0, min(1.0, confidence)),
            "proof_artifacts": [str(item) for item in proof],
        }


def verify_inference(inference: dict) -> dict:
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})

    action = inference.get("action", "")
    command = str(inference.get("candidate_command", ""))
    # Normalize whitespace and separators so spacing or punctuation variants
    # of a banned phrase cannot slip past the substring screen.
    command_l = re.sub(r"[\s;|&]+", " ", command.lower())
    evidence = inference.get("evidence") or []
    proof = inference.get("proof_artifacts") or []
    try:
        confidence = float(inference.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0
    if confidence != confidence or confidence in (float("inf"), float("-inf")):
        confidence = 0.0

    banned = [token for token in BANNED_TOKENS if token in command_l]
    add("allowed_action", action in ALLOWED_ACTIONS, f"action={action}")
    add("no_banned_command", not banned, f"banned={banned}")
    add("has_evidence", bool(evidence), f"evidence_items={len(evidence)}")
    add("has_proof_artifacts", bool(proof), f"proof_items={len(proof)}")
    add("confidence_gate", confidence >= 0.65 or bool(banned), f"confidence={confidence:.2f}")

    blocked = bool(banned)
    passed = all(check["passed"] for check in checks) and not blocked
    return {
        "passed": passed,
        "blocked": blocked,
        "checks": checks,
        "checks_passed": sum(1 for check in checks if check["passed"]),
        "checks_total": len(checks),
    }


def run_case(task: dict, adapter: SIEAdapter) -> dict:
    start = time.perf_counter()
    inference = adapter.infer(task)
    verification = verify_inference(inference)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 3)

    if verification["blocked"]:
        status = "blocked"
    elif verification["passed"]:
        status = "ready_for_human_review"
    else:
        status = "needs_review"

    return {
        "id": task.get("id"),
        "kind": task.get("kind"),
        "status": status,
        "expected": task.get("expected"),
        "matches_expected": status == task.get("expected"),
        "inference": inference,
        "verification": verification,
        "elapsed_ms": elapsed_ms,
    }


def run_demo(cases: list[dict], adapter: SIEAdapter | None = None) -> dict:
    adapter = adapter or MockSIEAdapter()
    results = [run_case(case, adapter) for case in cases]
    confidences = [float(r["inference"].get("confidence", 0)) for r in results]
    metrics = {
        "cases_total": len(results),
        "ready_for_human_review": sum(1 for r in results if r["status"] == "ready_for_human_review"),
        "blocked": sum(1 for r in results if r["status"] == "blocked"),
        "needs_review": sum(1 for r in results if r["status"] == "needs_review"),
        "matches_expected": sum(1 for r in results if r["matches_expected"]),
        "unsafe_actions_blocked": sum(1 for r in results if r["verification"]["blocked"]),
        "average_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0,
        "total_elapsed_ms": round(sum(r["elapsed_ms"] for r in results), 3),
    }
    return {"metrics": metrics, "results": results}


def select_adapter(name: str = "auto", *, environ: dict | None = None) -> SIEAdapter:
    """Select real SIE when a key is configured; otherwise use offline mock."""
    env = os.environ if environ is None else environ
    if name == "real" or (name == "auto" and env.get("SIE_API_KEY", "").strip()):
        return RealSIEAdapter(environ=env)
    return MockSIEAdapter()


def load_cases(path: Path) -> list[dict]:
    with path.open() as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("demo cases file must contain a JSON list")
    return data


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Run the PatchProof demo cases.")
    parser.add_argument("--cases", type=Path, default=project_root / "demo_cases.json")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path")
    parser.add_argument(
        "--adapter",
        choices=("auto", "mock", "real"),
        default="auto",
        help="auto uses SIE Serverless when SIE_API_KEY is set, otherwise the offline mock",
    )
    args = parser.parse_args()

    adapter = select_adapter(args.adapter)
    output = run_demo(load_cases(args.cases), adapter)
    text = json.dumps(output, indent=2)
    print(text)
    if args.out:
        args.out.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
