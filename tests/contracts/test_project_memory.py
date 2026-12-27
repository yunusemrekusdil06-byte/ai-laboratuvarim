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
