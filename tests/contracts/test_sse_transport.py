"""Offline transport contract; does not invoke the chat model or DB."""
import importlib
import json
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def sse_app(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "gokboru"))
    main = importlib.import_module("app.main")
    app = FastAPI()

    def events():
        yield main._sse_pack("token", "Arz ve talep")
        yield main._sse_pack("status", "İşlem tamamlandı")

    @app.get("/synthetic-sse")
    def stream():
        return main._sse_response(events())

    return app


def test_sse_response_controls(sse_app):
    with patch("socket.socket.connect", side_effect=AssertionError("external network")):
        with TestClient(sse_app) as client:
            with client.stream("GET", "/synthetic-sse") as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                controls = {part.strip().lower() for part in response.headers["cache-control"].split(",")}
                assert {"no-cache", "no-transform"} <= controls
                assert response.headers["x-accel-buffering"] == "no"
                assert "content-length" not in response.headers
                body = response.read()
    assert body.endswith(b"\n\n")


def test_sse_event_framing_and_turkish_utf8(sse_app):
    with TestClient(sse_app) as client:
        response = client.get("/synthetic-sse")
    frames = response.content.decode("utf-8").split("\n\n")
    assert frames[-1] == ""
    assert all(frame.startswith("data: ") for frame in frames[:-1])
    decoded = [json.loads(frame.removeprefix("data: ")) for frame in frames[:-1]]
    assert decoded == [
        {"type": "token", "payload": "Arz ve talep"},
        {"type": "status", "payload": "İşlem tamamlandı"},
    ]
