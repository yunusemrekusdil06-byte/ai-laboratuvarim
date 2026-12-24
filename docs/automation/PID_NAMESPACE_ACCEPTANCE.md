# PID namespace acceptance — local synthetic evidence

Base: e841085fa53b47fb279ba144c1380530e80dbff5.
Scope: offline process-lifetime diagnostic, no model or live API call.

The earlier launcher guaranteed at most the original process group was gone.
An escaped session (`setsid`) is not part of that group. The new probe runs
fixed synthetic Python code in bubblewrap's PID namespace; its child creates
a separate session and holds an advisory lock continuously (30-second
self-cleanup bound). The host verifies that the lock is held before requesting
normal parent exit or enforcing a short timeout and killing the wrapper.
A timely release of the lock is the positive cleanup observation.
The timeout check does not rely solely on the wrapper exit code.

Local execution host, not target Codespaces:
- `python -B -m scripts.codex_process_probe`: exit and timeout both
  PID_CANARY_PASS_ONLY; exit 0.
- Automation contract suite: 146 passed, exit 0 (5 new tests).
- `python -B -m scripts.codex_isolation`: NOT_VERIFIED; exit 1.
- Codespaces browser controller 409; local gh has no authenticated host.
- No provider calls or quota measurements. No credentials or actual DB used.

The new probe is not a provider isolation implementation. It intentionally
does not run Codex, does not claim network isolation, and does not approve
live execution. It tests a fixed process-tree shape, not arbitrary escape
mechanisms. It does not replace the prior live gate. On the target host,
run both diagnostics and independently validate equivalent containment in
the actual provider launch path, including read access, network/tools,
auth confidentiality and process termination. No auto fallback.

## Recovery checkpoint

The automation branch and application acceptance branch remain distinct.
Application live API acceptance is issue #22 (open; no comments/results at
check time). Its recorded base is review/provider-acceptance,
3e37946b48694478d147a3bb9230fba391970527. The subsequent
review/chat-pipeline-acceptance branch must be verified before a live
app acceptance. Live keys are only used by the trusted bounded test, not
development agents. Do not label the Hayat Öpücüğü operation complete
until live acceptance and integrated smoke results exist.

Do not merge main or rescue/v1-clean. Stop the target Codespace when no
longer needed; this host did not start it and its current state is unknown.

## Application recheck (no app code changes)

`review/chat-pipeline-acceptance` head 326d600c675b564d9d8d9d36158f27e81174bf27
is 25 commits ahead of provider-acceptance; all 17 changed-file blobs match
the existing isolated local copy. Test session ran with cleared environment,
temporary HOME, and no production credentials. Initial full suite: 378 pass,
22 fail (Node not found in deliberately restricted PATH), one Starlette warning,
exit 1. Re-run the 22 affected UI tests with explicit Node v24.24.0 bin path:
22 pass, exit 0. Thus 400 distinct cases passed across two runs; not a single
400-pass exit-0 run. No live model/API acceptance, no CI or exact full-tree
checkout equivalence claimed. Issue #22 remained open without results.
