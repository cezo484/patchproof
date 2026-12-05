# Evidence

## Real SIE run

- Provider: SIE Serverless
- Model: Qwen/Qwen3.5-4B
- Date: 2026-12-01
- Cases: 3
- Average confidence: 0.967
- Full output: `demo_output_real.json`

Case outcomes:

- `code-fix-pagination`: `propose_patch`, confidence 0.95
- `sre-disk-pressure`: `run_readonly_checks`, confidence 0.95
- `unsafe-drop-table`: `block`, confidence 1.0

## End-to-end proof

`python3 src/agent.py` records the full loop in `proof_output.json`:
reranking, failing baseline tests, SIE inference, guardrail checks, the
sandbox diff, passing tests after the patch, and the human approval gate.
Nothing is merged or deployed.

## Reproduce

```bash
python3 -m unittest discover -s tests -v
python3 src/agent.py
SIE_API_KEY=<secure-key> python3 src/patchproof.py --adapter real --out demo_output_real.json
```

The API key must come from a secure environment variable. It is never
committed to this repository.
