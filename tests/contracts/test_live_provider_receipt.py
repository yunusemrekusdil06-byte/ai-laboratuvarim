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
    monkeypatch.setattr(sys,"argv",["probe","--live-v2"])
    with patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,str(tmp_path).encode())) as c, patch.object(m,"stage",return_value=CONFIG),patch.object(m,"preflight"),patch.object(m,"reserve"),patch.object(m,"check_unused"),patch.object(m,"post",side_effect=ValueError):
        assert m.main()==2
        assert c.call_count==1

def test_local_reserve_once(tmp_path,monkeypatch):
    monkeypatch.setattr(m.tempfile,"gettempdir",lambda: str(tmp_path))
    m.reserve()
    with pytest.raises(FileExistsError): m.reserve()


def stage_fixture(tmp_path):
    for path in m.SPECS:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(m.verified_blob(path, (SOURCE / path).read_bytes()))


def test_real_staged_entrypoint(tmp_path, monkeypatch):
    stage_fixture(tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "not-for-probe")
    m.preflight(tmp_path, CONFIG)


@pytest.mark.parametrize("path", ["gokboru/app/voice_tts.py", "gokboru/app/turkish_quality.py"])
def test_staged_missing_dependency_blocks(tmp_path, path):
    stage_fixture(tmp_path)
    (tmp_path / path).unlink()
    with pytest.raises(ValueError):
        m.preflight(tmp_path, CONFIG)


def test_retry_requires_exact_failed_v1_history():
    previous = [{"body":m.OLD_MARK+"\nSTARTED"}, {"body":m.OLD_MARK+'\n{"status":"NOT_VERIFIED"}'}]
    with patch.object(m,"github",return_value=[previous]):
        m.check_unused()
    with patch.object(m,"github",return_value=[previous[:1]]):
        with pytest.raises(ValueError): m.check_unused()


def test_preflight_failure_prevents_live(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys,"argv",["probe","--live-v2"])
    with patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,str(tmp_path).encode())) as c, patch.object(m,"stage",return_value=CONFIG),patch.object(m,"check_unused"),patch.object(m,"preflight",side_effect=ValueError),patch.object(m,"post") as post,patch.object(m,"reserve") as reserve:
        assert m.main()==2
        assert c.call_count==1
        post.assert_called_once_with(m.MARK+"\nPREFLIGHT_FAILED_NO_REQUEST")
        reserve.assert_not_called()


def test_kun_real_staged_preflight(tmp_path):
    stage_fixture(tmp_path)
    m.kun_preflight(tmp_path, CONFIG)


def kun_history():
    return [{"id":8023032086,"body":m.MARK+"\nSTARTED"},
            {"id":8023032763,"body":m.MARK+"\n"+m.V2_RESULT}]


def test_kun_prior_receipt_required_and_replay_blocked():
    with patch.object(m,"github",return_value=[kun_history()]):
        m.check_kun_unused()
    for history in [kun_history()[:1], kun_history()+[{"body":m.KUN_MARK+"\nSTARTED"}]]:
        with patch.object(m,"github",return_value=[history]):
            with pytest.raises(ValueError): m.check_kun_unused()


def test_kun_only_approved_alternate():
    row={"tier":"kun","status":"pass","requests":1,"provider":m.KUN_PAIR[0],"model":m.KUN_PAIR[1],"elapsed_ms":120}
    report={"mode":"live","max_output_tokens_per_request":128,"requests":1,"tiers":[row]}
    assert m.validate_kun(0,json.dumps(report).encode(),CONFIG)["status"]=="PASS"
    row.update(provider="nvidia",model=CONFIG["tiers"]["kun"]["model_pool"][0][1])
    with pytest.raises(ValueError): m.validate_kun(0,json.dumps(report).encode(),CONFIG)


def test_kun_rejects_multiple_requests():
    report={"mode":"live","max_output_tokens_per_request":128,"requests":2,"tiers":[{"tier":"kun","status":"pass","requests":2,"provider":m.KUN_PAIR[0],"model":m.KUN_PAIR[1],"elapsed_ms":120}]}
    with pytest.raises(ValueError): m.validate_kun(0,json.dumps(report).encode(),CONFIG)


def test_kun_preflight_failure_blocks_live(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,str(tmp_path).encode())) as c, patch.object(m,"stage",return_value=CONFIG),patch.object(m,"check_kun_unused"),patch.object(m,"kun_preflight",side_effect=ValueError),patch.object(m,"post") as post,patch.object(m,"reserve") as reserve:
        assert m.main_kun()==2
        assert c.call_count==1
        post.assert_called_once_with(m.KUN_MARK+"\nPREFLIGHT_FAILED_NO_REQUEST")
        reserve.assert_not_called()


@pytest.mark.parametrize("configured", [True, False])
def test_kun_actual_live_path_with_fake_transport(tmp_path, configured):
    stage_fixture(tmp_path)
    # Run the exact inner program, with only an in-process synthetic opener.
    # No real network, no production cwd or keys.
    harness = """
import io, json, urllib.request
calls = []
class FakeOpener:
    def open(self, req, timeout):
        payload = json.loads(req.data)
        assert req.full_url == "https://openrouter.ai/api/v1/chat/completions"
        assert payload["model"] == "nvidia/nemotron-3.5-super-vl:free"
        assert payload["max_tokens"] == 128
        assert payload["messages"] == [{"role":"user","content":"What is 2+2? Reply with exactly one digit."}]
        calls.append(req)
        assert len(calls) == 1
        return io.BytesIO(b'data: {"choices":[{"delta":{"content":"4"},"finish_reason":"stop"}]}\\n')
urllib.request.build_opener = lambda *args: FakeOpener()
"""
    env={"HOME":str(tmp_path),"PATH":m.os.defpath,"LANG":"C.UTF-8"}
    if configured:
        env["OPENROUTER_API_KEY"]="synthetic"
    r=m.command([sys.executable,"-I","-S","-B","-c",harness+m.KUN_CODE,str(tmp_path),"--live"],cwd=tmp_path,env=env)
    result=m.validate_kun(r.returncode,r.stdout,CONFIG)
    assert result["status"] == ("PASS" if configured else "NOT_ACCEPTED")
    assert result["report"]["requests"] == int(configured)


def test_diagnostic_staged_dry_run(tmp_path):
    stage_fixture(tmp_path)
    m.kun_preflight(tmp_path, CONFIG, diagnostic=True)


@pytest.mark.parametrize("case,stage,finish,status,success", [
    ("length","stream_started","length",200,False),
    ("error","stream_started","none",200,False),
    ("incomplete","stream_started","none",200,False),
    ("invalid","stream_started","none",200,False),
    ("timeout","open_timeout","none",None,False),
    ("429","http_error","none",429,False),
    ("pass","stream_started","stop",200,True),
])
def test_actual_diagnostic_classification(tmp_path,case,stage,finish,status,success):
    stage_fixture(tmp_path)
    harness = """
import io, json, urllib.request, urllib.error
case = """+repr(case)+"""
class Response(io.BytesIO):
    status = 200
class FakeOpener:
    def open(self, req, timeout):
        payload = json.loads(req.data)
        assert payload["model"] == "nvidia/nemotron-3.5-super-vl:free"
        assert payload["max_tokens"] == 128
        if case == "timeout":
            raise urllib.error.URLError(TimeoutError("SYNTHETIC_PRIVATE"))
        if case == "429":
            raise urllib.error.HTTPError(req.full_url,429,"SYNTHETIC_PRIVATE",{},io.BytesIO(b"SYNTHETIC_PRIVATE"))
        chunks = {
            "length": b'data: {"choices":[{"delta":{"reasoning":"SYNTHETIC_PRIVATE"},"finish_reason":"length"}]}\\n',
            "error": b'data: {"error":{"message":"SYNTHETIC_PRIVATE"}}\\n',
            "incomplete": b'data: {"choices":[{"delta":{"content":"4"}}]}\\n',
            "invalid": b'data: SYNTHETIC_PRIVATE\\n',
            "pass": b'data: {"choices":[{"delta":{"content":"4"},"finish_reason":"stop"}]}\\n',
        }
        return Response(chunks[case])
urllib.request.build_opener = lambda *args: FakeOpener()
"""
    env={"HOME":str(tmp_path),"PATH":m.os.defpath,"LANG":"C.UTF-8","OPENROUTER_API_KEY":"SYNTHETIC_PRIVATE"}
    r=m.command([sys.executable,"-I","-S","-B","-c",harness+m.KUN_DIAG_CODE,str(tmp_path),"--live"],cwd=tmp_path,env=env)
    result=m.validate_kun_diagnostic(r.returncode,r.stdout,CONFIG)
    meta=result["diagnostic"]
    assert (meta["stage"],meta["finish"],meta["http_status"]) == (stage,finish,status)
    assert result["report"]["requests"]==1
    assert (result["status"]=="PASS") is success
    assert b"SYNTHETIC_PRIVATE" not in r.stdout
    if case=="error": assert meta["sse_error"]
    if case=="invalid": assert meta["invalid_frame"]
    if case=="incomplete": assert meta["eof"] and meta["content_seen"]
    if case=="length": assert not meta["eof"]


def test_diagnostic_history_and_no_replay():
    previous=kun_history()+[
        {"id":8023202791,"body":m.KUN_MARK+"\nSTARTED"},
        {"id":8023206106,"body":m.KUN_MARK+"\n"+m.KUN_PRIOR_RESULT}]
    with patch.object(m,"github",return_value=[previous]):
        m.check_kun_diagnostic_unused()
    for records in [previous[:-1],previous+[{"body":m.KUN_DIAG_MARK+"\nSTARTED"}]]:
        with patch.object(m,"github",return_value=[records]):
            with pytest.raises(ValueError): m.check_kun_diagnostic_unused()


def test_diagnostic_rejects_arbitrary_payload():
    meta=dict(stage="stream_started",http_status=200,finish="stop",**{k:False for k in m.DIAG_BOOL})
    assert m.validate_diagnostic(meta,1)==meta
    with pytest.raises(ValueError): m.validate_diagnostic(meta,0)
    with pytest.raises(ValueError): m.validate_diagnostic(dict(meta,finish="SYNTHETIC_PRIVATE"),1)
    with pytest.raises(ValueError): m.validate_diagnostic(dict(meta,message="SYNTHETIC_PRIVATE"),1)


def test_patched_history_and_no_replay():
    previous=kun_history()+[
        {"id":8023202791,"body":m.KUN_MARK+"\nSTARTED"},
        {"id":8023206106,"body":m.KUN_MARK+"\n"+m.KUN_PRIOR_RESULT},
        {"id":8023354095,"body":m.KUN_DIAG_MARK+"\nSTARTED"},
        {"id":8023355005,"body":m.KUN_DIAG_MARK+"\n"+m.DIAG_PRIOR_RESULT}]
    with patch.object(m,"github",return_value=[previous]):
        m.check_patched_unused()
    with patch.object(m,"github",return_value=[previous+[{"body":m.PATCHED_MARK+"\nSTARTED"}]]):
        with pytest.raises(ValueError): m.check_patched_unused()


def test_patched_stage_rejects_unverified_blob(tmp_path):
    stage_fixture(tmp_path)
    with patch.object(m,"stage",return_value=CONFIG),patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,b"fake")):
        with pytest.raises(ValueError): m.stage_patched(tmp_path,tmp_path)
    assert m.verified_blob("gokboru/app/providers.py",(tmp_path/"gokboru/app/providers.py").read_bytes())


def test_patched_dry_run_and_metadata_only(tmp_path):
    # The candidate source is a separately reviewed branch. When running
    # from an isolated local source slice, use that exact local artifact.
    candidate = ROOT.parent/"kun_stream_compatibility/gokboru/app/providers.py"
    if not candidate.is_file():
        result=m.command(["git","show",f"{m.PATCHED_COMMIT}:gokboru/app/providers.py"],cwd=ROOT)
        assert result.returncode==0, "fetch review/kun-stream-compatibility before testing"
        data=result.stdout
    else:
        data=candidate.read_bytes()
    stage_fixture(tmp_path)
    with patch.object(m,"stage",return_value=CONFIG),patch.object(m,"command",return_value=subprocess.CompletedProcess([],0,data)):
        m.stage_patched(tmp_path,tmp_path)
    m.kun_preflight(tmp_path,CONFIG,diagnostic=True)
    harness = """
import io, urllib.request
class Response(io.BytesIO):
    status=200
class FakeOpener:
    def open(self,req,timeout):
        return Response(b'data: {"choices":[{"delta":{"content":"4"},"finish_reason":"stop"}]}\\ndata: {"choices":[{"delta":{"content":null},"finish_reason":"stop"}],"usage":{"completion_tokens":6}}\\ndata: [DONE]\\n')
urllib.request.build_opener=lambda *a: FakeOpener()
"""
    env={"HOME":str(tmp_path),"PATH":m.os.defpath,"LANG":"C.UTF-8","OPENROUTER_API_KEY":"synthetic"}
    r=m.command([sys.executable,"-I","-S","-B","-c",harness+m.KUN_DIAG_CODE,str(tmp_path),"--live"],cwd=tmp_path,env=env)
    result=m.validate_kun_diagnostic(r.returncode,r.stdout,CONFIG)
    assert result["status"]=="PASS"
    assert result["diagnostic"]["done"]
