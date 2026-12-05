# Submission draft — PatchProof (Track 2: Agentic Engineering)

PatchProof is an engineering agent that does real work and proves it. It
takes a failing codebase, reranks the repo to find the likely fault,
runs the test suite in a sandbox to prove the failure, uses SIE to
classify the failure and extract a fix, screens the fix through
guardrails, applies it in the sandbox, and reruns the tests. The proof
report records before/after results, the diff, and every guardrail
verdict. Nothing merges without human approval, and a destructive
request in the case set is blocked outright.

Measured results: end-to-end run status `verified_fix` (tests red
before, green after, one attempt); 13/13 unit tests pass; a real SIE
Serverless run (Qwen/Qwen3.5-4B) classified 3 cases at 0.967 average
confidence. Evidence is recorded in `EVIDENCE.md`, `proof_output.json`,
and `demo_output_real.json`.

SIE usage: reranking slot for file retrieval, classification and
extraction for the fix, guardrails for the safety screen. Adapter
selection is automatic: SIE Serverless is used when `SIE_API_KEY` is
configured, and the offline mock keeps the proof loop reproducible
without a key.

The repository is public and MIT licensed. Superlinked has permission
to republish this project as an example.
