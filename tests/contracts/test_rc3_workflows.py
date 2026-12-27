"""Synthetic tests only. No real Google account or network requests."""
import base64
import io
from email import policy
from email.parser import BytesParser
from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
from app import google_auth, main
from app.db import DatabaseManager
from app.dynamic_quota import DynamicQuotaEngine


def test_budget_split_and_expiry(monkeypatch):
    engine = DynamicQuotaEngine()
    monkeypatch.setattr(engine, "compute_tier_capacity", lambda tier, providers: 100)
    assert engine.evaluate("yunus", "kun", is_admin=True, now=1).remaining == 70
    for _ in range(70):
        engine.record_turn("yunus", "alaz", is_admin=True, now=2)
    assert not engine.evaluate("yunus", "kun", is_admin=True, now=3).allowed
    assert engine.evaluate("a", "kun", now=4).remaining == 30
    assert engine.evaluate("b", "alaz", now=5).remaining == 15
    assert engine.evaluate("a", "kun", now=6).remaining == 15
    for _ in range(15):
        day = engine.record_turn("a", "alaz", now=7)
    assert not engine.evaluate("a", "kun", now=8).allowed
    assert engine.evaluate("a", "yalin", now=9).allowed
    engine.release_turn("a","alaz",day)
    assert engine.evaluate("a", "kun", now=10).remaining == 1
    assert engine.evaluate("a", "kun", now=100000).remaining == 16


def test_premium_requires_session(tmp_path):
    db = DatabaseManager(tmp_path/"guest-test.db")
    chat = db.create_chat("Demo")
    c = TestClient(main.create_app(db=db, uploads_dir=tmp_path/"uploads"))
    for tier, msg in [("kun","örnek"),("alaz","örnek"),("yalin","@konsey örnek")]:
        r = c.post(f"/api/chats/{chat}/stream", json=dict(tier=tier,message=msg))
        assert r.status_code == 401
    assert not db.get_messages(chat)


@pytest.mark.parametrize("target", ["drive","docs"])
def test_canvas_export(tmp_path, monkeypatch, target):
    db = DatabaseManager(tmp_path/"export.db")
    client = TestClient(main.create_app(db=db, uploads_dir=tmp_path/"uploads"))
    url = "/api/google/canvas/export"
    pdf = b"%PDF-1.7\nfixture\n%%EOF"
    text = "Tüketim eğilimi"
    item = dict(target=target,title="Ders",content=base64.b64encode(pdf).decode() if target=="drive" else text)
    assert client.post(url,json=item).status_code == 401
    client.cookies.set(google_auth.SESSION_COOKIE_NAME,google_auth.sign_session_token(dict(profile_id="tester")))
    def token(database, profile):
        assert profile=="tester"
        return "synthetic"
    monkeypatch.setattr(google_auth,"get_stored_workspace_token",token)
    def upload(req,timeout):
        assert req.get_method()=="POST"
        header = ("Content-Type: "+req.get_header("Content-type")+"\r\n\r\n").encode()
        parts = list(BytesParser(policy=policy.default).parsebytes(header+req.data).iter_parts())
        assert len(parts)==2
        assert parts[1].get_payload(decode=True)==(pdf if target=="drive" else text.encode())
        assert parts[1].get_content_type()==("application/pdf" if target=="drive" else "text/plain")
        if target=="docs":
            assert "application/vnd.google-apps.document" in parts[0].get_payload(decode=True).decode()
        return io.BytesIO(b'{"id":"demo-id"}')
    monkeypatch.setattr(google_auth.urllib.request,"urlopen",upload)
    assert client.post(url,json=item).json()=={"id":"demo-id"}
    monkeypatch.setattr(google_auth.urllib.request,"urlopen",lambda *a,**k:io.BytesIO(b'{}'))
    assert client.post(url,json=item).status_code==502
    if target=="drive":
        assert client.post(url,json=dict(item,content="YQ==")).status_code==422
