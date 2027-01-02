from pathlib import Path
import shutil
import subprocess
import pytest
from scripts import project_memory as pm

ROOT = Path(__file__).resolve().parents[2]


def seed():
    return pm.read(ROOT/"memory/tasks/UI-MD-01.json")


def test_memory_projection(monkeypatch):
    monkeypatch.chdir(ROOT)
    pm.check()
    assert len(pm.read(pm.M/"legacy-index.json")) == 70


def test_exclusive_claim_and_contracts():
    t = seed()
    t.update(state="READY",rev=0,generation=0)
    active = pm.advance(t,"claim","agent-a",0,[])
    assert active["branch"] == "review/work/UI-MD-01/agent-a-1"
    with pytest.raises(ValueError):
        pm.advance(active,"claim","agent-b",0,[])
    with pytest.raises(ValueError):
        pm.advance(dict(t,id="OTHER",paths=["other.py"]),"claim","agent-b",0,[active])
    with pytest.raises(ValueError):
        pm.advance(dict(t,id="OTHER",contracts=[]),"claim","agent-b",0,[active])


def test_interruption_generation_and_independence():
    t = dict(seed(),state="READY",rev=0,generation=0)
    a = pm.advance(t,"claim","one",0,[])
    paused = pm.advance(a,"pause","one",1,[])
    b = pm.advance(paused,"claim","two",2,[])
    assert b["generation"] == 2
    with pytest.raises(ValueError):
        pm.advance(b,"checkpoint","one",3,[],"a"*40)
    c = pm.advance(b,"checkpoint","two",3,[],"a"*40)
    d = pm.advance(c,"review","two",4,[])
    with pytest.raises(ValueError):
        pm.advance(d,"verify","two",5,[])
    assert pm.advance(d,"verify","one",5,[])["state"] == "VERIFIED"


def test_broken_projection(tmp_path,monkeypatch):
    shutil.copytree(ROOT/"memory",tmp_path/"memory")
    monkeypatch.chdir(tmp_path)
    p = pm.taskpath("UI-MD-01")
    p.write_text(pm.dump(dict(pm.read(p),rev=999)))
    with pytest.raises(ValueError,match="history"):
        pm.check()


def test_bare_push_and_crash_recovery(tmp_path,monkeypatch):
    # Local, disposable remotes only. Stub the expensive recursive inner gate.
    monkeypatch.chdir(tmp_path)
    subprocess.check_call(["git","init","-q","--bare","remote.git"])
    w = tmp_path/"worker"
    branch = "review/work/SYNTH/one-1"
    subprocess.check_call(["git","init","-q","-b",branch,str(w)])
    def g(*args):
        return pm.git(w,*args)
    g("config","user.name","test")
    g("config","user.email","test@example.invalid")
    g("remote","add","origin",str(tmp_path/"remote.git"))
    g("commit","--allow-empty","-m","base")
    old = g("rev-parse","HEAD")
    (w/"note.md").write_text("demo")
    g("add","note.md")
    with pytest.raises(ValueError,match="wrong branch"):
        pm.target(w,"deploy/render-live")
    with pytest.raises(ValueError,match="wrong origin"):
        pm.target(w,branch)
    monkeypatch.setattr(pm,"target",pm.remote)
    with pytest.raises(ValueError,match="scope"):
        pm.publish(w,branch,None,["other"],"test")
    def fail(path):
        raise ValueError("gate")
    monkeypatch.setattr(pm,"gate",fail)
    with pytest.raises(ValueError,match="gate"):
        pm.publish(w,branch,None,["note.md"],"test")
    assert pm.remote(w,branch) is None
    monkeypatch.setattr(pm,"gate",lambda path: {"passed":1})
    sha,_ = pm.publish(w,branch,None,["note.md"],"memory SYNTH generation 1 rev 1")
    assert pm.remote(w,branch)==sha
    assert g("rev-parse","HEAD^")==old
    with pytest.raises(ValueError,match="remote changed"):
        pm.publish(w,branch,None,["note.md"],"duplicate")
    assert g("rev-list","--count","HEAD")=="2"


def test_coordinator_reconnects_after_work_push(tmp_path,monkeypatch):
    from types import SimpleNamespace
    hub = tmp_path/"hub"
    w = tmp_path/"w"
    k = "DEMO"
    dest = tmp_path/"remote.git"
    subprocess.check_call(["git","init","-q","--bare",str(dest)])
    for root,branch in [(hub,pm.HUB),(w,"review/work/DEMO/one-1")]:
        subprocess.check_call(["git","init","-q","-b",branch,str(root)])
        pm.git(root,"config","user.email","test@example.invalid")
        pm.git(root,"config","user.name","demo")
        pm.git(root,"remote","add","origin",str(dest))
    pm.git(w,"commit","--allow-empty","-m","base")
    base = pm.git(w,"rev-parse","HEAD")
    monkeypatch.chdir(hub)
    t = dict(seed(),id=k,rev=0,generation=0,paths=["note.md"],deps=[],owner=None,
             state="READY",remote=None,base=base,branch=None)
    for p,body in {**pm.views([t]),pm.taskpath(k):pm.dump(t),
                   pm.M/"events"/k/"00000.json":pm.dump(dict(before=None,after=t)),
                   pm.M/"legacy-index.json":"[] "}.items():
        Path(p).parent.mkdir(parents=True,exist_ok=True)
        Path(p).write_text(body)
    pm.git(hub,"add","--","memory",*pm.VIEWS)
    pm.git(hub,"commit","-m","initial")
    pm.git(hub,"push","origin",pm.HUB)
    monkeypatch.setattr(pm,"target",pm.remote)
    monkeypatch.setattr(pm,"gate",lambda path: {"passed":1})
    monkeypatch.setattr(pm,"hub_gate",lambda path: {"passed":1})
    args = SimpleNamespace(task=k,actor="one",op="claim",rev=0,work=w)
    assert pm.transaction(args)==1
    args.rev,args.op = 1,"checkpoint"
    (w/"note.md").write_text("synthetic")
    pm.git(w,"add","note.md")
    original = pm.record
    def crash(*args):
        raise RuntimeError("interrupted")
    monkeypatch.setattr(pm,"record",crash)
    with pytest.raises(RuntimeError,match="interrupted"):
        pm.transaction(args)
    monkeypatch.setattr(pm,"record",original)
    sha = pm.git(w,"rev-parse","HEAD")
    assert pm.transaction(args)==2
    assert pm.read(pm.taskpath(k))["remote"]==sha
    assert pm.git(w,"rev-list","--count","HEAD")=="2"
    args.rev=2
    assert pm.transaction(args)==2
    assert len(list((pm.M/"runs"/k).glob("*.json")))==1


def test_binary_limit_and_secret_scan(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.check_call(["git", "init", "-q", "--bare", "remote.git"])
    w = tmp_path / "worker"
    branch = "review/work/BIN/one-1"
    subprocess.check_call(["git", "init", "-q", "-b", branch, str(w)])
    pm.git(w, "config", "user.name", "test")
    pm.git(w, "config", "user.email", "test@example.invalid")
    pm.git(w, "remote", "add", "origin", str(tmp_path / "remote.git"))
    pm.git(w, "commit", "--allow-empty", "-m", "base")
    monkeypatch.setattr(pm, "target", pm.remote)
    monkeypatch.setattr(pm, "gate", lambda path: {"passed": 1})

    (w / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00" + b"A" * 600_000)
    pm.git(w, "add", "shot.png")
    sha, _ = pm.publish(w, branch, None, ["shot.png"], "binary ok")
    assert pm.remote(w, branch) == sha

    (w / "big.txt").write_bytes(b"x" * 500_100)
    pm.git(w, "add", "big.txt")
    with pytest.raises(ValueError, match="unsafe path"):
        pm.publish(w, branch, sha, ["big.txt"], "too large text")
    pm.git(w, "reset", "-q", "HEAD", "--", "big.txt")
    (w / "big.txt").unlink()

    for bad_name, token in [
        ("eleven.txt", "sk_" + "a1b2c3d4e5f6g7h8i9j0k1"),
        ("eleven_cap.txt", "Sk_" + "a1b2c3d4e5f6g7h8i9j0k1"),
        ("openai.txt", "sk-" + "a1b2c3d4e5f6g7h8i9j0k1"),
    ]:
        (w / bad_name).write_text(f"token={token}\n")
        pm.git(w, "add", bad_name)
        with pytest.raises(ValueError, match="private content"):
            pm.publish(w, branch, sha, [bad_name], "secret")
        pm.git(w, "reset", "-q", "HEAD", "--", bad_name)
        (w / bad_name).unlink()


def test_hub_gate_isolation_and_lifecycle_ops(tmp_path, monkeypatch):
    from types import SimpleNamespace

    # 1. hub_gate isolation: calls run_hub_checks on staged copy, never run_checks
    called = []
    monkeypatch.setattr(pm, "run_checks", lambda p: (_ for _ in ()).throw(AssertionError("full gate called")))
    monkeypatch.setattr(pm, "run_hub_checks", lambda p: called.append(p) or {"passed": 9})

    hub = tmp_path / "hub"
    dest = tmp_path / "remote.git"
    subprocess.check_call(["git", "init", "-q", "--bare", str(dest)])
    subprocess.check_call(["git", "init", "-q", "-b", pm.HUB, str(hub)])
    pm.git(hub, "config", "user.email", "test@example.invalid")
    pm.git(hub, "config", "user.name", "demo")
    pm.git(hub, "remote", "add", "origin", str(dest))
    monkeypatch.chdir(hub)
    (hub / "memory" / "tasks").mkdir(parents=True)
    (hub / "memory" / "events").mkdir(parents=True)
    (hub / "memory" / "legacy-index.json").write_text("[]\n")
    t0 = dict(seed(), id="BASE-01", rev=0, generation=0, paths=["a.py"], deps=[], owner=None,
              state="READY", remote=None, branch=None)
    t_ver = dict(seed(), id="VER-01", rev=0, generation=1, paths=["b.py"], deps=[], owner="agent-a",
                 reviewer="agent-b", state="VERIFIED", remote=None, branch=None)
    for p, body in {
        **pm.views([t0, t_ver]),
        pm.taskpath("BASE-01"): pm.dump(t0),
        pm.M / "events" / "BASE-01" / "00000.json": pm.dump(dict(before=None, after=t0)),
        pm.taskpath("VER-01"): pm.dump(t_ver),
        pm.M / "events" / "VER-01" / "00000.json": pm.dump(dict(before=None, after=t_ver)),
    }.items():
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).write_text(body)
    pm.git(hub, "add", "--", "memory", *pm.VIEWS)
    pm.git(hub, "commit", "-m", "init")
    pm.git(hub, "push", "origin", pm.HUB)
    monkeypatch.setattr(pm, "target", pm.remote)

    # 2. create command creates events/00000.json + tasks/<ID>.json + VIEWS via hub_gate
    args = SimpleNamespace(
        op="create", task="NEW-01", actor="agent-a", title="Yeni görev",
        paths=["scripts/project_memory.py"], contracts=["memory"], deps=["BASE-01"],
        base=None, state="BLOCKED",
    )
    assert pm.transaction(args) == 0
    assert len(called) == 1
    created = pm.read(pm.taskpath("NEW-01"))
    assert created["state"] == "BLOCKED" and created["rev"] == 0
    assert (pm.M / "events" / "NEW-01" / "00000.json").exists()
    assert "NEW-01" in Path("TASK_LEDGER.md").read_text()

    # 3. unblock: BLOCKED -> READY, owner=None, reviewer=None
    unblocked = pm.advance(dict(created, owner="old", reviewer="rev"), "unblock", "agent-a", 0, [])
    assert unblocked["state"] == "READY" and unblocked["owner"] is None and unblocked["reviewer"] is None
    assert pm.transaction(SimpleNamespace(op="unblock", task="NEW-01", actor="agent-a", rev=0)) == 1
    assert pm.read(pm.taskpath("NEW-01"))["state"] == "READY"

    # 4. accept: VERIFIED -> ACCEPTED requires actor != owner and --founder-approval
    with pytest.raises(ValueError, match="independent review"):
        pm.advance(t_ver, "accept", "agent-a", 0, [])
    with pytest.raises(ValueError, match="founder approval"):
        pm.transaction(SimpleNamespace(op="accept", task="VER-01", actor="founder", rev=0, founder_approval=False))
    assert pm.transaction(SimpleNamespace(op="accept", task="VER-01", actor="founder", rev=0, founder_approval=True)) == 1
    assert pm.read(pm.taskpath("VER-01"))["state"] == "ACCEPTED"


def test_watch_transient_recovery_and_lock_release(tmp_path, monkeypatch):
    import fcntl
    from types import SimpleNamespace

    lock_file = tmp_path / "project-memory.lock"
    lock_file.write_text("")

    # 1. Lock is released even if transaction raises a non-transient error
    monkeypatch.setattr(pm, "transaction", lambda a: (_ for _ in ()).throw(RuntimeError("boom")))
    with open(lock_file, "a") as lock:
        with pytest.raises(RuntimeError, match="boom"):
            pm.run_watch(SimpleNamespace(watch=False, rev=0), lock)
    with open(lock_file, "a") as check_lock:
        fcntl.flock(check_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(check_lock, fcntl.LOCK_UN)

    # 2. Watch mode catches transient errors with exponential backoff and recovers
    outcomes = iter([
        BlockingIOError("busy"),
        subprocess.CalledProcessError(1, "git"),
        OSError("net"),
        TimeoutError("slow"),
        OSError("retry"),
        OSError("capped"),
        42,
    ])
    def flaky_tx(a):
        res = next(outcomes)
        if isinstance(res, BaseException):
            raise res
        return res

    monkeypatch.setattr(pm, "transaction", flaky_tx)
    delays = []
    def fake_sleep(sec):
        delays.append(sec)
        if len(delays) == 7:
            raise StopIteration("done")

    args = SimpleNamespace(watch=True, rev=0)
    with open(lock_file, "a") as lock:
        with pytest.raises(StopIteration, match="done"):
            pm.run_watch(args, lock, sleep=fake_sleep)
    assert delays == [15, 30, 60, 120, 240, 300, 60]
    assert args.rev == 42
    with open(lock_file, "a") as check_lock:
        fcntl.flock(check_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(check_lock, fcntl.LOCK_UN)


@pytest.fixture
def recovery_hub(tmp_path, monkeypatch):
    from types import SimpleNamespace

    hub = tmp_path / "hub"
    dest = tmp_path / "remote.git"
    subprocess.check_call(["git", "init", "-q", "--bare", str(dest)])
    subprocess.check_call(["git", "init", "-q", "-b", pm.HUB, str(hub)])
    pm.git(hub, "config", "user.email", "test@example.invalid")
    pm.git(hub, "config", "user.name", "demo")
    pm.git(hub, "remote", "add", "origin", str(dest))
    monkeypatch.chdir(hub)
    t = dict(seed(), id="DEMO", rev=0, generation=0, paths=["note.md"], deps=[],
             owner=None, state="READY", remote=None, branch=None)
    for p, body in {**pm.views([t]), pm.taskpath("DEMO"): pm.dump(t),
                    pm.M / "events/DEMO/00000.json": pm.dump(dict(before=None, after=t)),
                    pm.M / "legacy-index.json": "[]\n"}.items():
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).write_text(body)
    pm.git(hub, "add", "--", "memory", *pm.VIEWS)
    pm.git(hub, "commit", "-m", "initial")
    pm.git(hub, "push", "origin", pm.HUB)
    monkeypatch.setattr(pm, "target", pm.remote)
    monkeypatch.setattr(pm, "hub_gate", lambda path: {"passed": 1})
    return hub, SimpleNamespace(task="DEMO", actor="one", op="claim", rev=0)


@pytest.mark.parametrize("sent", [False, True])
def test_hub_push_interruption_replays_exact_event(recovery_hub, monkeypatch, sent):
    hub, args = recovery_hub
    original = pm.git

    def fail_once(root, *cmd):
        if cmd[:2] == ("push", "origin") and root == hub:
            if sent:
                original(root, *cmd)
            raise subprocess.CalledProcessError(1, "git push")
        return original(root, *cmd)

    monkeypatch.setattr(pm, "git", fail_once)
    with pytest.raises(subprocess.CalledProcessError):
        pm.transaction(args)
    monkeypatch.setattr(pm, "git", original)
    head = pm.git(hub, "rev-parse", "HEAD")
    assert pm.transaction(args) == 1
    assert pm.remote(hub, pm.HUB) == head
    assert pm.git(hub, "rev-list", "--count", "HEAD") == "2"
    assert len(list((pm.M / "events/DEMO").glob("*.json"))) == 2


def test_claim_refuses_late_old_worker_push(recovery_hub):
    hub, args = recovery_hub
    assert pm.transaction(args) == 1
    args.op, args.rev = "pause", 1
    assert pm.transaction(args) == 2
    prior = pm.read(pm.taskpath("DEMO"))
    pm.git(hub, "push", "origin", "HEAD:refs/heads/" + prior["branch"])
    args.op, args.actor, args.rev = "claim", "two", 2
    with pytest.raises(ValueError, match="reconcile previous branch"):
        pm.transaction(args)
    assert pm.read(pm.taskpath("DEMO")) == prior


def test_backoff_releases_lock_before_sleep(tmp_path, monkeypatch):
    import fcntl
    from types import SimpleNamespace

    lock_file = tmp_path / "lock"
    monkeypatch.setattr(pm, "transaction", lambda a: (_ for _ in ()).throw(OSError("offline")))

    def sleep(_):
        with lock_file.open("a") as independent:
            fcntl.flock(independent, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(independent, fcntl.LOCK_UN)
        raise StopIteration

    with lock_file.open("a") as lock:
        with pytest.raises(StopIteration):
            pm.run_watch(SimpleNamespace(watch=True, rev=0), lock, sleep=sleep)


def test_hub_recovery_refuses_different_request(recovery_hub, monkeypatch):
    hub, args = recovery_hub
    original = pm.git

    def fail_push(root, *cmd):
        if cmd[:2] == ("push", "origin") and root == hub:
            raise subprocess.CalledProcessError(1, "git push")
        return original(root, *cmd)

    monkeypatch.setattr(pm, "git", fail_push)
    with pytest.raises(subprocess.CalledProcessError):
        pm.transaction(args)
    monkeypatch.setattr(pm, "git", original)
    tip = pm.remote(hub, pm.HUB)
    args.actor = "two"
    with pytest.raises(ValueError, match="sync hub first"):
        pm.transaction(args)
    assert pm.remote(hub, pm.HUB) == tip


def test_claim_allows_clean_paused_generation(recovery_hub):
    hub, args = recovery_hub
    assert pm.transaction(args) == 1
    args.op, args.rev = "pause", 1
    assert pm.transaction(args) == 2
    args.op, args.actor, args.rev = "claim", "two", 2
    assert pm.transaction(args) == 3
    assert pm.read(pm.taskpath("DEMO"))["branch"] == "review/work/DEMO/two-2"


def test_owner_can_withdraw_review_but_never_self_verify():
    t = dict(seed(), state="READY", rev=0, generation=0)
    a = pm.advance(t, "claim", "one", 0, [])
    b = pm.advance(a, "checkpoint", "one", 1, [], "a"*40)
    review = pm.advance(b, "review", "one", 2, [])
    with pytest.raises(ValueError):
        pm.advance(review, "withdraw", "two", 3, [])
    with pytest.raises(ValueError):
        pm.advance(review, "withdraw", "one", 2, [])
    with pytest.raises(ValueError):
        pm.advance(review, "verify", "one", 3, [])
    paused = pm.advance(review, "withdraw", "one", 3, [])
    assert paused["state"] == "INTERRUPTED"
    assert paused["remote"] == paused["green"] == review["remote"]
    assert paused["branch"] == review["branch"]
    assert paused["reviewer"] is None
    successor = pm.advance(paused, "claim", "one", 4, [])
    assert successor["base"] == review["remote"] and successor["generation"] == 2
    verified = pm.advance(review, "verify", "two", 3, [])
    with pytest.raises(ValueError):
        pm.advance(verified, "withdraw", "one", 4, [])


def make_review_checkpoint(hub, args):
    assert pm.transaction(args) == 1
    task = pm.read(pm.taskpath("DEMO"))
    sha = pm.git(hub, "rev-parse", "HEAD")
    pm.git(hub, "push", "origin", "HEAD:refs/heads/" + task["branch"])
    paths = pm.record(task, "checkpoint", "one", 1, sha, {"passed": 1})
    pm.git(hub, "add", "--", *paths)
    pm.git(hub, "commit", "-m", "synthetic checkpoint")
    pm.git(hub, "push", "origin", pm.HUB)
    args.op, args.rev = "review", 2
    assert pm.transaction(args) == 3
    args.op, args.rev = "withdraw", 3
    return pm.read(pm.taskpath("DEMO"))


def test_withdraw_review_refuses_changed_worker_and_stale_review(recovery_hub):
    hub, args = recovery_hub
    review = make_review_checkpoint(hub, args)
    pm.git(hub, "push", "origin", "HEAD:refs/heads/" + review["branch"])
    with pytest.raises(ValueError, match="reconcile branch"):
        pm.transaction(args)
    assert pm.read(pm.taskpath("DEMO")) == review


def test_withdraw_interrupted_hub_push_rechecks_worker(recovery_hub, monkeypatch):
    hub, args = recovery_hub
    review = make_review_checkpoint(hub, args)
    original = pm.git
    def fail_hub_push(root, *cmd):
        if root == hub and cmd[:2] == ("push", "origin"):
            raise subprocess.CalledProcessError(1, "git push")
        return original(root, *cmd)
    monkeypatch.setattr(pm, "git", fail_hub_push)
    with pytest.raises(subprocess.CalledProcessError):
        pm.transaction(args)
    monkeypatch.setattr(pm, "git", original)
    recorded = pm.read(pm.taskpath("DEMO"))
    assert recorded["state"] == "INTERRUPTED" and recorded["remote"] == review["remote"]
    prior_tip = pm.remote(hub, pm.HUB)
    pm.git(hub, "push", "origin", "HEAD:refs/heads/" + review["branch"])
    with pytest.raises(ValueError, match="reconcile branch"):
        pm.transaction(args)
    assert pm.remote(hub, pm.HUB) == prior_tip


def test_secret_scan_distinguishes_regex_prefixes_from_full_tokens(tmp_path):
    definition = tmp_path / "detector.js"
    definition.write_text(r"const re = /ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}/g;")
    pm.scan_staged_file(definition, tmp_path)
    for prefix in ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"):
        definition.write_text("const example = '" + prefix + "a1"*18 + "';")
        with pytest.raises(ValueError, match="private content"):
            pm.scan_staged_file(definition, tmp_path)


def test_withdraw_review_preserves_receipt_and_replays_once(recovery_hub):
    hub, args = recovery_hub
    review = make_review_checkpoint(hub, args)
    assert pm.transaction(args) == 4
    head = pm.git(hub, "rev-parse", "HEAD")
    current = pm.read(pm.taskpath("DEMO"))
    assert current["state"] == "INTERRUPTED"
    assert current["remote"] == current["green"] == review["remote"]
    assert current["reviewer"] is None
    assert pm.transaction(args) == 4
    assert pm.git(hub, "rev-parse", "HEAD") == head
    assert len(list((pm.M / "runs/DEMO").glob("*.json"))) == 1


@pytest.fixture
def adoption_case(recovery_hub, monkeypatch):
    hub, args = recovery_hub
    w = hub.parent / "worker"
    branch = "review/work/DEMO/one-1"
    subprocess.check_call(["git", "init", "-q", "-b", branch, str(w)])
    pm.git(w, "config", "user.name", "test")
    pm.git(w, "config", "user.email", "test@example.invalid")
    pm.git(w, "remote", "add", "origin", str(hub.parent / "remote.git"))
    (w / "note.md").write_text("base")
    pm.git(w, "add", "note.md")
    pm.git(w, "commit", "-m", "base")
    t = pm.read(pm.taskpath("DEMO"))
    t["base"] = pm.git(w, "rev-parse", "HEAD")
    pm.taskpath("DEMO").write_text(pm.dump(t))
    p = pm.M / "events/DEMO/00000.json"
    e = pm.read(p); e["after"] = t; p.write_text(pm.dump(e))
    pm.git(hub, "add", "memory")
    pm.git(hub, "commit", "-m", "synthetic seed")
    pm.git(hub, "push", "origin", pm.HUB)
    assert pm.transaction(args) == 1
    (w / "note.md").write_text("already pushed valid work")
    pm.git(w, "add", "note.md")
    pm.git(w, "commit", "-m", "fix: prior interrupted worker")
    sha = pm.git(w, "rev-parse", "HEAD")
    pm.git(w, "push", "origin", branch)
    args.op, args.rev, args.work = "adopt", 1, w
    args.founder_approval = args.old_worker_stopped = True
    args.expected_commit = sha
    monkeypatch.setattr(pm, "gate", lambda path: {"passed": 3, "failed": 0, "skipped": 0})
    return hub, w, args


def test_adopt_preserves_worker_sha_and_reopens_generation(adoption_case):
    hub, w, args = adoption_case
    sha = args.expected_commit
    assert pm.transaction(args) == 2
    t = pm.read(pm.taskpath("DEMO"))
    assert t["state"] == "INTERRUPTED" and t["remote"] == t["green"] == sha
    assert pm.remote(w, t["branch"]) == sha and pm.git(w,"rev-parse","HEAD") == sha
    event = pm.read(pm.M / "events/DEMO/00002.json")
    receipt = pm.read(pm.M / "runs/DEMO/00002.json")
    assert event["action"] == "adopt" and receipt["adopted_from"] == t["base"]
    assert receipt["founder_approval"] and receipt["old_worker_stopped"]
    pm.check()
    head = pm.git(hub,"rev-parse","HEAD")
    assert pm.transaction(args) == 2 and pm.git(hub,"rev-parse","HEAD") == head
    args.op, args.rev = "claim", 2
    assert pm.transaction(args) == 3
    future = pm.read(pm.taskpath("DEMO"))
    assert future["base"] == sha and future["generation"] == 2


@pytest.mark.parametrize("field,value,match", [
    ("founder_approval", False, "founder approval"),
    ("old_worker_stopped", False, "old worker stop"),
    ("expected_commit", "a"*40, "unexpected remote"),
    ("actor", "two", "owner"),
    ("rev", 0, "stale"),
])
def test_adopt_rejects_wrong_authority_or_revision(adoption_case, field, value, match):
    hub, w, args = adoption_case
    before = pm.read(pm.taskpath("DEMO"))
    setattr(args,field,value)
    with pytest.raises(ValueError,match=match):
        pm.transaction(args)
    assert pm.read(pm.taskpath("DEMO")) == before


def test_adopt_rejects_dirty_checkout(adoption_case):
    hub,w,args=adoption_case
    (w/"note.md").write_text("uncommitted")
    with pytest.raises(ValueError,match="checkout mismatch"):
        pm.transaction(args)


@pytest.mark.parametrize("kind", ["out-of-scope", "deletion", "symlink", "secret", "second-commit"])
def test_adopt_rejects_invalid_changes(adoption_case, kind):
    hub,w,args=adoption_case
    if kind != "second-commit":
        pm.git(w,"reset","--hard","HEAD^")
    if kind=="out-of-scope":
        (w/"outside.md").write_text("not admitted")
    elif kind=="deletion":
        (w/"note.md").unlink()
    elif kind=="symlink":
        (w/"note.md").unlink();(w/"note.md").symlink_to("outside")
    elif kind=="secret":
        (w/"note.md").write_text("sk-"+"a1"*20)
    else:
        (w/"note.md").write_text("second commit")
    pm.git(w,"add","-A")
    pm.git(w,"commit","-m","synthetic invalid")
    # Force is confined to the disposable test remote, never the real repository.
    pm.git(w,"push","--force","origin","HEAD")
    args.expected_commit=pm.git(w,"rev-parse","HEAD")
    with pytest.raises(ValueError,match="scope|unsafe path|private content|direct single-parent"):
        pm.transaction(args)


def test_adopt_gate_failure_blocks_record(adoption_case, monkeypatch):
    hub,w,args=adoption_case
    monkeypatch.setattr(pm,"gate",lambda path: {"passed":0,"failed":1,"skipped":0})
    with pytest.raises(ValueError,match="gate incomplete"):
        pm.transaction(args)


def test_adopt_rechecks_worker_after_gate(adoption_case, monkeypatch):
    hub,w,args=adoption_case
    def late_push(path):
        (w/"note.md").write_text("late write")
        pm.git(w,"add","note.md");pm.git(w,"commit","-m","late worker");pm.git(w,"push","origin","HEAD")
        return {"passed":3,"failed":0,"skipped":0}
    monkeypatch.setattr(pm,"gate",late_push)
    with pytest.raises(ValueError,match="adoption changed"):
        pm.transaction(args)


@pytest.mark.parametrize("sent",[False,True])
def test_adopt_hub_interruption_recovery(adoption_case,monkeypatch,sent):
    hub,w,args=adoption_case
    original=pm.git
    def interrupt(root,*cmd):
        if root==hub and cmd[:2]==("push","origin"):
            if sent: original(root,*cmd)
            raise subprocess.CalledProcessError(1,"git push")
        return original(root,*cmd)
    monkeypatch.setattr(pm,"git",interrupt)
    with pytest.raises(subprocess.CalledProcessError):
        pm.transaction(args)
    monkeypatch.setattr(pm,"git",original)
    assert pm.transaction(args)==2
    assert len(list((pm.M/"runs/DEMO").glob("*.json")))==1
    assert pm.remote(hub,pm.HUB)==pm.git(hub,"rev-parse","HEAD")
    assert pm.git(w,"rev-parse","HEAD")==args.expected_commit


def test_secret_scanner_can_review_its_own_definition():
    # Adjacent raw literals keep the exact runtime regex without storing a token-like
    # literal in the scanner source. Actual token-shaped content must still fail.
    pm.scan_staged_file(ROOT/"scripts/project_memory.py", ROOT)


@pytest.mark.parametrize("synthetic", [
    "AI" "zaSy" + "FAKE_FIXTURE_" + "X"*20,
    "gh" "p_" + "FAKEFIXTURE"*3,
    "api_" "key=" + repr("dummy_fixture_value"),
])
def test_secret_scanner_still_rejects_token_shaped_content(tmp_path, synthetic):
    file = tmp_path/"synthetic.txt"
    file.write_text(synthetic)
    with pytest.raises(ValueError, match="private content"):
        pm.scan_staged_file(file, tmp_path)


@pytest.fixture
def api_case(tmp_path, monkeypatch):
    import json
    import time
    from scripts import project_memory_api as transport
    hub = tmp_path/"coordinator"
    branch = pm.HUB
    subprocess.check_call(["git","init","-q","-b",branch,str(hub)])
    pm.git(hub,"config","user.name","local fixture")
    pm.git(hub,"config","user.email","fixture@example.invalid")
    pm.git(hub,"remote","add","origin","https://github.com/"+pm.REPO+".git")
    (hub/"note.md").write_text("base\n")
    pm.git(hub,"add","note.md")
    pm.git(hub,"commit","-m","base")
    base = pm.git(hub,"rev-parse","HEAD")
    (hub/"note.md").write_text("reviewed\n")
    pm.git(hub,"add","note.md")
    directory=tmp_path/"api-session"
    directory.mkdir(mode=0o700)
    other="review/work/DEMO/one-1"
    refs={branch:base,other:None}
    (directory/"refs.json").write_text(json.dumps(dict(repo=pm.REPO,
        observed_at=time.time(),refs=refs)))
    session=transport.ApiSession(directory,hub,observe=True)
    # An independent ref is also a transaction precondition.
    assert session.remote(other) is None
    monkeypatch.setattr(pm,"API_SESSION",session)
    proof=dict(passed=1,failed=0,skipped=0)
    return hub,directory,base,session,proof


def _api_plan(case):
    import json
    from scripts import project_memory_api as transport
    hub,directory,base,session,proof=case
    with pytest.raises(transport.ApiPending):
        pm.publish(hub,pm.HUB,base,["note.md"],"Memory DEMO claim rev 1",validator=lambda _:proof)
    return json.loads((directory/"plan.json").read_text())


def _api_prepared(case,plan,**override):
    import base64
    import json
    import time
    hub,directory,base,session,proof=case
    # A real Git commit tree in a disposable local repository represents the
    # independent commit identity returned by the Git Data service.
    sha=pm.git(hub,"commit-tree",plan["tree"],"-p",base,"-m",plan["message"])
    raw=subprocess.check_output(["git","-C",str(hub),"cat-file","commit",sha])
    receipt=dict(repo=pm.REPO,plan_id=plan["plan_id"],branch=plan["branch"],
                 before_refs=plan["required_refs"],method="fast-forward",observed_at=time.time(),
                 sha=sha,commit_base64=base64.b64encode(raw).decode())
    receipt.update(override)
    (directory/"prepared.json").write_text(json.dumps(receipt))
    return sha


def _api_confirm(case,plan,sha,**override):
    import json
    import time
    refs=dict(plan["required_refs"])
    refs[plan["branch"]]=sha
    value=dict(repo=pm.REPO,plan_id=plan["plan_id"],branch=plan["branch"],refs=refs,
               observed_at=time.time())
    value.update(override)
    (case[1]/"confirmed.json").write_text(json.dumps(value))


def test_api_plan_preserves_git_tree_and_exact_remote_sha(api_case):
    from scripts import project_memory_api as transport
    hub,directory,base,session,proof=api_case
    plan=_api_plan(api_case)
    assert plan["parent"]==base and plan["tree"]==pm.git(hub,"write-tree")
    assert pm.git(hub,"rev-parse","HEAD")==base
    assert session.pending.exists()
    with pytest.raises(ValueError, match="pending"):
        transport.ApiSession(directory,hub,observe=True)
    sha=_api_prepared(api_case,plan)
    assert session.validate_prepared(pm.scan_staged_file)==sha
    _api_confirm(api_case,plan,sha)
    assert session.resume(pm.scan_staged_file)==sha
    assert pm.git(hub,"rev-parse","HEAD")==sha and pm.clean(hub)
    assert not session.pending.exists()
    assert session.resume(pm.scan_staged_file)==sha
    assert pm.git(hub,"rev-list","--count","HEAD")=="2"


@pytest.mark.parametrize("bad",["refs","sha","method","stale","commit","scope"])
def test_api_prepared_fails_closed(api_case,bad):
    import json
    hub,directory,base,session,proof=api_case
    plan=_api_plan(api_case)
    _api_prepared(api_case,plan)
    path=directory/"prepared.json"
    data=json.loads(path.read_text())
    if bad=="refs": data["before_refs"][pm.HUB]="a"*40
    if bad=="sha": data["sha"]="a"*40
    if bad=="method": data["method"]="force"
    if bad=="stale": data["observed_at"]=0
    if bad=="commit": data["commit_base64"]="YWJj"
    if bad=="scope": (hub/"note.md").write_text("unstaged tamper")
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        session.validate_prepared(pm.scan_staged_file)
    assert pm.git(hub,"rev-parse","HEAD")==base
    assert not (directory/"validated.json").exists()


def test_api_requires_confirmation_and_rejects_other_ref_change(api_case):
    hub,directory,base,session,proof=api_case
    plan=_api_plan(api_case)
    sha=_api_prepared(api_case,plan)
    with pytest.raises(ValueError):
        session.resume(pm.scan_staged_file)
    session.validate_prepared(pm.scan_staged_file)
    _api_confirm(api_case,plan,sha,refs={pm.HUB:sha})
    with pytest.raises(ValueError,match="not confirmed"):
        session.resume(pm.scan_staged_file)
    assert pm.git(hub,"rev-parse","HEAD")==base and session.pending.exists()


def test_api_refuses_protected_branch_missing_ref_and_failed_gate(api_case):
    from scripts import project_memory_api as transport
    hub,directory,base,session,proof=api_case
    assert not transport.allowed("deploy/render-live")
    assert not transport.allowed("rescue/v1-clean")
    with pytest.raises(ValueError,match="observation"):
        session.remote("review/work/DEMO/one-2")
    with pytest.raises(ValueError,match="scope"):
        pm.publish(hub,pm.HUB,base,["not-note"],"wrong",validator=lambda _:proof)
    with pytest.raises(ValueError,match="gate"):
        pm.publish(hub,pm.HUB,base,["note.md"],"bad",validator=lambda _:dict(passed=1,failed=1,skipped=0))
    assert not session.pending.exists()


def test_api_commit_with_wrong_parent_rejected(api_case):
    import base64
    import json
    hub,directory,base,session,proof=api_case
    plan=_api_plan(api_case)
    sha=_api_prepared(api_case,plan)
    wrong=pm.git(hub,"commit-tree",plan["tree"],"-m",plan["message"])
    raw=subprocess.check_output(["git","-C",str(hub),"cat-file","commit",wrong])
    p=directory/"prepared.json"
    data=json.loads(p.read_text())
    data.update(sha=wrong,commit_base64=base64.b64encode(raw).decode())
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError,match="parent"):
        session.validate_prepared(pm.scan_staged_file)
    assert pm.git(hub,"rev-parse","HEAD")==base


def test_real_coordinator_api_claim_replay(recovery_hub,tmp_path,monkeypatch):
    import json
    import time
    from scripts import project_memory_api as transport
    hub,args=recovery_hub
    base=pm.git(hub,"rev-parse","HEAD")
    pm.git(hub,"remote","set-url","origin","https://github.com/"+pm.REPO+".git")
    proof=dict(passed=1,failed=0,skipped=0)
    monkeypatch.setattr(pm,"hub_gate",lambda _:proof)
    directory=tmp_path/"claim-api"
    directory.mkdir(mode=0o700)
    branch="review/work/DEMO/one-1"
    refs={pm.HUB:base,branch:None}
    (directory/"refs.json").write_text(json.dumps(dict(repo=pm.REPO,refs=refs,observed_at=time.time())))
    session=transport.ApiSession(directory,hub,observe=True)
    monkeypatch.setattr(pm,"API_SESSION",session)
    case=(hub,directory,base,session,proof)
    with pytest.raises(transport.ApiPending):
        pm.transaction(args)
    plan=session.plan()
    assert plan["required_refs"]==refs
    assert pm.git(hub,"rev-parse","HEAD")==base
    sha=_api_prepared(case,plan)
    session.validate_prepared(pm.scan_staged_file)
    _api_confirm(case,plan,sha)
    session.resume(pm.scan_staged_file)
    pm.check()
    assert pm.read(pm.taskpath("DEMO"))["rev"]==1
    second=tmp_path/"claim-replay"
    second.mkdir(mode=0o700)
    (second/"refs.json").write_text(json.dumps(dict(repo=pm.REPO,refs={pm.HUB:sha,branch:None},
                                                  observed_at=time.time())))
    monkeypatch.setattr(pm,"API_SESSION",transport.ApiSession(second,hub,observe=True))
    assert pm.transaction(args)==1
    assert pm.git(hub,"rev-parse","HEAD")==sha
    assert pm.clean(hub)


def test_hub_checks_require_full_contract_gate(tmp_path, monkeypatch):
    calls = []
    proof = dict(passed=300, failed=0, skipped=0, steps=[
        "AST_GUARD_OK", "node --check", "pytest contracts"], js=31)
    def command(args, **kwargs):
        calls.append(args)
        if "scripts/project_memory.py" in args:
            return "MEMORY_OK"
        raise AssertionError("hub must delegate to the complete gate")
    monkeypatch.setattr(pm.sp, "check_output", command)
    monkeypatch.setattr(pm, "run_checks", lambda root: proof)
    receipt = pm.run_hub_checks(tmp_path)
    assert receipt["passed"] == 300
    assert receipt["js"] == 31
    assert receipt["steps"] == ["MEMORY_OK", *proof["steps"]]
    assert len(calls) == 1


def test_api_recovers_plan_after_export_interruption(api_case, monkeypatch):
    from scripts import project_memory_api as transport
    hub, directory, base, session, proof = api_case
    original = transport.put_once
    def interrupt(path, data):
        if path == directory / "plan.json":
            raise OSError("simulated interruption before export")
        return original(path, data)
    monkeypatch.setattr(transport, "put_once", interrupt)
    with pytest.raises(OSError, match="interruption"):
        pm.publish(hub, pm.HUB, base, ["note.md"], "Memory DEMO claim rev 1",
                   validator=lambda _: proof)
    assert session.pending.exists()
    assert not (directory / "plan.json").exists()
    monkeypatch.setattr(transport, "put_once", original)
    recovered = transport.ApiSession(directory, hub)
    plan = recovered.recover_plan(pm.scan_staged_file)
    assert (directory / "plan.json").is_file()
    assert plan["tree"] == pm.git(hub, "write-tree")
    assert plan["parent"] == base
    sha = _api_prepared(api_case, plan)
    assert recovered.validate_prepared(pm.scan_staged_file) == sha
    _api_confirm(api_case, plan, sha)
    assert recovered.resume(pm.scan_staged_file) == sha
    assert pm.git(hub, "rev-list", "--count", "HEAD") == "2"


def test_api_recovery_rejects_changed_snapshot(api_case, monkeypatch):
    from scripts import project_memory_api as transport
    hub, directory, base, session, proof = api_case
    plan = _api_plan(api_case)
    (directory / "plan.json").unlink()
    (hub / "note.md").write_text("changed after planning")
    with pytest.raises(ValueError):
        session.recover_plan(pm.scan_staged_file)
    assert not (directory / "plan.json").exists()
    assert session.pending.exists()
    assert pm.git(hub, "rev-parse", "HEAD") == base


def test_pending_record_atomic_no_overwrite(tmp_path, monkeypatch):
    from scripts import project_memory_api as transport
    path = tmp_path / "record.json"
    original = transport.os.link
    def stop(*args):
        raise OSError("simulated publication interruption")
    monkeypatch.setattr(transport.os, "link", stop)
    with pytest.raises(OSError):
        transport.put_once(path, {"value": 1})
    assert not path.exists()
    monkeypatch.setattr(transport.os, "link", original)
    transport.put_once(path, {"value": 1})
    with pytest.raises(FileExistsError):
        transport.put_once(path, {"value": 2})
    assert transport.read(path) == {"value": 1}


def test_hub_gate_propagates_failed_full_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(pm.sp, "check_output", lambda *args, **kwargs: "MEMORY_OK")
    def fail(_):
        raise ValueError("full application gate failed")
    monkeypatch.setattr(pm, "run_checks", fail)
    with pytest.raises(ValueError, match="full application gate failed"):
        pm.run_hub_checks(tmp_path)


def test_create_preserves_projection_order_for_prefix_task_ids(recovery_hub):
    from types import SimpleNamespace
    hub, _ = recovery_hub
    args = SimpleNamespace(op="create", task="DEMO-SUB", actor="one",
                           title="Related synthetic task", paths=["other.md"],
                           contracts=["projection-order"], deps=[], state="READY")
    assert pm.transaction(args) == 0
    pm.check()
    assert [t["id"] for t in pm.tasks()] == ["DEMO-SUB", "DEMO"]
    assert pm.remote(hub, pm.HUB) == pm.git(hub, "rev-parse", "HEAD")
