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
- The demo and tests use only the Python standard library. A network
  call happens only with the real adapter, which `--adapter auto` also
  selects when `SIE_API_KEY` is set in the environment. The base URL
  must be https (http is allowed only for localhost), and responses are
  size-capped.
- Test subprocesses run with a timeout inside the sandbox directory and
  without the parent environment, so API keys are not handed to patched
  code. The sandbox is a throwaway directory copy, not an OS-level
  isolation boundary; patch fragments are restricted to short
  single-line expressions for that reason.
