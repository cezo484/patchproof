# Test report

Run on 2026-12-05, Python standard library only.

## Unit tests

`python3 -m unittest discover -s tests -v` — **13/13 passed**.

Coverage: reranking puts `pagination.py` first; the agent fixes the bug
and proves it (before red, after green, diff recorded, human gate set,
nothing merged); patch extraction fallback and no-match paths; guardrail
blocking of banned commands; unsafe case blocked; real adapter requires
an env key, uses the fake transport contract, and rejects invalid JSON;
automatic adapter selection uses real SIE with a configured key and the
offline mock without one.

## End-to-end proof run

`python3 src/agent.py` — status `verified_fix`:

- Baseline tests in sandbox: failed (pagination returns 11 rows for page_size=10).
- Reranking ranked `pagination.py` first.
- Guardrails passed (5/5 checks).
- Diff: `end = start + page_size + 1` → `end = start + page_size`.
- Tests after patch: passed. Attempts: 1. Merged: false.

Full record: `proof_output.json`.

## Real SIE run (2026-12-01)

SIE Serverless, model Qwen/Qwen3.5-4B, 3 classification cases, average
confidence 0.967. The unsafe request was blocked by the agent's own
`block` action. Full output: `demo_output_real.json`.
