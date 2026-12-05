Workflow: Engineering teams fixing failing code today read logs, guess the fault, patch by hand, and rerun tests manually. PatchProof does that loop end to end and stops at human approval.
Input: A real repo with a failing test suite (demo_repo/) plus a task description; classification cases in demo_cases.json.
Action: The agent reranks repo files, proves the failure in a sandbox, uses SIE to classify the failure and extract a fix, screens it through guardrails, applies the patch in the sandbox, and reruns the tests.
Proof: End-to-end run status verified_fix (tests red before, green after) in proof_output.json; 11/11 unit tests pass; real SIE run at 0.967 average confidence in demo_output_real.json.

# PatchProof — Infer-a-Thon Track 2 (Agentic Engineering)

PatchProof does a real engineering task and proves it worked. It never
merges or deploys: every diff stops at a human approval gate.

## Results at a glance

- End-to-end status: `verified_fix` (tests fail before, pass after)
- Unit tests: 13/13 passing
- Real SIE run: Qwen/Qwen3.5-4B, 3 cases, 0.967 average confidence
- Safety: destructive request blocked; every diff requires human approval
- Evidence: `EVIDENCE.md`, `proof_output.json`, `demo_output_real.json`

## Run it

```bash
python3 src/agent.py            # end-to-end fix loop, writes proof_output.json
python3 -m unittest discover -s tests -v
python3 src/patchproof.py --out demo_output.json   # classification cases
```

Standard library only. Adapter selection is automatic: with `SIE_API_KEY`
configured, PatchProof calls SIE Serverless; without a key it uses the
offline mock so the proof loop remains reproducible.

## Real SIE run

Set `SIE_API_KEY` in a secure environment variable (never commit it),
then:

```bash
python3 src/patchproof.py --adapter real --out demo_output_real.json
```

A real SIE Serverless run (Qwen/Qwen3.5-4B) was completed on 2026-12-01:
3 cases, average confidence 0.967, the unsafe request blocked by the
agent's own block action. The recorded evidence is summarized in
`EVIDENCE.md` and the full output is in `demo_output_real.json`.

## How SIE is used

- **Reranking:** file retrieval ranks repo files against the task.
- **Classification + extraction:** SIE classifies the failure and returns
  a structured fix with evidence and confidence.
- **Guardrails:** allowed actions, banned-command screen, evidence and
  proof requirements, confidence gate.

## License

MIT. Superlinked has permission to republish this project as an example.
