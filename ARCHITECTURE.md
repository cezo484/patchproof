# Architecture

PatchProof is a Track 2 engineering agent with a proof-first pipeline.

## Pipeline

1. **Retrieval + reranking (SIE reranking slot).** `rerank_files` scores
   every repo file against the task text (TF-IDF cosine locally; the slot
   accepts SIE reranking when a key is configured) and returns a ranked
   file list. The top file becomes the patch target.
2. **Baseline proof.** The agent copies the repo into a throwaway sandbox
   and runs the test suite. A fix is only claimed when the baseline fails.
3. **Classification + extraction (SIE).** The SIE adapter returns a
   structured inference: action, candidate command, summary, evidence,
   confidence, proof artifacts. `MockSIEAdapter` is deterministic and
   offline; `RealSIEAdapter` calls SIE Serverless (OpenAI-compatible chat
   endpoint) when `SIE_API_KEY` is set.
4. **Guardrails (SIE guardrails slot).** `verify_inference` enforces an
   allowed-action list, a banned-command screen, evidence and proof
   requirements, and a confidence gate. Blocked inferences stop the run.
5. **Sandbox execution.** The extracted patch is applied only inside the
   sandbox copy. Tests run again; one bounded retry runs if they fail.
6. **Human gate.** Every diff stops at human approval. The agent never
   merges or deploys.
7. **Proof report.** `proof_output.json` records the reranked files,
   before/after test results with output tails, the unified diff,
   guardrail verdicts, attempt count, and timings.

## Components

- `src/agent.py` — end-to-end agent pipeline.
- `src/patchproof.py` — SIE adapters and the guardrail verifier.
- `demo_repo/` — a real failing codebase (pagination off-by-one) with tests.
- `demo_cases.json` — classification cases: code fix, SRE incident, unsafe request.
- `tests/` — 11 unit tests covering reranking, the full fix loop, patch
  extraction, guardrails, and the real adapter's transport contract.

## Threat model

- The model output is untrusted: it must pass the guardrail verifier and
  the sandbox test run before anything is called verified.
- Destructive commands are screened by token and by action allow-list.
- The API key is read from the environment only and never logged.
- The sandbox is a temp directory; the source repo is never modified.
