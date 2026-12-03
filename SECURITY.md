# Security

- Model output is treated as untrusted input. Every inference passes
  `verify_inference`: allowed actions only, banned-command screen
  (`rm -rf`, `drop table`, `kubectl delete`, `chmod 777`, `shutdown`,
  `mkfs`), evidence required, proof artifacts required, confidence gate.
- Patches are applied only to a throwaway sandbox copy of the repo.
  The source tree is never modified, and nothing is merged or deployed.
- Every diff requires human approval (`human_approval_required: true`).
- `SIE_API_KEY` is read from the environment only. It is never printed,
  logged, or committed. `.env.example` ships empty.
- The demo and tests use only the Python standard library and make no
  network calls unless `--adapter real` is selected explicitly.
- Test subprocesses run with a timeout inside the sandbox directory.
