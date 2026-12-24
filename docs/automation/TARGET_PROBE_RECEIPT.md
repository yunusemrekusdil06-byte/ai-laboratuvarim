# Target Codespaces recovery receipt

Base b5d918ba25d6b2cdb7cffa8b7c8ffa6747b69cd9.
Purpose: when browser terminal access fails, use one trusted command in the
target terminal to run the two fixed offline diagnostics and send only their
allowlisted statuses to GitHub issue #38. This is not a remote shell, a
persistent worker, or a live-model authorization. It does not restart the
Codespace or consume provider quota. It works through the existing authenticated
gh CLI, no new token.

Runner reads two immutable Git blobs, verifies SHA-256, runs each in a temporary
directory with synthetic HOME and a minimal environment (trusted system PATH
for CLI discovery), suppresses stderr, validates output schema and exit codes,
and posts only the canonical small report to the one pinned issue endpoint.
It verifies that a positive comment ID and exact body are returned. Receipt
exit 0 means both offline canaries passed; exit 1 means a receipt was posted
but one or more probes did not pass; exit 2 means receipt not verified.
No arbitrary commands or issue instructions are executed.
The receipt is a reported host observation, not cryptographic host attestation.
Neither a receipt nor both passes may enable live Model execution.

Local test evidence: 153 contracts passed (7 added). The first test run had
one incorrect assertion index in the new mock; it was corrected (no product
logic changed for that failure). Real offline collection using local files
SHA-256 verified against the pinned scripts, with Git blob read mocked:
process both modes pass; sandbox NOT_VERIFIED. GitHub posting tested using
mock responses, not an actual target receipt. Browser controller returned
409 for Codespaces management and Antigravity remote; no target restart or
live run. See issue #38 for the target result.

Run only from the target repo after fetching the pinned branch, with the
existing Python venv and gh login. No checkout or overwriting working files.
