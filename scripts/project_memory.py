"""Gökbörü memory coordinator. Run from a dedicated, trusted hub checkout."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import time
import tempfile

if __package__:
    from . import project_memory_api as api
else:
    import project_memory_api as api

API_SESSION = None

HUB = "review/project-memory"
REPO = "yunusemrekusdil06-byte/ai-laboratuvarim"
BASE = "0df3306548794d33252c79ded10511e785a3d43f"
M = Path("memory")
VIEWS = ["TASK_LEDGER.md", "HANDOFF.md", ".agents/handoff/LATEST_SESSION.md"]
BINARY_EXTS = {".png", ".webp", ".jpg", ".jpeg", ".ico", ".pdf", ".woff", ".woff2"}
SECRET_RE = re.compile(
    r'(?i)(?:gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|AIz' r'aSy|sk[-_][a-z0-9]{20}|BEGIN [A-Z ]*PRIVATE KEY|(?:password|api_key|secret)\s*=\s*["\x27][^"\x27]{10})'
)
STEPS = {"claim": "CLAIMED", "checkpoint": "IN_PROGRESS", "adopt": "INTERRUPTED", "review": "REVIEW",
         "pause": "INTERRUPTED", "withdraw": "INTERRUPTED", "verify": "VERIFIED", "reopen": "READY",
         "unblock": "READY", "accept": "ACCEPTED"}
ALLOWED = {"claim": {"READY", "INTERRUPTED"}, "checkpoint": {"CLAIMED", "IN_PROGRESS"}, "adopt": {"CLAIMED", "IN_PROGRESS"},
           "review": {"IN_PROGRESS"}, "pause": {"CLAIMED", "IN_PROGRESS"},
           "withdraw": {"REVIEW"},
           "verify": {"REVIEW"}, "reopen": {"REVIEW", "VERIFIED"},
           "unblock": {"BLOCKED"}, "accept": {"VERIFIED"}}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dump(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def taskpath(key):
    require(re.fullmatch(r"[A-Z][A-Z0-9-]{1,39}", key), "task id")
    return M / "tasks" / (key + ".json")


def tasks():
    return [read(p) for p in sorted((M / "tasks").glob("*.json"))]


def advance(t, op, actor, rev, all_tasks, sha=None):
    require(re.fullmatch(r"[a-z][a-z0-9-]{1,23}", actor), "public agent alias")
    require(t["rev"] == rev and t["state"] in ALLOWED[op], "stale or invalid transition")
    t = dict(t, rev=rev + 1, state=STEPS[op])
    if op == "claim":
        for other in all_tasks:
            if other["id"] != t["id"] and other["state"] in {"CLAIMED","IN_PROGRESS","REVIEW"}:
                for k in ("paths","contracts"):
                    require(not set(t[k]).intersection(other[k]), "reserved: " + other["id"])
        gen = t["generation"] + 1
        require(t["paths"], "no approved paths")
        t.update(owner=actor, generation=gen, branch=f'review/work/{t["id"]}/{actor}-{gen}',
                 base=t["remote"] or t["base"], reviewer=None)
    elif op == "withdraw":
        require(actor == t["owner"], "owner mismatch")
        require(t["branch"] and t["remote"] and t["remote"] == t["green"], "no reviewed checkpoint")
        t.update(reviewer=None)
    elif op in ("verify", "reopen"):
        require(actor != t["owner"], "independent review required")
        t.update(reviewer=actor)
    elif op == "unblock":
        t.update(owner=None, reviewer=None)
    elif op == "accept":
        require(actor != t["owner"], "independent review required")
    else:
        require(actor == t["owner"], "owner mismatch")
    if op in ("checkpoint", "adopt"):
        require(re.fullmatch("[0-9a-f]{40}", sha or ""), "missing commit")
        t.update(remote=sha, green=sha)
    return t


def views(items):
    lines = ["# Gökbörü · görev defteri", "", "Bir satır bir görevdir. Revizyon değişmişse önce yeniden oku.", "",
             "| İş | Durum | Sorumlu | Rev | Uzak kayıt |", "|---|---|---|---:|---|"]
    hand = ["# Gökbörü · buradan başla", "",
            "İnceleme tabanı [RC3](https://github.com/" + REPO + "/tree/" + BASE + "). Yayın onayı bekliyor.",
            "", "[İşleyiş](memory/README.md) · [Görevler](TASK_LEDGER.md) · [Ürün](PROJECT_CONTEXT.md) · [Testler](TEST_REGISTRY.md) · [Kararlar](DECISIONS.md) · [Riskler](KNOWN_ISSUES.md) · [Mimari](ARCHITECTURE.md) · [Sıra](ROADMAP.md)",
            "", "Önce görev kaydını ve hedef dalın AGENTS.md dosyasını oku. Uzak kayıt sütunu yalnız doğrulanmış gönderimleri kapsar. Yerelde kalan iş görünmeyebilir.",
            "", "| Görev | Durum / sahip | Sonraki işlem |", "|---|---|---|"]
    states = {item["id"]:item["state"] for item in items}
    for t in items:
        key = t["id"]
        ref = f'[{key}](memory/tasks/{key}.json)'
        who = t["owner"] or "—"
        sha = t["remote"]
        url = f"[{sha[:8]}](https://github.com/{REPO}/commit/{sha})" if sha else "—"
        lines.append(f'| {ref} | {t["state"]} | {who} | {t["rev"]} | {url} |')
        if t["state"] != "ACCEPTED":
            todo = {"REVIEW":"Bağımsız kontrol", "VERIFIED":"Kurucu kabulü bekle",
                    "INTERRUPTED":"Önce eski dalı ve yerel farkı denetle"}.get(t["state"], t["next"])
            pending = [dep for dep in t["deps"] if states[dep] not in {"ACCEPTED","VERIFIED"}]
            if pending:
                todo = "Önce " + ", ".join(pending) + " · " + todo
            hand.append(f'| {ref} | {t["state"]} / {who} | {todo} |')
    hand += ["", "Kayıt zamanı ve işlem geçmişi görev dosyalarında. Eşitleme bekleyen yerel işlemler için merkez bilgisayarındaki git status ve git log kontrol edilir."]
    return {VIEWS[0]: "\n".join(lines)+"\n", VIEWS[1]: "\n".join(hand)+"\n",
            VIEWS[2]: "# Güncel devir\n\n[Merkez](../../HANDOFF.md) · [Eski kayıt](../../memory/legacy-session.md)\n"}


def check():
    items = tasks()
    require(items, "empty memory")
    keys = {t["id"] for t in items}
    require(len(keys) == len(items), "duplicate task")
    for t in items:
        k = t["id"]
        require(read(taskpath(k)) == t and set(t["deps"]) <= keys, k)
        events = sorted((M/"events"/k).glob("*.json"))
        require(len(events) == t["rev"]+1, k+" history")
        prior = None
        for i,p in enumerate(events):
            e = read(p)
            require(p.stem == f"{i:05}" and e["after"]["rev"] == i and e["before"] == prior, k+" chain")
            if i:
                require(advance(prior,e["action"],e["actor"],i-1,[],e["after"]["remote"]) == e["after"], k+" transition")
            prior = e["after"]
            if e.get("action") == "adopt":
                require(e.get("run"), k+" missing adoption evidence")
            if e.get("run"):
                proof = read(M/"runs"/k/p.name)
                require(proof["sha"] == prior["remote"] and proof["task"] == k, k+" receipt")
                if e.get("action") == "adopt":
                    require(proof.get("adopted_from") == (e["before"]["remote"] or e["before"]["base"])
                            and proof.get("founder_approval") is True
                            and proof.get("old_worker_stopped") is True
                            and proof.get("failed") == proof.get("skipped") == 0
                            and proof.get("passed", 0) > 0, k+" adoption proof")
        require(prior == t, k+" projection")
        if t["state"] in {"CLAIMED","IN_PROGRESS","REVIEW"}:
            for other in items:
                if other["id"] != k and other["state"] in {"CLAIMED","IN_PROGRESS","REVIEW"}:
                    for field in ("paths","contracts"):
                        require(not set(t[field]).intersection(other[field]), "duplicate reservation")
    for path,body in views(items).items():
        require(Path(path).read_text() == body, path+" stale")
    rows = read(M/"legacy-index.json")
    for row in rows:
        line = Path(row["source"]).read_bytes().splitlines()[row["line"]-1]
        require(hashlib.sha256(line).hexdigest() == row["digest"], "historic record changed")


def git(root,*args):
    return sp.check_output(["git","-C",str(root),*args],text=True).strip()


def gate(root):
    # Test exactly the staged snapshot. Generated PDFs cannot dirty the worker.
    with tempfile.TemporaryDirectory(prefix="gb-gate-") as tmp:
        git(root,"checkout-index","--all","--prefix="+tmp+"/")
        return run_checks(Path(tmp))


def _pytest_cmd():
    pytest_bin = shutil.which("pytest")
    return [pytest_bin] if pytest_bin else [sys.executable, "-m", "pytest"]


def run_hub_checks(root):
    env = dict(os.environ, GOKBORU_TEST_MODE="1", GOKBORU_DB_GUARD="1", PYTHONPATH=str(root))
    def run(*args):
        return sp.check_output(args, cwd=root, text=True, env=env)
    require("MEMORY_OK" in run(sys.executable, "scripts/project_memory.py", "check"), "memory check")
    require("AST_GUARD_OK" in run(sys.executable, "scripts/ast_guard.py"), "AST")
    out = run(*_pytest_cmd(), "tests/contracts/test_project_memory.py", "-q", "--tb=short")
    passed = re.search(r"(\d+) passed", out)
    require(passed and not re.search(r"\d+ (skipped|failed|xfailed|xpassed|errors?)\b", out), "contracts")
    return dict(passed=int(passed[1]), steps=["MEMORY_OK", "AST_GUARD_OK", "pytest project_memory"],
                warnings=sum(map(int, re.findall(r"(\d+) warnings?\b", out))), failed=0, skipped=0)


def hub_gate(root):
    with tempfile.TemporaryDirectory(prefix="gb-hub-gate-") as tmp:
        git(root, "checkout-index", "--all", "--prefix=" + tmp + "/")
        return run_hub_checks(Path(tmp))


def run_checks(root):
    env = dict(os.environ,GOKBORU_TEST_MODE="1",GOKBORU_DB_GUARD="1")
    def run(*args):
        return sp.check_output(args,cwd=root,text=True,env=env)
    require("AST_GUARD_OK" in run("python3","scripts/ast_guard.py"),"AST")
    files = sorted((root/"gokboru/static").glob("*.js"))
    require(files,"JS missing")
    for p in files:
        run("node","--check",str(p.resolve()))
    out = run("python3","-m","pytest","tests/contracts/","-q","--tb=short")
    passed = re.search(r"(\d+) passed",out)
    require(passed and not re.search(r"\d+ (skipped|failed|xfailed|xpassed|errors?)\b",out),"contracts")
    return dict(passed=int(passed[1]),steps=["AST_GUARD_OK","node --check","pytest contracts"],
                warnings=sum(map(int,re.findall(r"(\d+) warnings?\b",out))),failed=0,skipped=0,js=len(files))


def target(root,branch):
    require(git(root,"branch","--show-current")==branch,"wrong branch")
    urls = {git(root,"remote","get-url",*flags,"--all","origin") for flags in [[],["--push"]]}
    require(len(urls)==1 and urls.pop().removesuffix(".git") in
            {"https://github.com/"+REPO,"git@github.com:"+REPO},"wrong origin")
    return remote(root,branch)


def remote(root,branch):
    if API_SESSION is not None:
        return API_SESSION.remote(branch)
    value = git(root,"ls-remote","--heads","origin","refs/heads/"+branch)
    return value.split()[0] if value else None


def clean(root):
    return not git(root,"status","--porcelain","--untracked-files=all")


def scan_staged_file(file, root):
    require(file.is_file() and not file.is_symlink(), "unsafe path")
    require(file.resolve().is_relative_to(root.resolve()) and not any(x.startswith(".env") for x in file.parts), "private")
    require(file.stat().st_size < 5_000_000, "unsafe path")
    raw = file.read_bytes()
    is_binary = file.suffix.lower() in BINARY_EXTS or b"\x00" in raw
    limit = 5_000_000 if is_binary else 500_000
    require(len(raw) < limit, "unsafe path")
    body = raw.decode("latin-1")
    require(not SECRET_RE.search(body), "private content")


def publish(root, branch, expected, paths, message, validator=None):
    require(target(root,branch)==expected,"remote changed")
    require(not git(root,"diff","--name-only") and not git(root,"ls-files","--others","--exclude-standard"),"unstaged")
    changed = set(git(root,"diff","--cached","--name-only","--no-renames").splitlines())
    require(changed and changed <= set(paths),"scope")
    for p in changed:
        scan_staged_file(root / p, root)
    old_head = git(root,"rev-parse","HEAD")
    tree = git(root,"write-tree")
    proof = (validator or gate)(root)
    require(git(root,"write-tree")==tree and not git(root,"diff","--name-only") and not git(root,"ls-files","--others","--exclude-standard"),"changed during gates")
    require(target(root,branch)==expected, "concurrent writer")
    require(git(root,"rev-parse","HEAD")==old_head, "local branch moved")
    git(root,"status","--short")
    if API_SESSION is not None:
        API_SESSION.prepare(root, branch, expected, changed, message, proof, tree)
    git(root,"commit","-m",message)
    sha = git(root,"rev-parse","HEAD")
    require(git(root,"rev-parse","HEAD^{tree}")==tree,"hook changed tree")
    Path(git(root,"rev-parse","--absolute-git-dir"),"memory-confirmable").write_text(sha)
    git(root,"push","origin",sha+":refs/heads/"+branch)
    require(remote(root,branch)==sha,"push not confirmed")
    return sha,proof


def record(t, op, actor, rev, sha=None, proof=None):
    after = advance(t,op,actor,rev,tasks(),sha)
    k = t["id"]
    name = f'{after["rev"]:05}.json'
    e = dict(before=t,after=after,action=op,actor=actor,run=bool(proof),
             utc=dt.datetime.now(dt.timezone.utc).isoformat())
    path = M/"events"/k/name
    require(not path.exists(),"duplicate event")
    updates = {path:dump(e),taskpath(k):dump(after)}
    if proof:
        updates[M/"runs"/k/name] = dump(dict(proof,sha=after["remote"],task=k))
    updates.update(views([after if x["id"]==k else x for x in tasks()]))
    for p,body in updates.items():
        p = Path(p)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(body)
    check()
    return list(map(str,updates))


def parse_list(values):
    if not values:
        return []
    if isinstance(values, str):
        values = [values]
    return [item.strip() for raw in values for item in str(raw).split(",") if item.strip()]


def reconcile_previous_branch(root, task):
    """Never silently discard a previous generation's unrecorded remote work."""
    if task["branch"]:
        tip = remote(root, task["branch"])
        old = task["remote"] or task["base"]
        require(tip == old or (tip is None and old == task["base"]),
                "reconcile previous branch")


def adoption_approval(args):
    require(getattr(args, "founder_approval", False), "founder approval required")
    require(getattr(args, "old_worker_stopped", False), "old worker stop must be confirmed")
    sha = getattr(args, "expected_commit", None)
    require(re.fullmatch(r"[0-9a-f]{40}", sha or ""), "exact expected commit required")
    return sha


def adopt_checkpoint(root, t, args, tip):
    """Recheck one already-published commit without changing the worker branch."""
    expected = adoption_approval(args)
    require(args.actor == t["owner"] and args.work, "work checkout/owner required")
    old = t["remote"] or t["base"]
    branch = t["branch"]
    require(tip == expected and expected != old, "unexpected remote tip")
    work = Path(args.work).resolve()
    require(work != root and target(work, branch) == expected and clean(work), "checkout mismatch")
    require(git(work, "rev-parse", "HEAD") == expected, "wrong checkout SHA")
    require(git(work, "show", "-s", "--format=%P", expected) == old, "not a direct single-parent child")
    changes = git(work, "diff", "--name-status", "--no-renames", old, expected).splitlines()
    require(changes, "empty adoption")
    for line in changes:
        status, sep, path = line.partition("\t")
        require(sep and status in {"A", "M"} and path in t["paths"], "adoption scope or deletion")
        scan_staged_file(work / path, work)
    proof = gate(work)
    require(proof.get("passed", 0) > 0 and proof.get("failed") == proof.get("skipped") == 0,
            "adoption gate incomplete")
    require(clean(work) and git(work, "rev-parse", "HEAD") == expected
            and target(work, branch) == expected and remote(root, branch) == expected, "adoption changed")
    return expected, dict(proof, adopted_from=old, founder_approval=True, old_worker_stopped=True)


def recover_hub(root, args, head, tip):
    """Replay only the exact, validated, single-event local hub commit."""
    marker = Path(git(root, "rev-parse", "--absolute-git-dir"), "memory-confirmable")
    if not marker.is_file() or marker.read_text() != head:
        return None
    op = args.op
    rev = 0 if op == "create" else args.rev + 1
    task = taskpath(args.task)
    event = M / "events" / args.task / f"{rev:05}.json"
    if not task.is_file() or not event.is_file():
        return None
    current, e = read(task), read(event)
    if not (e["after"] == current and e["actor"] == args.actor and e["action"] == op):
        return None
    if op == "create":
        expected = {
            "title": args.title,
            "state": getattr(args, "state", None) or "READY",
            "base": getattr(args, "base", None) or BASE,
            "paths": parse_list(getattr(args, "paths", None)),
            "contracts": parse_list(getattr(args, "contracts", None)),
            "deps": parse_list(getattr(args, "deps", None)),
            "accept": getattr(args, "accept", None) or args.title,
            "next": getattr(args, "next", None) or args.title,
        }
        require(all(current[k] == v for k, v in expected.items()), "different create request")
    if op == "accept":
        require(getattr(args, "founder_approval", False), "founder approval required")
    if op == "adopt":
        require(adoption_approval(args) == current["remote"], "different adoption request")
        require(remote(root, current["branch"]) == current["remote"], "reconcile branch")
    parents = git(root, "show", "-s", "--format=%P", head).split()
    require(len(parents) == 1 and tip in {parents[0], head}, "hub recovery conflict")
    require(git(root, "show", "-s", "--format=%s", head) ==
            f"Memory {args.task} {op} rev {rev}", "unrecognized hub recovery")
    paths = {str(task), str(event), *VIEWS}
    if e.get("run"):
        paths.add(str(M / "runs" / args.task / event.name))
    changed = set(git(root, "diff", "--name-only", "--no-renames", parents[0], head).splitlines())
    require({str(task), str(event)} <= changed <= paths, "hub recovery scope")
    if tip != head:
        # Validate the still-unpublished commit, not an unrelated index or revision.
        for path in changed:
            scan_staged_file(root / path, root)
        check()
        hub_gate(root)
        require(clean(root) and git(root, "rev-parse", "HEAD") == head
                and target(root, HUB) == tip, "hub recovery changed")
        if op == "claim" and e["before"]:
            reconcile_previous_branch(root, e["before"])
            require(not remote(root, current["branch"]), "occupied branch")
        if op in ("checkpoint", "withdraw", "adopt"):
            require(remote(root, current["branch"]) == current["remote"], "reconcile branch")
        require(API_SESSION is None, "API recovery requires confirmed remote object; resume first")
        git(root, "push", "origin", head + ":refs/heads/" + HUB)
        require(remote(root, HUB) == head, "hub recovery not confirmed")
    print(head, flush=True)
    return rev


def transaction(args):
    root = Path.cwd()
    require(not api.pending_path(root).exists(), "API plan pending; resume first")
    head = git(root,"rev-parse","HEAD")
    tip = target(root, HUB)
    require(clean(root), "sync hub first")
    check()
    recovered = recover_hub(root, args, head, tip)
    if recovered is not None:
        return recovered
    require(tip == head, "sync hub first")
    op = args.op
    actor = args.actor
    if op == "create":
        tp = taskpath(args.task)
        require(not tp.exists(), "task already exists")
        require(re.fullmatch(r"[a-z][a-z0-9-]{1,23}", actor), "public agent alias")
        title = getattr(args, "title", None)
        require(title, "title required")
        state = getattr(args, "state", None) or "READY"
        require(state in {"READY", "BLOCKED"}, "invalid initial state")
        base = getattr(args, "base", None) or BASE
        require(re.fullmatch(r"[0-9a-f]{40}", base), "invalid base")
        paths = parse_list(getattr(args, "paths", None))
        contracts = parse_list(getattr(args, "contracts", None))
        deps = parse_list(getattr(args, "deps", None))
        require(paths, "no approved paths")
        all_items = tasks()
        keys = {x["id"] for x in all_items}
        require(set(deps) <= keys, "unknown deps")
        t = {
            "accept": getattr(args, "accept", None) or title,
            "base": base,
            "branch": None,
            "contracts": contracts,
            "deps": deps,
            "generation": 0,
            "green": None,
            "id": args.task,
            "next": getattr(args, "next", None) or title,
            "owner": None,
            "paths": paths,
            "remote": None,
            "rev": 0,
            "reviewer": None,
            "state": state,
            "title": title,
        }
        ev_path = M / "events" / args.task / "00000.json"
        require(not ev_path.exists(), "duplicate event")
        ev = {
            "action": "create",
            "actor": actor,
            "after": t,
            "before": None,
            "run": False,
            "utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        updates = {ev_path: dump(ev), tp: dump(t)}
        updates.update(views(sorted([*all_items, t], key=lambda x: x["id"])))
        for p, body in updates.items():
            p = Path(p)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        check()
        paths_out = list(map(str, updates))
        git(root, "add", "--", *paths_out)
        print(publish(root, HUB, head, paths_out, f"Memory {args.task} create rev 0", validator=hub_gate)[0], flush=True)
        return 0
    t = read(taskpath(args.task))
    rev = args.rev
    sha = proof = None
    if op == "accept":
        require(getattr(args, "founder_approval", False), "founder approval required")
    if op == "claim":
        require(all(read(taskpath(k))["state"] in {"VERIFIED","ACCEPTED"} for k in t["deps"]), "dependencies")
        proposed = advance(t,op,actor,rev,tasks())
        reconcile_previous_branch(root, t)
        require(not remote(root,proposed["branch"]), "occupied branch")
    if op in ("checkpoint","adopt","verify","review","pause","withdraw"):
        require(t["rev"]==rev and t["state"] in ALLOWED[op],"stale")
        branch = t["branch"]
        old = t["remote"] or t["base"]
        tip = remote(root,branch)
        if op == "adopt":
            sha, proof = adopt_checkpoint(root, t, args, tip)
        elif op == "checkpoint":
            require(actor==t["owner"] and args.work, "work checkout/owner required")
            work = Path(args.work).resolve()
            require(target(work,branch)==tip and work!=root,"checkout mismatch")
            local = git(work,"rev-parse","HEAD")
            if local == old:
                require(tip==old or (tip is None and old==t["base"]), "unexpected tip")
                if clean(work):
                    return rev
                if getattr(args,"watch",False) and (not git(work,"diff","--cached","--name-only") or
                        git(work,"diff","--name-only") or git(work,"ls-files","--others","--exclude-standard")):
                    print("LOCAL_ONLY: waiting for an explicitly staged, consistent change",flush=True)
                    return rev
                sha,proof = publish(work,branch,tip,t["paths"],f'memory {t["id"]} generation {t["generation"]} rev {rev}')
            else:
                require(clean(work) and git(work,"show","-s","--format=%P",local)==old and (tip==local or tip==old or (tip is None and old==t["base"])),
                        "unconfirmed commit, inspect first")
                require(git(work,"show","-s","--format=%s",local)==f'memory {t["id"]} generation {t["generation"]} rev {rev}',"unrecognized recovery")
                require(set(git(work,"diff","--no-renames","--name-only",old,local).splitlines())<=set(t["paths"]), "out of scope")
                sha,proof = local,gate(work)
                require(clean(work) and git(work,"rev-parse","HEAD")==local, "recovery changed")
                if tip!=local:
                    require(Path(git(work,"rev-parse","--absolute-git-dir"),"memory-confirmable").read_text()==local,"unrecognized local commit")
                    require(target(work,branch)==tip,"recovery conflict")
                    require(API_SESSION is None, "API recovery requires confirmed remote object; resume first")
                    git(work,"push","origin",local+":refs/heads/"+branch)
                    require(remote(work,branch)==local,"recovery not confirmed")
        elif op=="verify":
            require(actor!=t["owner"] and tip==old and args.work, "independent checkout required")
            work = Path(args.work).resolve()
            require(clean(work) and git(work,"rev-parse","HEAD")==old,"review SHA")
            proof = gate(work)
        else:
            require(tip==old or (op=="pause" and tip is None and old==t["base"]), "reconcile branch")
    updates = record(t,op,actor,rev,sha,proof)
    git(root,"add","--",*updates)

    def validate_hub(path):
        receipt = hub_gate(path)
        if op == "claim":
            reconcile_previous_branch(root, t)
            require(not remote(root, proposed["branch"]), "occupied branch")
        if op in ("withdraw", "adopt"):
            require(remote(root, t["branch"]) == (sha if op == "adopt" else t["remote"]), "reconcile branch")
        return receipt

    print(publish(root,HUB,head,updates,f'Memory {t["id"]} {op} rev {rev+1}',validator=validate_hub)[0],flush=True)
    return rev+1


def run_watch(args, lock, sleep=time.sleep):
    failures = 0
    while True:
        locked = False
        delay = None
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
            args.rev = transaction(args)
            failures = 0
        except (BlockingIOError, sp.CalledProcessError, OSError, TimeoutError) as exc:
            if not getattr(args, "watch", False):
                raise
            failures += 1
            delay = min(300, 15 * 2 ** min(failures - 1, 5))
            print(f"WATCH_RETRY({failures}): {type(exc).__name__}; sleeping {delay}s", flush=True)
        finally:
            if locked:
                fcntl.flock(lock, fcntl.LOCK_UN)
        if delay is not None:
            sleep(delay)
            continue
        if not getattr(args, "watch", False):
            break
        sleep(300)


def main():
    global API_SESSION
    API_SESSION = None
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("op", choices=["check", "create", "api-validate", "api-resume", *ALLOWED])
    p.add_argument("task", nargs="?")
    p.add_argument("--rev", type=int)
    p.add_argument("--actor")
    p.add_argument("--work")
    p.add_argument("--watch", action="store_true")
    p.add_argument("--api-session")
    p.add_argument("--founder-approval", action="store_true")
    p.add_argument("--old-worker-stopped", action="store_true")
    p.add_argument("--expected-commit")
    p.add_argument("--title")
    p.add_argument("--paths", nargs="+")
    p.add_argument("--contracts", nargs="+")
    p.add_argument("--deps", nargs="+")
    p.add_argument("--base")
    p.add_argument("--state", choices=["READY", "BLOCKED"], default="READY")
    a = p.parse_args()
    if a.op == "check":
        check()
        print("MEMORY_OK")
        return
    if a.op in {"api-validate", "api-resume"}:
        require(a.api_session and not a.watch, "explicit API session required")
        session = api.ApiSession(a.api_session, Path.cwd())
        with open(git(".", "rev-parse", "--git-path", "project-memory.lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            sha = (session.validate_prepared if a.op == "api-validate" else session.resume)(scan_staged_file)
        print(("API_VALIDATED " if a.op == "api-validate" else "API_RESUMED ") + sha)
        return
    require(not api.pending_path(Path.cwd()).exists(), "API plan pending; resume first")
    if a.api_session:
        require(not a.watch, "API watch is not supported")
        API_SESSION = api.ApiSession(a.api_session, Path.cwd(), observe=True)
    if a.op == "create":
        require(a.task and a.actor and a.title, "task, actor, title")
    else:
        require(a.task and a.actor and a.rev is not None, "task, actor, rev")
    require(not a.watch or a.op == "checkpoint", "watch only for checkpoint")
    with open(git(".", "rev-parse", "--git-path", "project-memory.lock"), "a") as lock:
        try:
            run_watch(a, lock)
        except api.ApiPending as pending:
            print("API_PENDING " + str(pending), flush=True)
            sys.exit(75)


if __name__ == "__main__":
    main()
