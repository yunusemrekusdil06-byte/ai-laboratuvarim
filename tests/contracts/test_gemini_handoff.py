import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("gemini_handoff", Path(__file__).resolve().parents[2] / "scripts/gemini_handoff.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
NOW = 1800000000


def task():
    return g.make_task("a"*32,NOW,NOW+600)


def response(t):
    return {"version":1,"nonce":t["nonce"],"task_digest":g.digest(t),"result":89}


def test_valid_response():
    t=task()
    assert g.check_response(t,g.canonical(response(t)),g.digest(t),now=NOW)


@pytest.mark.parametrize("field,val",[("result",88),("result",89.0),("version",True),("nonce","b"*32),("task_digest","0"*64)])
def test_invalid_response(field,val):
    t=task()
    r=response(t)
    r[field]=val
    assert not g.check_response(t,g.canonical(r),g.digest(t),now=NOW)


def test_no_unapproved_fields_or_commands():
    t=task()
    r=response(t)
    r["command"]="echo test"
    assert not g.check_response(t,g.canonical(r),g.digest(t),now=NOW)
    t["operation"]="shell"
    assert not g.check_response(t,g.canonical(response(t)),g.digest(t),now=NOW)


def test_expired_future_and_replayed():
    t=task()
    body=g.canonical(response(t))
    assert not g.check_response(t,body,g.digest(t),now=NOW+600)
    assert not g.check_response(t,body,g.digest(t),now=NOW-1)
    assert not g.check_response(t,body,g.digest(t),now=NOW,already_used=True)


def test_malformed_duplicate_or_oversize():
    t=task()
    body=g.canonical(response(t))
    for bad in ("not json",body[:-1]+',"result":89}',"x"*4097):
        assert not g.check_response(t,bad,g.digest(t),now=NOW)


def test_wrong_approval_digest():
    t=task()
    assert not g.check_response(t,g.canonical(response(t)),"0"*64,now=NOW)
