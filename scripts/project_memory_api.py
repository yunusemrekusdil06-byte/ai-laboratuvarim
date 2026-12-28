"""Explicit, resumable Git Data transport handoff for the memory coordinator.

No network client, secrets, or implicit API trust: the authorized coordinator
supplies fresh official GitHub observations and performs the guarded API call.
The ordinary Git transport remains the default.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

REPO = "yunusemrekusdil06-byte/ai-laboratuvarim"
HUB = "review/project-memory"
WORK = re.compile(r"review/work/[A-Z][A-Z0-9-]{1,39}/[a-z][a-z0-9-]{1,23}-[1-9][0-9]*")
SHA = re.compile("[0-9a-f]{40}")
MAX_AGE = 600


class ApiPending(Exception):
    """The real publication is pending, not a successful transaction."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def g(root, *args, body=None):
    return subprocess.check_output(["git", "-C", str(root), *args], input=body)


def gt(root, *args, body=None):
    return g(root, *args, body=body).decode().strip()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=True).encode()).hexdigest()


def allowed(branch):
    return isinstance(branch, str) and (branch == HUB or WORK.fullmatch(branch) is not None)


def oid(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def fresh(value):
    require(isinstance(value, (int, float)) and 0 <= time.time() - value <= MAX_AGE,
            "fresh official observation required")


def safe_checkout(root, branch):
    require(allowed(branch), "API branch forbidden")
    require(gt(root, "branch", "--show-current") == branch, "wrong API checkout")
    urls = {gt(root, "remote", "get-url", *flags, "--all", "origin")
            for flags in ([], ["--push"])}
    require(len(urls) == 1 and urls.pop().removesuffix(".git") in
            {"https://github.com/" + REPO, "git@github.com:" + REPO}, "wrong API origin")


def staged(root):
    require(not gt(root, "diff", "--name-only") and
            not gt(root, "ls-files", "--others", "--exclude-standard"), "API unstaged changes")
    raw = g(root, "diff", "--cached", "--name-status", "--no-renames", "-z")
    parts = raw.decode().split("\0")
    require(parts[-1] == "" and (len(parts)-1) % 2 == 0, "API invalid diff")
    entries = []
    for status, path in zip(parts[0:-1:2], parts[1:-1:2]):
        require(status in {"A", "M"} and not any(ord(c) < 32 for c in path),
                "API deletion or invalid path")
        entry = gt(root, "ls-files", "--stage", "--", path)
        meta, sep, found = entry.partition("\t")
        require(sep and found == path, "API index ambiguity")
        mode, sha, stage = meta.split()
        require(mode in {"100644", "100755"} and oid(sha) and stage == "0",
                "API unsafe index entry")
        entries.append(dict(path=path, mode=mode, sha=sha))
    return sorted(entries, key=lambda e: e["path"])


def put_once(path, data):
    # Persist a complete record before publishing its name, without replacing
    # any existing record. A partial temporary file is never a receipt.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".memory-tmp-",
                                     delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, sort_keys=True, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            os.link(tmp, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            tmp.unlink()


def read(path):
    require(path.is_file() and not path.is_symlink(), "API missing or unsafe receipt")
    return json.loads(path.read_text())


def pending_path(coordinator):
    return Path(gt(coordinator, "rev-parse", "--absolute-git-dir"))/"memory-api-pending.json"


class ApiSession:
    def __init__(self, directory, coordinator, observe=False):
        original = Path(directory).absolute()
        self.directory = original.resolve()
        self.coordinator = Path(coordinator).resolve()
        require(original == self.directory and self.directory.is_dir() and
                not self.directory.is_relative_to(self.coordinator) and
                not (self.directory.stat().st_mode & 0o077), "private external API session required")
        self.used = {}
        self.pending = pending_path(self.coordinator)
        if observe:
            require(not self.pending.exists(), "another API plan pending; resume first")
            require(not (self.directory/"plan.json").exists(), "pending API plan; resume first")
            observations = read(self.directory/"refs.json")
            require(observations.get("repo") == REPO, "API observation repository")
            fresh(observations.get("observed_at"))
            self.refs = observations["refs"]
            require(isinstance(self.refs, dict) and all(allowed(k) and (v is None or oid(v))
                    for k, v in self.refs.items()), "invalid API observations")

    def remote(self, branch):
        require(allowed(branch) and branch in self.refs, "official ref observation missing")
        self.used[branch] = self.refs[branch]
        return self.refs[branch]

    def prepare(self, root, branch, expected, paths, message, proof, tree):
        root = Path(root).resolve()
        safe_checkout(root, branch)
        require(not self.directory.is_relative_to(root), "API session inside work checkout")
        parent = gt(root, "rev-parse", "HEAD")
        require(expected is None or expected == parent, "API not a direct fast-forward")
        require(self.remote(branch) == expected, "API stale plan")
        entries = staged(root)
        require(entries and {e["path"] for e in entries} == set(paths), "API scope mismatch")
        require(gt(root, "write-tree") == tree, "API tree changed")
        require(proof.get("passed", 0) > 0 and proof.get("failed") == proof.get("skipped") == 0,
                "API full gate required")
        plan = dict(version=1, repo=REPO, coordinator=str(self.coordinator), checkout=str(root),
                    branch=branch, expected_tip=expected, required_refs=dict(self.used),
                    parent=parent, base_tree=gt(root, "rev-parse", parent+"^{tree}"),
                    tree=tree, entries=entries, message=message, proof=proof)
        plan["plan_id"] = digest(plan)
        put_once(self.pending, self.pending_record(plan))
        put_once(self.directory/"plan.json", plan)
        raise ApiPending(str(self.directory/"plan.json"))

    def pending_record(self, plan):
        return dict(plan_id=plan["plan_id"], directory=str(self.directory), plan=plan)

    def validate_plan(self, plan):
        content = {k: v for k, v in plan.items() if k != "plan_id"}
        require(plan.get("plan_id") == digest(content) and plan.get("version") == 1
                and plan.get("repo") == REPO and plan.get("coordinator") == str(self.coordinator)
                and allowed(plan.get("branch")), "API plan identity")
        return plan

    def plan(self):
        return self.validate_plan(read(self.directory/"plan.json"))

    def recover_plan(self, scanner):
        """Re-export the exact durable plan after an interrupted local export."""
        marker = read(self.pending)
        require(marker.get("directory") == str(self.directory) and
                isinstance(marker.get("plan"), dict), "API plan recovery requires matching pending record")
        plan = self.validate_plan(marker["plan"])
        require(marker == self.pending_record(plan), "different API plan pending")
        self.validate_current(plan, scanner)
        export = self.directory/"plan.json"
        if export.exists() or export.is_symlink():
            require(read(export) == plan, "API exported plan changed")
        else:
            put_once(export, plan)
        return plan

    def validate_current(self, plan, scanner, submitted=None):
        root = Path(plan["checkout"]).resolve()
        safe_checkout(root, plan["branch"])
        head = gt(root, "rev-parse", "HEAD")
        if submitted is not None and head == submitted:
            require(not gt(root, "status", "--porcelain", "--untracked-files=all") and
                    gt(root, "rev-parse", "HEAD^{tree}") == plan["tree"], "API resumed checkout dirty")
        else:
            require(head == plan["parent"] and staged(root) == plan["entries"] and
                    gt(root, "write-tree") == plan["tree"], "API staged snapshot changed")
        for e in plan["entries"]:
            scanner(root/e["path"], root)
        return root, head

    def prepared(self, plan, require_fresh):
        receipt = read(self.directory/"prepared.json")
        require(receipt.get("repo") == REPO and receipt.get("plan_id") == plan["plan_id"]
                and receipt.get("branch") == plan["branch"] and
                receipt.get("before_refs") == plan["required_refs"], "API preflight mismatch")
        if require_fresh:
            fresh(receipt.get("observed_at"))
        # For a new branch a caller must use a documented create-only operation,
        # never an update/upsert. Existing refs demand a non-forced compare-and-swap.
        method = "create-only" if plan["expected_tip"] is None else "fast-forward"
        require(receipt.get("method") == method, "API wrong ref operation")
        sha = receipt.get("sha")
        require(oid(sha), "API commit identity")
        raw = base64.b64decode(receipt["commit_base64"], validate=True)
        require(len(raw) < 1_000_000, "API commit object too large")
        remote_sha = hashlib.sha1(b"commit "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        require(remote_sha == sha, "API commit bytes mismatch")
        header, sep, message = raw.partition(b"\n\n")
        lines = header.split(b"\n")
        require(sep and [x for x in lines if x.startswith(b"tree ")] ==
                [b"tree "+plan["tree"].encode()] and
                [x for x in lines if x.startswith(b"parent ")] ==
                [b"parent "+plan["parent"].encode()] and
                message in (plan["message"].encode(), plan["message"].encode()+b"\n"),
                "API commit tree, parent or message mismatch")
        return receipt, sha, raw

    def check_pending(self, plan, completed=False):
        if self.pending.exists():
            require(read(self.pending) == self.pending_record(plan),
                    "different API plan pending")
        else:
            require(completed, "API pending plan missing")

    def validate_prepared(self, scanner):
        plan = self.plan()
        self.check_pending(plan)
        self.validate_current(plan, scanner)
        receipt, sha, _ = self.prepared(plan, True)
        marker = dict(plan_id=plan["plan_id"], sha=sha, prepared_digest=digest({k:v for k,v in receipt.items() if k != "observed_at"}))
        path = self.directory/"validated.json"
        if path.exists():
            require(read(path) == marker, "API prepared object changed")
        else:
            put_once(path, marker)
        return sha

    def resume(self, scanner):
        plan = self.plan()
        receipt, sha, raw = self.prepared(plan, False)
        marker = read(self.directory/"validated.json")
        require(marker == dict(plan_id=plan["plan_id"], sha=sha, prepared_digest=digest({k:v for k,v in receipt.items() if k != "observed_at"})),
                "API object not validated before ref operation")
        confirmed = read(self.directory/"confirmed.json")
        expected_after = dict(plan["required_refs"], **{plan["branch"]:sha})
        require(confirmed.get("repo") == REPO and confirmed.get("plan_id") == plan["plan_id"]
                and confirmed.get("branch") == plan["branch"] and confirmed.get("refs") == expected_after,
                "API publication not confirmed")
        fresh(confirmed.get("observed_at"))
        root, head = self.validate_current(plan, scanner, submitted=sha)
        self.check_pending(plan, completed=head==sha)
        # Import exactly the remote commit, not a locally substituted SHA. The
        # staged tree already exists locally, so advancing HEAD leaves it clean.
        require(gt(root, "hash-object", "-t", "commit", "-w", "--stdin", body=raw) == sha,
                "API object import failed")
        if head != sha:
            gt(root, "update-ref", "refs/heads/"+plan["branch"], sha, plan["parent"])
        require(gt(root, "rev-parse", "HEAD") == sha and
                gt(root, "rev-parse", "HEAD^{tree}") == plan["tree"] and
                not gt(root, "status", "--porcelain", "--untracked-files=all"),
                "API local confirmation failed")
        # Existing coordinator recovery marker: it attests the exact accepted
        # local/remote object, not a simulated push.
        marker_path = Path(gt(root, "rev-parse", "--absolute-git-dir"))/"memory-confirmable"
        tmp = marker_path.with_name("memory-confirmable-api-tmp")
        if tmp.exists():
            require(tmp.is_file() and not tmp.is_symlink(), "API unsafe recovery marker")
        tmp.write_text(sha)
        os.replace(tmp, marker_path)
        if self.pending.exists():
            self.pending.unlink()
        return sha
