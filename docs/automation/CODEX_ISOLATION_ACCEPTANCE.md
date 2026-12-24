# Codex isolation acceptance — review only

Base: 766bcfbfe4ba5e4c0a55295d15ce3518ded3900a (review/ledger-codex-pilot).
Scope: defensive synthetic pilot admission; no application changes, live provider
call, production database, credential access, paid credit or merge.

## Boundary

The previous read-only Codex invocation did not establish a restricted read
scope; process-group termination is also not proof that all descendants exited.
Until the target Codespace independently passes both controls, the ledger bridge
and direct adapter refuse any live provider call. A blocked admitted issue
receives a terminal BLOCKED receipt and is not retried. No env or issue switch
can unlock the gate. Existing model command is retained for future review and
mock tests, not production authorization.

`python -B -m scripts.codex_isolation` runs an OFFLINE diagnostic using the
installed Codex sandbox CLI, a dedicated temporary HOME and no account data.
It checks a readable synthetic input, denial of an external synthetic file and
symlink, denial of writes/creation, and denial of a reachable local TCP listener.
It never invokes codex exec or a model. A CANARY_PASS_ONLY result is not a
production permission. A missing CLI, timeout, nonzero exit or missing marker
fails closed. This is not exhaustive sandbox or network isolation evidence.

## Evidence (separate execution host, Python 3.12.16; Codex 0.172.0-alpha.2)

- Automation contracts: 141 passed, exit 0.
- Existing isolated database/WAL Blue Team contracts: 38 passed, exit 0
  (separate known application test copy; no actual production DB).
- Negative mutation: remove both isolation checks in a throwaway copy:
  the two gate tests fail, exit 1. Unmutated tests pass.
- Real offline diagnostic: NOT_VERIFIED, exit 1. A direct sandbox probe
  returned bwrap: loopback: Failed to create NETLINK_ROUTE socket:
  Operation not permitted. This host is not the user's Codespace.
- Codespaces browser returned a controller 409; target CLI/auth/quota not
  verified and no live model was run.

## Next acceptance

1. In a clean pinned target checkout, run the offline diagnostic. Verify
   the same restrictive policy is honored by actual exec (including no
   external tools/hooks, no credential reads, no project access or model
   network tools), without exposing real credentials to probes.
2. Establish OS-enforced descendant containment and test timeout/escape
   using synthetic processes. Group-kill alone remains insufficient.
3. Review and explicitly enable the narrow pilot only after those tests.
   Measure both OpenAI windows fresh, preserve reserves, create a new
   short-lived approved synthetic job, verify receipt, ledger and result.
4. AGY is still offline-only until its target isolation, model catalog,
   both quota windows and disabled paid overage are independently accepted.

No main/rescue merge. Rollback: continue from the pinned base for offline
inspection only; do not use that base to launch the unaccepted live worker.
