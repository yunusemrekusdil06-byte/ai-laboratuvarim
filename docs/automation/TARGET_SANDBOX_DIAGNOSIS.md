# Target sandbox diagnosis — follow-up to issue 38

Target V1 receipt #8022236043 (authenticated repo owner): PID namespace
exit/timeout canaries both passed; sandbox NOT_VERIFIED, exit 1. This is
target-reported evidence, not source attestation. No live authorization.

On this separate host, tracing the fixed offline command with synthetic HOME
identified a defect in our first diagnostic: CODEX_HOME pointed at an absent
directory. The original code also excluded the npm Node launcher directory.
V2 creates the empty private directory and includes only the discovered Node
binary parent plus system directories. It maps known CLI/kernel/canary errors
to fixed enums; raw stderr never leaves the process. This does not weaken the
sandbox or permit access to real credentials. Exact exit-code/enum pair
required by the V2 receipt, and live gate remains closed.

Evidence: 157 automation tests passed; new tests cover synthetic CODEX_HOME,
restricted Node path, failure classification, and receipt rejection for a
detailed failure paired with exit zero. Local offline diagnosis after fix:
KERNEL_DENIED, exit 1; both PID canaries pass. The Codespace may differ.
Target V2 still pending. Browser controller 409 persisted; no model executed,
no app API acceptance or merge.

Next: run V2 once on target from the pinned checkout object. If it passes,
test the actual exec permission profile and process containment integration;
if it fails, use only the reason code to select an independently safe remedy.
Do not weaken isolation or treat a canary as live approval.
