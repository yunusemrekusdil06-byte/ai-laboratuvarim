from __future__ import annotations

import mimetypes
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".mpeg", ".mpg"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
DOC_EXTS = {".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".xls", ".pptx", ".rtf"}
CODE_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json",
    ".sql", ".yaml", ".yml", ".sh", ".bash", ".toml", ".ini", ".xml",
}
MAX_SIZES_MB = {
    "video": 100.0, "audio": 30.0, "image": 20.0,
    "document": 40.0, "code": 10.0, "unknown": 20.0,
}


@dataclass
class MediaRouteDecision:
    file_path: str
    filename: str
    extension: str
    mime_type: str
    modality: str
    size_bytes: int
    size_mb: float
    route_strategy: str
    recommended_provider: str
    recommended_tier: str
    requires_gemini_file_api: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    extracted_frames: List[str] = field(default_factory=list)
    extracted_audio_path: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "filename": self.filename,
            "extension": self.extension,
            "mime_type": self.mime_type,
            "modality": self.modality,
            "size_bytes": self.size_bytes,
            "size_mb": round(self.size_mb, 3),
            "route_strategy": self.route_strategy,
            "recommended_provider": self.recommended_provider,
            "recommended_tier": self.recommended_tier,
            "requires_gemini_file_api": self.requires_gemini_file_api,
            "metadata": self.metadata,
            "extracted_frames": self.extracted_frames,
            "extracted_audio_path": self.extracted_audio_path,
            "warnings": self.warnings,
        }


class MultiModalRouter:
    @staticmethod
    def _sniff_magic_mime(path: Path) -> Optional[str]:
        try:
            with path.open("rb") as fh:
                head = fh.read(32)
        except OSError:
            return None
        if len(head) >= 8 and head[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if len(head) >= 3 and head[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if len(head) >= 6 and head[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
        if len(head) >= 4 and head[:4] == b"%PDF":
            return "application/pdf"
        if len(head) >= 12 and head[4:8] == b"ftyp":
            brand = head[8:12]
            if brand == b"qt  ":
                return "video/quicktime"
            if brand == b"M4A ":
                return "audio/mp4"
            return "video/mp4"
        if len(head) >= 4 and head[:4] == b"\x1a\x45\xdf\xa3":
            return "video/webm"
        if len(head) >= 4 and head[:4] == b"OggS":
            return "audio/ogg"
        if len(head) >= 4 and head[:4] == b"fLaC":
            return "audio/flac"
        if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            return "audio/wav"
        if len(head) >= 3 and (head[:3] == b"ID3" or (head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)):
            return "audio/mpeg"
        return None

    @staticmethod
    def _parse_image_dimensions(path: Path) -> Tuple[Optional[int], Optional[int]]:
        try:
            with path.open("rb") as fh:
                head = fh.read(32)
                if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n":
                    w, h = struct.unpack(">II", head[16:24])
                    return int(w), int(h)
                if len(head) >= 10 and head[:6] in (b"GIF87a", b"GIF89a"):
                    w, h = struct.unpack("<HH", head[6:10])
                    return int(w), int(h)
        except OSError:
            pass
        if fitz is not None:
            try:
                doc = fitz.open(str(path))
                if len(doc) > 0:
                    r = doc[0].rect
                    doc.close()
                    return int(round(r.width)), int(round(r.height))
                doc.close()
            except Exception:
                pass
        return None, None

    @staticmethod
    def _parse_mp4_duration_seconds(path: Path) -> Optional[float]:
        try:
            size = path.stat().st_size
            chunks: List[bytes] = []
            with path.open("rb") as fh:
                chunks.append(fh.read(min(size, 512 * 1024)))
                if size > 512 * 1024:
                    fh.seek(max(0, size - 512 * 1024))
                    chunks.append(fh.read(512 * 1024))
            for blob in chunks:
                idx = blob.find(b"mvhd")
                if idx == -1 or idx + 24 > len(blob):
                    continue
                ver = blob[idx + 4]
                if ver == 0 and idx + 24 <= len(blob):
                    ts, dur = struct.unpack(">II", blob[idx + 16 : idx + 24])
                    if ts > 0:
                        return round(dur / float(ts), 2)
                elif ver == 1 and idx + 36 <= len(blob):
                    ts, dur = struct.unpack(">IQ", blob[idx + 24 : idx + 36])
                    if ts > 0:
                        return round(dur / float(ts), 2)
        except OSError:
            pass
        return None

    @staticmethod
    def _probe_video_ffprobe(path: Path) -> Dict[str, Any]:
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            return {}
        try:
            proc = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
                 "-of", "default=noprint_wrappers=1", str(path)],
                capture_output=True, text=True, timeout=10, check=False,
            )
            if proc.returncode != 0:
                return {}
            meta: Dict[str, Any] = {}
            for line in proc.stdout.splitlines():
                if "=" not in line:
                    continue
                k, v = (x.strip() for x in line.split("=", 1))
                if k == "duration":
                    try:
                        meta["duration_sec"] = round(float(v), 2)
                    except ValueError:
                        pass
                elif k in ("width", "height"):
                    try:
                        meta[k] = int(v)
                    except ValueError:
                        pass
                elif k == "codec_type" and v == "audio":
                    meta["has_audio"] = True
            return meta
        except Exception:
            return {}

    def route_file(self, file_path: Union[str, Path]) -> MediaRouteDecision:
        path = Path(file_path).resolve()
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Dosya bulunamadı: {file_path}")

        ext = path.suffix.lower()
        size_bytes = path.stat().st_size
        size_mb = size_bytes / (1024.0 * 1024.0)
        mime_type = self._sniff_magic_mime(path) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        warnings: List[str] = []
        metadata: Dict[str, Any] = {}

        if ext in VIDEO_EXTS or mime_type.startswith("video/"):
            modality = "video"
        elif ext in AUDIO_EXTS or mime_type.startswith("audio/"):
            modality = "audio"
        elif ext in IMAGE_EXTS or mime_type.startswith("image/"):
            modality = "image"
        elif ext in CODE_EXTS:
            modality = "code"
        elif ext in DOC_EXTS or mime_type == "application/pdf":
            modality = "document"
        else:
            modality = "unknown"

        max_mb = MAX_SIZES_MB.get(modality, 20.0)
        if size_mb > max_mb:
            warnings.append(f"Dosya boyutu ({size_mb:.1f} MB) önerilen {max_mb:.0f} MB sınırını aşıyor.")

        requires_gemini = False
        if modality == "video":
            metadata.update(self._probe_video_ffprobe(path))
            if "duration_sec" not in metadata:
                dur = self._parse_mp4_duration_seconds(path)
                if dur is not None:
                    metadata["duration_sec"] = dur
            has_ff = bool(shutil.which("ffmpeg"))
            metadata["ffmpeg_available"] = has_ff
            requires_gemini = True
            recommended_provider = "gemini"
            if size_mb > 18.0 or (metadata.get("duration_sec") or 0) > 120:
                route_strategy, recommended_tier = "gemini_video_files_api", "kun"
            elif has_ff:
                route_strategy, recommended_tier = "hybrid_video_frames_and_whisper", "alaz"
            else:
                route_strategy, recommended_tier = "gemini_video_inline_or_files_api", "alaz"
        elif modality == "audio":
            route_strategy, recommended_provider, recommended_tier = "groq_whisper_transcription", "groq", "yalin"
        elif modality == "image":
            w, h = self._parse_image_dimensions(path)
            if w and h:
                metadata["width"], metadata["height"] = w, h
            route_strategy, recommended_provider, recommended_tier = "vision_direct", "gemini", "alaz"
        elif modality == "document":
            if ext == ".pdf" and fitz is not None:
                try:
                    doc = fitz.open(str(path))
                    metadata["page_count"] = len(doc)
                    sample = "".join(doc[i].get_text("text") for i in range(min(3, len(doc))))
                    doc.close()
                    metadata["appears_scanned"] = len(sample.strip()) < 40
                except Exception:
                    pass
            if metadata.get("appears_scanned"):
                route_strategy, requires_gemini, recommended_provider, recommended_tier = "gemini_native_pdf_ocr", size_mb > 15.0, "gemini", "kun"
            elif (metadata.get("page_count") or 0) > 40 or size_mb > 10.0:
                route_strategy, recommended_provider, recommended_tier = "rag_chunked_with_kun_synthesis", "gemini", "kun"
            else:
                route_strategy, recommended_provider, recommended_tier = "rag_document_standard", "auto", "alaz"
        elif modality == "code":
            try:
                metadata["line_count"] = sum(1 for _ in path.open("r", encoding="utf-8", errors="ignore"))
            except OSError:
                pass
            route_strategy, recommended_provider, recommended_tier = "code_static_and_llm_review", "auto", "alaz"
        else:
            route_strategy, recommended_provider, recommended_tier = "fallback_binary_metadata", "auto", "yalin"
            warnings.append("Bilinmeyen dosya türü; yalnızca temel metin/üstveri okunabilir.")

        return MediaRouteDecision(
            file_path=str(path), filename=path.name, extension=ext, mime_type=mime_type,
            modality=modality, size_bytes=size_bytes, size_mb=size_mb,
            route_strategy=route_strategy, recommended_provider=recommended_provider,
            recommended_tier=recommended_tier, requires_gemini_file_api=requires_gemini,
            metadata=metadata, warnings=warnings,
        )

    def prepare_video_context(
        self, video_path: Union[str, Path], work_dir: Union[str, Path],
        max_frames: int = 6, extract_audio: bool = True,
    ) -> MediaRouteDecision:
        decision = self.route_file(video_path)
        if decision.modality != "video":
            return decision
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            decision.warnings.append("Sistemde ffmpeg bulunamadı; video doğrudan Gemini Files API ile işlenecek.")
            return decision

        out_dir = Path(work_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(video_path).stem)[:40] or "video"
        duration = float(decision.metadata.get("duration_sec") or 0.0)
        max_frames = max(1, min(12, int(max_frames)))
        fps_expr = f"fps={max(0.05, max_frames / duration):.4f}" if duration > 1.0 else "fps=1"
        try:
            subprocess.run(
                [ffmpeg, "-y", "-i", str(video_path), "-vf", f"{fps_expr},scale='min(1024,iw)':-2",
                 "-frames:v", str(max_frames), "-q:v", "4", str(out_dir / f"{stem}_frame_%02d.jpg")],
                capture_output=True, timeout=45, check=False,
            )
            decision.extracted_frames = sorted(str(p) for p in out_dir.glob(f"{stem}_frame_*.jpg"))[:max_frames]
        except Exception as exc:
            decision.warnings.append(f"Video kare çıkarımı atlandı: {exc}")

        if extract_audio:
            audio_out = out_dir / f"{stem}_audio.mp3"
            try:
                proc = subprocess.run(
                    [ffmpeg, "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(audio_out)],
                    capture_output=True, timeout=45, check=False,
                )
                if proc.returncode == 0 and audio_out.exists() and audio_out.stat().st_size > 512:
                    decision.extracted_audio_path = str(audio_out)
            except Exception as exc:
                decision.warnings.append(f"Video ses çıkarımı atlandı: {exc}")
        return decision


def _run_self_tests() -> None:
    with tempfile.TemporaryDirectory(prefix="gokboru_mrouter_") as tmp:
        td = Path(tmp)
        r = MultiModalRouter()
        mp4 = td / "ders.mp4"
        ftyp = struct.pack(">I4s4sI", 16, b"ftyp", b"isom", 512)
        mvhd_p = struct.pack(">BBHIIII", 0, 0, 0, 0, 0, 1000, 150000)
        mp4.write_bytes(ftyp + struct.pack(">I4s", 8 + len(mvhd_p), b"mvhd") + mvhd_p)
        d = r.route_file(mp4)
        assert d.modality == "video" and d.metadata.get("duration_sec") == 150.0 and d.recommended_tier == "kun"

        png = td / "g.png"
        def ck(t: bytes, b: bytes) -> bytes:
            return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
        ihdr = struct.pack(">IIBBBBB", 40, 20, 8, 2, 0, 0, 0)
        raw = (b"\x00" + bytes((18, 45, 86)) * 40) * 20
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", ihdr) + ck(b"IDAT", zlib.compress(raw)) + ck(b"IEND", b""))
        di = r.route_file(png)
        assert di.modality == "image" and di.metadata.get("width") == 40
        print("PART 2A (media_router.py) TESTLERİ GEÇTİ (2/2)!")


if __name__ == "__main__":
    _run_self_tests()
# === DOSYA SONU ===
