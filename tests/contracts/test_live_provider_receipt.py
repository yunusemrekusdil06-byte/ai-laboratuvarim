import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("receipt", ROOT / "scripts/live_provider_receipt.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SOURCE = ROOT if (ROOT / "gokboru/config/models.json").is_file() else ROOT.parent / "chat_end_to_end"
CONFIG = json.loads((SOURCE / "gokboru/config/models.json").read_text())

def good():
    rows = []
    for tier in m.TIERS:
        provider, model = CONFIG["tiers"][tier]["model_pool"][0]
        rows.append(dict(tier=tier,provider=provider,model=model,status="pass",requests=1,elapsed_ms=120))
    return dict(mode="live",max_output_tokens_per_request=128,requests=3,tiers=rows)

def parse(report, code=0):
    return m.validate(code,json.dumps(report).encode(),CONFIG)

def test_pins():
    for path in m.SPECS:
        raw = (SOURCE/path).read_bytes()
        assert m.verified_blob(path,raw) == raw
        with pytest.raises(ValueError):
            m.verified_blob(path,raw+b" ")

def test_receipt_success():
    assert parse(good())["status"] == "PASS"

@pytest.mark.parametrize("field,value", [("requests",0),("provider","evil"),("model","unknown"),("elapsed_ms",True),("status","other"),("secret","private")])
def test_reject_mutation(field,value):
    report=good()
    report["tiers"][0][field]=value
    with pytest.raises(ValueError):
        parse(report)

def test_fail_is_not_pass():
    r=good()
    r["tiers"][0]["status"]="provider_error"
    r["tiers"][0]["http_status"]=429
    assert parse(r,1)["status"]=="NOT_ACCEPTED"
    with pytest.raises(ValueError): parse(r)

def test_not_configured():
    r=good()
    r["tiers"][0]={"tier":"yalin","status":"not_configured","requests":0}
    r["requests"]=2
    assert parse(r,1)["status"]=="NOT_ACCEPTED"

def test_env_separation(tmp_path,monkeypatch):
    for key in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY","GEMINI_API_KEY_2"):
        monkeypatch.setenv(key,"synthetic")
    env=m.provider_env(tmp_path)
    assert env["GEMINI_API_KEY_2"]=="synthetic"
    assert not {"GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"} & env.keys()

def test_replay_block():
    with patch.object(m,"github",return_value=[[{"body":m.MARK+"\nSTARTED"}]]):
        with pytest.raises(ValueError): m.check_unused()

def test_post_ack():
    with patch.object(m,"github",return_value={"id":123,"body":"wrong"}):
        with pytest.raises(ValueError): m.post("expected")

def test_explicit_live_only():
    with patch.object(sys,"argv",["probe"]),patch.object(m,"command") as c:
        assert m.main()==2
        c.assert_not_called()

def test_receipt_required_before_live(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys,"argv",["probe","--live"])
    with patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,str(tmp_path).encode())) as c, patch.object(m,"stage",return_value=CONFIG),patch.object(m,"reserve"),patch.object(m,"check_unused"),patch.object(m,"post",side_effect=ValueError):
        assert m.main()==2
        assert c.call_count==1

def test_local_reserve_once(tmp_path,monkeypatch):
    monkeypatch.setattr(m.tempfile,"gettempdir",lambda: str(tmp_path))
    m.reserve()
    with pytest.raises(FileExistsError): m.reserve()
