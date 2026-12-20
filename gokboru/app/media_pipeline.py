from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
import struct
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from app.pdf_engine import MediaRouteDecision, MultiModalRouter
except ImportError:
    from pdf_engine import MediaRouteDecision, MultiModalRouter  # type: ignore

GROQ_TRANSCRIBE_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com"
GROQ_MAX_AUDIO_BYTES = 25 * 1024 * 1024

HttpTransportFn = Callable[
    [str, str, Dict[str, str], Optional[bytes], float],
    Tuple[int, Dict[str, str], bytes],
]


class EnvKeyRing:
    def __init__(self, prefix: str, explicit_keys: Optional[Sequence[str]] = None) -> None:
        self.prefix = prefix.upper().strip()
        self._keys: List[str] = []
        self._cooldown_until: Dict[str, float] = {}
        self._cursor = 0

        raw: List[str] = list(explicit_keys) if explicit_keys is not None else []
        if explicit_keys is None:
            self._load_env_file()
            if os.environ.get(self.prefix):
                raw.append(os.environ[self.prefix])
            for idx in range(1, 21):
                val = os.environ.get(f"{self.prefix}_{idx}", "")
                if val:
                    raw.append(val)

        seen: set[str] = set()
        for item in raw:
            for piece in str(item).split(","):
                k = piece.strip().strip('"').strip("'")
                if k and k not in seen:
                    seen.add(k)
                    self._keys.append(k)

    @staticmethod
    def _load_env_file() -> None:
        for cand in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
            if not cand.exists() or not cand.is_file():
                continue
            try:
                for line in cand.read_text(encoding="utf-8", errors="ignore").splitlines():
                    s = line.strip()
                    if not s or s.startswith("#") or "=" not in s:
                        continue
                    k, v = s.split("=", 1)
                    k, v = k.strip(), v.strip().strip('"').strip("'")
                    if k and v and k not in os.environ:
                        os.environ[k] = v
            except OSError:
                continue

    @property
    def count(self) -> int:
        return len(self._keys)

    def acquire(self) -> Optional[str]:
        if not self._keys:
            return None
        now = time.monotonic()
        n = len(self._keys)
        for off in range(n):
            idx = (self._cursor + off) % n
            key = self._keys[idx]
            if self._cooldown_until.get(key, 0.0) <= now:
                self._cursor = (idx + 1) % n
                return key
        return min(self._keys, key=lambda k: self._cooldown_until.get(k, 0.0))

    def mark_cooldown(self, key: str, seconds: float = 60.0) -> None:
        self._cooldown_until[key] = time.monotonic() + max(1.0, float(seconds))


def _default_http_transport(
    method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float
) -> Tuple[int, Dict[str, str], bytes]:
    req = urllib.request.Request(url=url, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(getattr(resp, "status", 200)), {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return int(exc.code), hdrs, (exc.read() if hasattr(exc, "read") else b"")


def _encode_multipart(
    fields: Dict[str, str], file_field: str, filename: str, content_type: str, file_bytes: bytes
) -> Tuple[bytes, str]:
    b = f"----GokboruBoundary{uuid.uuid4().hex}"
    chunks: List[bytes] = [
        f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
        for k, v in fields.items()
    ]
    safe = Path(filename).name.replace('"', "_")
    chunks.append(
        f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{safe}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
    )
    chunks.append(file_bytes)
    chunks.append(f"\r\n--{b}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={b}"


class GroqWhisperClient:
    MODELS = ("whisper-large-v3-turbo", "whisper-large-v3")

    def __init__(self, key_ring: Optional[EnvKeyRing] = None, transport: Optional[HttpTransportFn] = None) -> None:
        self.key_ring = key_ring or EnvKeyRing("GROQ_API_KEY")
        self.transport = transport or _default_http_transport

    def transcribe(self, audio_path: str | Path, language: str = "tr", timeout: float = 90.0) -> Tuple[str, str, List[str]]:
        path = Path(audio_path).resolve()
        warnings: List[str] = []
        if not path.exists() or not path.is_file():
            return "", "", [f"Ses dosyası bulunamadı: {audio_path}"]
        size = path.stat().st_size
        if size == 0:
            return "", "", ["Ses dosyası boş."]
        if size > GROQ_MAX_AUDIO_BYTES:
            return "", "", [f"Ses dosyası ({size / (1024*1024):.1f} MB) 25 MB Groq sınırını aşıyor."]
        if self.key_ring.count == 0:
            return "", "", ["GROQ_API_KEY tanımlı olmadığı için ses çözümleme atlandı."]

        audio_bytes = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "audio/mpeg"
        for model_name in self.MODELS:
            for _ in range(max(1, min(3, self.key_ring.count))):
                api_key = self.key_ring.acquire()
                if not api_key:
                    break
                fields = {"model": model_name, "response_format": "json"}
                if language:
                    fields["language"] = language
                body, content_header = _encode_multipart(fields, "file", path.name, ctype, audio_bytes)
                status, _, raw = self.transport(
                    "POST", GROQ_TRANSCRIBE_URL,
                    {"Authorization": f"Bearer {api_key}", "Content-Type": content_header},
                    body, timeout,
                )
                if status == 200:
                    try:
                        return str(json.loads(raw.decode("utf-8", errors="replace")).get("text") or "").strip(), f"groq/{model_name}", warnings
                    except json.JSONDecodeError:
                        warnings.append(f"Groq JSON çözülemedi ({model_name}).")
                        break
                if status in (429, 503):
                    self.key_ring.mark_cooldown(api_key, 45.0)
                    warnings.append(f"Groq kota/yoğunluk ({status}) — sıradaki anahtar deneniyor.")
                    continue
                warnings.append(f"Groq hatası ({model_name}, HTTP {status}): {raw.decode('utf-8', errors='replace')[:160]}")
                break
        return "", "", warnings


class GeminiMediaAnalyzer:
    DEFAULT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash")

    def __init__(
        self,
        key_ring: Optional[EnvKeyRing] = None,
        transport: Optional[HttpTransportFn] = None,
        models: Optional[Sequence[str]] = None,
    ) -> None:
        self.key_ring = key_ring or EnvKeyRing("GEMINI_API_KEY")
        self.transport = transport or _default_http_transport
        self.models = tuple(models) if models else self.DEFAULT_MODELS

    @staticmethod
    def _extract_text(payload: Dict[str, Any]) -> str:
        cands = payload.get("candidates") or []
        if not cands:
            return ""
        parts = ((cands[0].get("content") or {}).get("parts")) or []
        return "\n".join(str(p["text"]) for p in parts if isinstance(p, dict) and p.get("text")).strip()

    def _generate(self, parts: List[Dict[str, Any]], timeout: float = 90.0, max_tokens: int = 1100) -> Tuple[str, str, List[str]]:
        warnings: List[str] = []
        if self.key_ring.count == 0:
            return "", "", ["GEMINI_API_KEY tanımlı olmadığı için görsel/video analizi atlandı."]
        payload = json.dumps({
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": max_tokens},
        }).encode("utf-8")

        for model_name in self.models:
            for _ in range(max(1, min(3, self.key_ring.count))):
                api_key = self.key_ring.acquire()
                if not api_key:
                    break
                url = f"{GEMINI_API_BASE}/v1beta/models/{model_name}:generateContent"
                status, _, raw = self.transport(
                    "POST", url, {"Content-Type": "application/json", "x-goog-api-key": api_key}, payload, timeout
                )
                if status == 200:
                    try:
                        txt = self._extract_text(json.loads(raw.decode("utf-8", errors="replace")))
                        if txt:
                            return txt, f"gemini/{model_name}", warnings
                        warnings.append(f"Gemini boş yanıt döndü ({model_name}).")
                        break
                    except json.JSONDecodeError:
                        warnings.append(f"Gemini JSON çözülemedi ({model_name}).")
                        break
                if status in (429, 503):
                    self.key_ring.mark_cooldown(api_key, 45.0)
                    warnings.append(f"Gemini kota/yoğunluk ({status}) — yedek deneniyor.")
                    continue
                warnings.append(f"Gemini hatası ({model_name}, HTTP {status}): {raw.decode('utf-8', errors='replace')[:160]}")
                break
        return "", "", warnings

    def analyze_keyframes(
        self, frame_paths: Sequence[str | Path], user_focus: str = "", transcript_excerpt: str = "", max_frames: int = 6
    ) -> Tuple[str, str, List[str]]:
        valid = [Path(fp).resolve() for fp in frame_paths[: max(1, min(8, int(max_frames)))]]
        valid = [p for p in valid if p.exists() and p.is_file() and p.stat().st_size > 0]
        if not valid:
            return "", "", ["Analiz edilecek geçerli kare bulunamadı."]

        lines = [
            "Bu görüntüler bir videodan kronolojik olarak çıkarılmış anahtar karelerdir.",
            "Yoğun ve net bir Türkçe özet çıkar: 1) Slayt, grafik, formül veya kodlar. 2) Kareler arası akış. 3) En önemli 3-5 bulgu.",
        ]
        if user_focus.strip():
            lines.append(f"Kullanıcı odağı: {user_focus.strip()}")
        if transcript_excerpt.strip():
            lines.append(f"Ses transkripti özeti:\n{transcript_excerpt.strip()[:1800]}")

        parts: List[Dict[str, Any]] = [{"text": "\n".join(lines)}]
        for idx, fp in enumerate(valid, start=1):
            mime = mimetypes.guess_type(str(fp))[0] or "image/jpeg"
            parts.append({"text": f"[Kare {idx}/{len(valid)}]"})
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(fp.read_bytes()).decode("ascii")}})
        return self._generate(parts, timeout=90.0, max_tokens=1100)

    def analyze_video_via_files_api(
        self, video_path: str | Path, mime_type: str = "video/mp4", user_focus: str = "",
        poll_interval: float = 2.0, max_polls: int = 25,
    ) -> Tuple[str, str, List[str]]:
        path = Path(video_path).resolve()
        warnings: List[str] = []
        if not path.exists() or not path.is_file():
            return "", "", [f"Video dosyası bulunamadı: {video_path}"]
        api_key = self.key_ring.acquire()
        if not api_key:
            return "", "", ["GEMINI_API_KEY tanımlı olmadığı için Gemini Files API kullanılamadı."]

        video_bytes = path.read_bytes()
        start_url = f"{GEMINI_API_BASE}/upload/v1beta/files"
        st_code, st_hdrs, st_raw = self.transport(
            "POST", start_url,
            {
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(len(video_bytes)),
                "X-Goog-Upload-Header-Content-Type": mime_type,
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            json.dumps({"file": {"display_name": path.name[:80]}}).encode("utf-8"), 30.0,
        )
        upload_url = st_hdrs.get("x-goog-upload-url", "")
        if st_code not in (200, 201) or not upload_url:
            return "", "", [f"Gemini Files API başlatılamadı (HTTP {st_code}): {st_raw.decode('utf-8', errors='replace')[:140]}"]

        up_code, _, up_raw = self.transport(
            "POST", upload_url,
            {"Content-Length": str(len(video_bytes)), "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
            video_bytes, 180.0,
        )
        if up_code not in (200, 201):
            return "", "", [f"Gemini video yükleme hatası (HTTP {up_code}): {up_raw.decode('utf-8', errors='replace')[:140]}"]

        file_obj = (json.loads(up_raw.decode("utf-8", errors="replace"))).get("file") or {}
        file_uri, file_name = str(file_obj.get("uri") or ""), str(file_obj.get("name") or "")
        state = str(file_obj.get("state") or "ACTIVE").upper()
        if not file_uri:
            return "", "", ["Gemini Files API geçerli dosya URI döndürmedi."]

        try:
            polls = 0
            while state == "PROCESSING" and file_name and polls < max_polls:
                if poll_interval > 0:
                    time.sleep(poll_interval)
                polls += 1
                p_code, _, p_raw = self.transport(
                    "GET", f"{GEMINI_API_BASE}/v1beta/{file_name}", {"x-goog-api-key": api_key}, None, 20.0
                )
                if p_code != 200:
                    warnings.append(f"Video durum sorgusu HTTP {p_code} döndü.")
                    break
                p_data = json.loads(p_raw.decode("utf-8", errors="replace"))
                state = str((p_data.get("file") or p_data).get("state") or "ACTIVE").upper()

            if state != "ACTIVE":
                warnings.append(f"Gemini video işleme durumu: {state}")
                return "", "", warnings

            prompt = "Bu videoyu Türkçe özetle: 1) Ana konu ve konuşma akışı. 2) Ekrandaki kritik slayt/grafik/kodlar. 3) Temel sonuçlar."
            if user_focus.strip():
                prompt += f"\nKullanıcı odağı: {user_focus.strip()}"
            txt, model_used, g_warns = self._generate(
                [{"file_data": {"mime_type": mime_type, "file_uri": file_uri}}, {"text": prompt}],
                timeout=120.0, max_tokens=1400,
            )
            warnings.extend(g_warns)
            return txt, model_used, warnings
        finally:
            if file_name:
                try:
                    self.transport("DELETE", f"{GEMINI_API_BASE}/v1beta/{file_name}", {"x-goog-api-key": api_key}, None, 15.0)
                except Exception:
                    pass


@dataclass
class MediaAnalysisResult:
    file_path: str
    filename: str
    modality: str
    route_strategy: str
    recommended_tier: str
    transcript: str = ""
    visual_summary: str = ""
    prompt_context: str = ""
    models_used: List[str] = field(default_factory=list)
    extracted_frames: List[str] = field(default_factory=list)
    extracted_audio_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    from_cache: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "filename": self.filename,
            "modality": self.modality,
            "route_strategy": self.route_strategy,
            "recommended_tier": self.recommended_tier,
            "transcript": self.transcript,
            "visual_summary": self.visual_summary,
            "prompt_context": self.prompt_context,
            "models_used": self.models_used,
            "extracted_frames": self.extracted_frames,
            "extracted_audio_path": self.extracted_audio_path,
            "metadata": self.metadata,
            "warnings": self.warnings,
            "from_cache": self.from_cache,
        }


class MediaAnalysisPipeline:
    def __init__(
        self,
        router: Optional[MultiModalRouter] = None,
        whisper_client: Optional[GroqWhisperClient] = None,
        gemini_analyzer: Optional[GeminiMediaAnalyzer] = None,
    ) -> None:
        self.router = router or MultiModalRouter()
        self.whisper = whisper_client or GroqWhisperClient()
        self.gemini = gemini_analyzer or GeminiMediaAnalyzer()

    @staticmethod
    def _fingerprint(path: Path) -> str:
        st = path.stat()
        h = hashlib.sha256(f"{path.name}:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
        with path.open("rb") as fh:
            h.update(fh.read(65536))
        return h.hexdigest()[:16]

    @staticmethod
    def _build_prompt_context(res: MediaAnalysisResult, max_chars: int = 5500) -> str:
        lines = [f"[MEDYA ANALİZ BAĞLAMI] Dosya: {res.filename} | Tür: {res.modality} | Katman: {res.recommended_tier}"]
        if res.metadata.get("duration_sec") is not None:
            lines.append(f"Süre: {res.metadata['duration_sec']} sn")
        if res.models_used:
            lines.append("Analiz Motorları: " + ", ".join(res.models_used))
        if res.transcript.strip():
            lines.append("\n### Ses Transkripti\n" + res.transcript.strip()[:2800])
        if res.visual_summary.strip():
            lines.append("\n### Görsel / Video Özeti\n" + res.visual_summary.strip()[:2200])
        if not res.transcript.strip() and not res.visual_summary.strip():
            lines.append("Not: Ham medya içeriği çözümlenemedi; yalnızca dosya üstverisi mevcut.")
        if res.warnings:
            lines.append("\nUyarılar: " + " | ".join(res.warnings[:4]))
        joined = "\n".join(lines).strip()
        return joined if len(joined) <= max_chars else joined[: max_chars - 24].rstrip() + "\n... [bağlam kısaltıldı]"

    def analyze_media(
        self,
        file_path: str | Path,
        *,
        work_dir: Optional[str | Path] = None,
        user_focus: str = "",
        language: str = "tr",
        max_frames: int = 6,
        use_cache: bool = True,
        decision: Optional[MediaRouteDecision] = None,
        poll_interval: float = 2.0,
    ) -> MediaAnalysisResult:
        path = Path(file_path).resolve()
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Medya dosyası bulunamadı: {file_path}")

        cache_dir = Path(work_dir).resolve() if work_dir else path.parent.resolve()
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{path.name}.analysis.json"
        fp = self._fingerprint(path)

        if use_cache and not user_focus.strip() and cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if cached.get("fingerprint") == fp and isinstance(cached.get("result"), dict):
                    d = cached["result"]
                    return MediaAnalysisResult(
                        file_path=d.get("file_path", str(path)), filename=d.get("filename", path.name),
                        modality=d.get("modality", "unknown"), route_strategy=d.get("route_strategy", ""),
                        recommended_tier=d.get("recommended_tier", "alaz"), transcript=d.get("transcript", ""),
                        visual_summary=d.get("visual_summary", ""), prompt_context=d.get("prompt_context", ""),
                        models_used=list(d.get("models_used") or []), extracted_frames=list(d.get("extracted_frames") or []),
                        extracted_audio_path=d.get("extracted_audio_path"), metadata=dict(d.get("metadata") or {}),
                        warnings=list(d.get("warnings") or []), from_cache=True,
                    )
            except Exception:
                pass

        if decision is None:
            decision = self.router.route_file(path)
            if decision.modality == "video":
                decision = self.router.prepare_video_context(path, work_dir=cache_dir, max_frames=max_frames, extract_audio=True)

        res = MediaAnalysisResult(
            file_path=str(path), filename=decision.filename, modality=decision.modality,
            route_strategy=decision.route_strategy, recommended_tier=decision.recommended_tier,
            extracted_frames=list(decision.extracted_frames), extracted_audio_path=decision.extracted_audio_path,
            metadata=dict(decision.metadata), warnings=list(decision.warnings),
        )

        if decision.modality == "audio":
            txt, m, w = self.whisper.transcribe(path, language=language)
            res.transcript = txt
            if m:
                res.models_used.append(m)
            res.warnings.extend(w)
        elif decision.modality == "image":
            vis, m, w = self.gemini.analyze_keyframes([path], user_focus=user_focus, max_frames=1)
            res.visual_summary = vis
            if m:
                res.models_used.append(m)
            res.warnings.extend(w)
        elif decision.modality == "video":
            if decision.extracted_audio_path and Path(decision.extracted_audio_path).exists():
                txt, wm, ww = self.whisper.transcribe(decision.extracted_audio_path, language=language)
                res.transcript = txt
                if wm:
                    res.models_used.append(wm)
                res.warnings.extend(ww)
            if decision.extracted_frames:
                vis, gm, gw = self.gemini.analyze_keyframes(
                    decision.extracted_frames, user_focus=user_focus, transcript_excerpt=res.transcript, max_frames=max_frames
                )
            else:
                vis, gm, gw = self.gemini.analyze_video_via_files_api(
                    path, mime_type=decision.mime_type or "video/mp4", user_focus=user_focus, poll_interval=poll_interval
                )
            res.visual_summary = vis
            if gm:
                res.models_used.append(gm)
            res.warnings.extend(gw)

        res.prompt_context = self._build_prompt_context(res)
        if use_cache and not user_focus.strip() and (res.transcript or res.visual_summary):
            try:
                cache_file.write_text(json.dumps({"fingerprint": fp, "result": res.to_dict()}, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass
        return res


def _make_tiny_png(path: Path) -> None:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
    raw = (b"\x00" + bytes((14, 17, 23)) * 16) * 16
    ihdr = struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _make_tiny_mp4(path: Path, duration_sec: int = 90) -> None:
    ftyp = struct.pack(">I4s4sI", 16, b"ftyp", b"isom", 512)
    mvhd_p = struct.pack(">BBHIIII", 0, 0, 0, 0, 0, 1000, duration_sec * 1000)
    path.write_bytes(ftyp + struct.pack(">I4s", 8 + len(mvhd_p), b"mvhd") + mvhd_p)


def _run_self_tests() -> None:
    with tempfile.TemporaryDirectory(prefix="gokboru_faz6_p1_") as tmp:
        tmp_dir = Path(tmp)

        # TEST 1: Anahtar rotasyonu & 429 soğuma
        ring = EnvKeyRing("TEST_KEY", explicit_keys=["k1, k2", "k3"])
        assert ring.count == 3 and ring.acquire() == "k1"
        ring.mark_cooldown("k1", 60.0)
        assert ring.acquire() == "k2" and ring.acquire() == "k3" and ring.acquire() == "k2"

        calls: List[Tuple[str, str]] = []
        def mock_http(method: str, url: str, headers: Dict[str, str], body: Optional[bytes], timeout: float) -> Tuple[int, Dict[str, str], bytes]:
            calls.append((method, url))
            if "api.groq.com" in url:
                return 200, {}, json.dumps({"text": "Parasal aktarım mekanizması faiz kanalıyla çalışır."}).encode("utf-8")
            if "/upload/v1beta/files" in url:
                return 200, {"x-goog-upload-url": "https://mock.upload/s1"}, b"{}"
            if "mock.upload/s1" in url:
                return 200, {}, json.dumps({"file": {"name": "files/vid123", "uri": "https://mock.files/vid123", "state": "PROCESSING"}}).encode("utf-8")
            if method == "GET" and "/v1beta/files/vid123" in url:
                return 200, {}, json.dumps({"name": "files/vid123", "state": "ACTIVE"}).encode("utf-8")
            if method == "DELETE" and "/v1beta/files/vid123" in url:
                return 200, {}, b"{}"
            if ":generateContent" in url:
                return 200, {}, json.dumps({"candidates": [{"content": {"parts": [{"text": "IS-LM grafiği ve faiz etkisi analiz edildi."}]}}]}).encode("utf-8")
            return 404, {}, b"not found"

        pipe = MediaAnalysisPipeline(
            whisper_client=GroqWhisperClient(EnvKeyRing("G", explicit_keys=["g1"]), transport=mock_http),
            gemini_analyzer=GeminiMediaAnalyzer(EnvKeyRing("M", explicit_keys=["m1"]), transport=mock_http),
        )

        # TEST 2: Ses (MP3) -> Whisper
        mp3 = tmp_dir / "ders.mp3"
        mp3.write_bytes(b"ID3" + b"\x01" * 128)
        r_aud = pipe.analyze_media(mp3, work_dir=tmp_dir / "cache")
        assert "Parasal aktarım" in r_aud.transcript and "groq/whisper-large-v3-turbo" in r_aud.models_used

        # TEST 3: Hibrit Video (Kare + Ses)
        mp4_h = tmp_dir / "hibrit.mp4"
        _make_tiny_mp4(mp4_h, 60)
        f1 = tmp_dir / "k1.png"
        _make_tiny_png(f1)
        dec_h = pipe.router.route_file(mp4_h)
        dec_h.extracted_frames, dec_h.extracted_audio_path = [str(f1)], str(mp3)
        r_h = pipe.analyze_media(mp4_h, work_dir=tmp_dir / "cache", decision=dec_h)
        assert "Parasal aktarım" in r_h.transcript and "IS-LM" in r_h.visual_summary and len(r_h.models_used) == 2

        # TEST 4: Kare olmadan Video -> Gemini Files API + DELETE temizliği
        mp4_d = tmp_dir / "tam.mp4"
        _make_tiny_mp4(mp4_d, 180)
        dec_d = pipe.router.route_file(mp4_d)
        dec_d.extracted_frames, dec_d.extracted_audio_path = [], None
        r_d = pipe.analyze_media(mp4_d, work_dir=tmp_dir / "cache", decision=dec_d, poll_interval=0.0)
        assert "IS-LM" in r_d.visual_summary and any(m == "DELETE" and "vid123" in u for m, u in calls)

        # TEST 5: Önbellek (0 ekstra çağrı) + Anahtarsız zarif düşüş
        before = len(calls)
        r_c = pipe.analyze_media(mp3, work_dir=tmp_dir / "cache")
        assert r_c.from_cache is True and len(calls) == before

        no_key = MediaAnalysisPipeline(
            whisper_client=GroqWhisperClient(EnvKeyRing("E1", explicit_keys=[]), transport=mock_http),
            gemini_analyzer=GeminiMediaAnalyzer(EnvKeyRing("E2", explicit_keys=[]), transport=mock_http),
        )
        r_nk = no_key.analyze_media(mp3, work_dir=tmp_dir / "cache2", use_cache=False)
        assert r_nk.transcript == "" and len(r_nk.warnings) >= 1

        print(f"FAZ 6 — PART 1 (media_pipeline.py) TÜM TESTLER GEÇTİ (5/5)! [MockCalls={len(calls)}]")


if __name__ == "__main__":
    _run_self_tests()
# === DOSYA SONU ===
