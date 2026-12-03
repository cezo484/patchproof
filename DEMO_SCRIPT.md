# Demo script (60 seconds)

1. **Hook (0–5s).** "Most AI tools suggest a fix. PatchProof proves one."
2. **Problem (5–12s).** A pagination service returns 11 rows for a page
   size of 10. The test suite is red.
3. **Agent run (12–35s).** PatchProof reranks the repo and puts
   `pagination.py` first, runs the failing tests in a sandbox, asks SIE
   to classify the failure and extract the fix, screens the result
   through guardrails, applies the one-line patch, and reruns the tests.
4. **Proof (35–48s).** Before: red. After: green. The diff, the test
   output, and every guardrail verdict are in `proof_output.json`.
5. **Safety (48–55s).** Nothing merges without a human. A destructive
   request in the case set is blocked outright.
6. **Close (55–60s).** "PatchProof: engineering work, done and proven."
