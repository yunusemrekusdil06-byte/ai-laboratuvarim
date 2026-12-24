"""OpenRouter post-stop metadata must never turn an interrupted answer into success."""
import importlib
import io
import json
from pathlib import Path
import pytest

MODEL = "nvidia/nemotron-3.5-super-vl:free"
MESSAGES = [{"role": "user", "content": "2+2"}]
SECRET = "synthetic-private"

@pytest.fixture
def provider(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    p = importlib.import_module("app.providers")
    rt = p.ModelRouter({"OPENROUTER_API_KEY": SECRET, "GROQ_API_KEY": SECRET})
    return p, rt


def frame(delta=None, finish=None, **kwargs):
    return {"choices":[{"index":0,"delta":delta or {}, "finish_reason":finish}], **kwargs}

def run(rt, frames, pid="openrouter"):
    body = "".join("data: "+json.dumps(f)+"\n" for f in frames).encode()+b"data: [DONE]\n"
    model = MODEL if pid=="openrouter" else "qwen/qwen3.8-27b"
    return list(rt.providers[pid].stream_chat(MESSAGES,model,request_opener=lambda *a,**kw:io.BytesIO(body)))

def test_openrouter_final_usage_choice_after_stop(provider):
    _, rt=provider
    events=run(rt,[frame({"reasoning":"synthetic"}),frame({"content":"4"},"stop"),
                   frame({"content":None}, "stop", usage={"completion_tokens":6})])
    assert events==[("token","4"),("usage",{"thought_tokens":0,"output_tokens":6})]

@pytest.mark.parametrize("after", [
    frame({"content":"extra"},"stop",usage={"completion_tokens":6}),
    frame({"reasoning":"extra"},None,usage={"completion_tokens":6}),
    frame({"tool_calls":[{"id":"synthetic"}]},None,usage={"completion_tokens":6}),
    frame({"refusal":"no"},None,usage={"completion_tokens":6}),
    frame({},"length",usage={"completion_tokens":6}),
    {"choices":[{"index":0,"delta":{},"finish_reason":"stop","error":{"message":SECRET}}],"usage":{"completion_tokens":6}},
    {"choices":[{"index":1,"delta":{},"finish_reason":"stop"}],"usage":{"completion_tokens":6}},
    {"choices":[{"index":0,"delta":{},"finish_reason":"stop"},{"index":1,"delta":{},"finish_reason":"stop"}],"usage":{"completion_tokens":6}},
    frame({},"stop"),
])
def test_reject_non_metadata_after_stop(provider,after):
    p,rt=provider
    with pytest.raises(p.ProviderError) as caught:
        run(rt,[frame({"content":"4"},"stop"),after])
    assert SECRET not in str(caught.value)

def test_other_provider_remains_strict(provider):
    p,rt=provider
    with pytest.raises(p.ProviderError):
        run(rt,[frame({"content":"4"},"stop"),frame({},"stop",usage={"completion_tokens":6})],pid="groq")

def test_metadata_without_completion_is_not_success(provider):
    p,rt=provider
    body=b'data: {"choices":[{"delta":{"content":"4"}}]}\ndata: {"choices":[],"usage":{"completion_tokens":6}}\n'
    with pytest.raises(p.ProviderError):
        list(rt.openrouter.stream_chat(MESSAGES,MODEL,request_opener=lambda *a,**kw:io.BytesIO(body)))
