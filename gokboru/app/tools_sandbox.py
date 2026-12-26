"""
GÖKBÖRÜ AI v2.0 — Gerçek Python/Grafik Motoru, Akademik/Mali Veri Araçları ve Sandbox Öz-Geliştirme
Dosya: app/tools_sandbox.py

Araçlar:
1. run_python_sandbox      : İzole Python hesaplayıcı + matplotlib koyu-altın grafik üretici
2. search_academic_papers  : OpenAlex + arXiv gerçek hakemli makale ve atıf radarı (anahtarsız)
3. fetch_market_data       : yfinance ile ham piyasa/kur/endeks verisi (anahtarsız)
4. fetch_resmi_gazete      : Bugünün Resmi Gazete fihristi ve mali/iktisadi madde tarayıcı
5. read_webpage_jina       : r.jina.ai üzerinden herhangi bir URL'nin tam temiz metnini okuma
6. reverse_geocode_coords  : OpenStreetMap Nominatim ile GPS koordinatından il/ilçe tespiti
7. read_own_code & test_and_apply_code_patch : Güvenli Sandbox Öz-Geliştirme motoru

Test Etme:
    python gokboru/app/tools_sandbox.py
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from app.google_tools import (
        check_fact_claims,
        check_url_safety,
        search_google_books,
        search_knowledge_graph,
        search_youtube_videos,
    )
except ImportError:
    from google_tools import (  # type: ignore
        check_fact_claims,
        check_url_safety,
        search_google_books,
        search_knowledge_graph,
        search_youtube_videos,
    )


APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
STATIC_DIR = BASE_DIR / "static"
PLOTS_DIR = STATIC_DIR / "generated_plots"
BACKUPS_DIR = BASE_DIR / "backups"

TR_TZ = timezone(timedelta(hours=3))

MARKET_TICKER_MAP: Dict[str, Tuple[str, str]] = {
    "dolar": ("TRY=X", "USD/TRY Kuru"),
    "usd": ("TRY=X", "USD/TRY Kuru"),
    "euro": ("EURTRY=X", "EUR/TRY Kuru"),
    "eur": ("EURTRY=X", "EUR/TRY Kuru"),
    "altın": ("GC=F", "Ons Altın (USD)"),
    "altin": ("GC=F", "Ons Altın (USD)"),
    "ons": ("GC=F", "Ons Altın (USD)"),
    "bist": ("XU100.IS", "BIST 100 Endeksi"),
    "borsa": ("XU100.IS", "BIST 100 Endeksi"),
    "xu100": ("XU100.IS", "BIST 100 Endeksi"),
    "s&p": ("^GSPC", "S&P 500 Endeksi"),
    "sp500": ("^GSPC", "S&P 500 Endeksi"),
    "nasdaq": ("^IXIC", "NASDAQ Composite"),
    "bitcoin": ("BTC-USD", "Bitcoin (USD)"),
    "btc": ("BTC-USD", "Bitcoin (USD)"),
    "petrol": ("BZ=F", "Brent Petrol (USD)"),
}


def _http_get_text(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 18) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GokboruAI/2.0 (Academic & Economic Research Assistant)",
            **(headers or {}),
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        for enc in ("utf-8", "windows-1254", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")


# =============================================================================
# 1. GRAFİKLİ İZOLE PYTHON ÇALIŞTIRMA MOTORU (CODE INTERPRETER)
# =============================================================================

_FORBIDDEN_IMPORTS = {"subprocess", "shutil", "socket", "ctypes", "pty", "fcntl"}
_FORBIDDEN_OS_CALLS = {"system", "popen", "remove", "unlink", "rmdir", "kill", "execl", "execv", "execve", "spawnl", "spawnv"}


def _check_python_safety(code: str) -> Optional[str]:
    """Basit statik AST denetimi ile tehlikeli sistem çağrılarını engeller."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"Python sözdizimi hatası (Satır {exc.lineno}): {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in _FORBIDDEN_IMPORTS:
                    return f"Güvenlik kısıtı: '{root_mod}' modülüne izin verilmiyor."
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_mod = node.module.split(".")[0]
            if root_mod in _FORBIDDEN_IMPORTS:
                return f"Güvenlik kısıtı: '{root_mod}' modülüne izin verilmiyor."
        elif isinstance(node, ast.Attribute) and node.attr in _FORBIDDEN_OS_CALLS:
            if isinstance(node.value, ast.Name) and node.value.id == "os":
                return f"Güvenlik kısıtı: 'os.{node.attr}' çağrısına izin verilmiyor."
    return None


def run_python_sandbox(
    code: str,
    timeout: int = 20,
    plots_output_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Python kodunu ayrı bir geçici dizinde çalıştırır.
    Kod içinde plt.show() veya plt.savefig() çağrılmasa bile açık matplotlib figürlerini
    otomatik yakalar ve koyu-altın temalı PNG olarak kaydeder.
    """
    clean_code = (code or "").strip()
    if not clean_code:
        return {"ok": False, "stdout": "", "stderr": "Çalıştırılacak kod boş.", "plots": []}

    safety_err = _check_python_safety(clean_code)
    if safety_err:
        return {"ok": False, "stdout": "", "stderr": safety_err, "plots": []}

    target_plots_dir = plots_output_dir or PLOTS_DIR
    target_plots_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="gokboru_py_") as tmpdir:
        tmp_path = Path(tmpdir)
        user_script = tmp_path / "user_task.py"
        runner_script = tmp_path / "_runner.py"
        user_script.write_text(clean_code, encoding="utf-8")

        runner_code = f"""
import os, sys, runpy
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({{
        "figure.facecolor": "#0b0e15",
        "axes.facecolor": "#111622",
        "axes.edgecolor": "#475569",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.labelcolor": "#e4e6eb",
        "text.color": "#e4e6eb",
        "xtick.color": "#a1a1aa",
        "ytick.color": "#a1a1aa",
        "grid.color": "#272b36",
        "grid.alpha": 0.6,
    }})
    plt.show = lambda *a, **k: None
except Exception:
    plt = None

runpy.run_path({repr(str(user_script))}, run_name="__main__")

if plt is not None:
    fignums = plt.get_fignums()
    for idx, num in enumerate(fignums, start=1):
        fig = plt.figure(num)
        out_file = os.path.join({repr(str(tmp_path))}, f"plot_{{idx}}.png")
        try:
            fig.tight_layout()
        except Exception:
            pass
        fig.savefig(out_file, dpi=200, bbox_inches="tight", pad_inches=0.25, facecolor=fig.get_facecolor())
    plt.close("all")
"""
        runner_script.write_text(runner_code, encoding="utf-8")

        try:
            proc = subprocess.run(
                [sys.executable, str(runner_script)],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stdout": "",
                "stderr": f"Zaman aşımı: Kod {timeout} saniyeden uzun sürdü.",
                "plots": [],
            }

        saved_plots: List[str] = []
        for png_file in sorted(tmp_path.glob("*.png")):
            unique_name = f"gb_{uuid.uuid4().hex[:10]}.png"
            dest = target_plots_dir / unique_name
            shutil.copy2(png_file, dest)
            saved_plots.append(f"/static/generated_plots/{unique_name}")

        stdout_txt = (proc.stdout or "").strip()[:6000]
        stderr_txt = (proc.stderr or "").strip()[:3000]
        return {
            "ok": proc.returncode == 0,
            "stdout": stdout_txt,
            "stderr": stderr_txt,
            "plots": saved_plots,
        }


# =============================================================================
# 2. SIFIR HALÜSİNASYONLU AKADEMİK LİTERATÜR RADARI (OPENALEX + ARXIV)
# =============================================================================

def _reconstruct_openalex_abstract(inv_index: Optional[Dict[str, List[int]]]) -> str:
    if not inv_index or not isinstance(inv_index, dict):
        return ""
    pos_map: Dict[int, str] = {}
    for word, positions in inv_index.items():
        for p in positions:
            pos_map[int(p)] = word
    if not pos_map:
        return ""
    words = [pos_map[i] for i in sorted(pos_map.keys())]
    return " ".join(words)[:650]


def search_academic_papers(
    query: str,
    max_results: int = 5,
    from_year: Optional[int] = None,
) -> Tuple[str, List[Dict[str, str]]]:
    """
    OpenAlex (250M+ hakemli makale) ve arXiv üzerinden GERÇEK akademik makaleleri,
    yazarlarını, atıf sayılarını ve DOI bağlantılarını getirir.
    """
    clean_q = (query or "").strip()
    if not clean_q:
        return "", []

    encoded_q = urllib.parse.quote(clean_q)
    filter_part = f"&filter=from_publication_date:{from_year}-01-01" if from_year else ""
    url = (
        f"https://api.openalex.org/works?search={encoded_q}"
        f"&per-page={max_results}&sort=cited_by_count:desc{filter_part}"
    )

    blocks: List[str] = []
    sources: List[Dict[str, str]] = []

    try:
        raw = _http_get_text(url, timeout=16)
        data = json.loads(raw)
        for idx, work in enumerate(data.get("results", [])[:max_results], start=1):
            title = str(work.get("display_name") or "Başlıksız Makale").strip()
            year = work.get("publication_year") or "?"
            cited = work.get("cited_by_count", 0)
            doi = str(work.get("doi") or work.get("id") or "").strip()
            authors_list = [
                a.get("author", {}).get("display_name", "")
                for a in (work.get("authorships") or [])[:3]
                if a.get("author", {}).get("display_name")
            ]
            authors_str = ", ".join(authors_list) or "Bilinmeyen Yazar"
            abstract = _reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
            sources.append({"title": f"{title} ({year})", "url": doi})
            blocks.append(
                f"[Akademik {idx}] {title} ({year}) | Yazarlar: {authors_str} | Atıf: {cited}\n"
                f"DOI/Bağlantı: {doi}\n"
                f"Özet: {abstract or 'Özet veritabanında kısıtlı.'}"
            )
    except Exception as exc:
        blocks.append(f"[OpenAlex sorgusu uyarısı: {exc}]")

    # Sonuç azsa arXiv yedeğini de tara
    if len(sources) < 2:
        try:
            ax_url = (
                f"http://export.arxiv.org/api/query?search_query=all:{encoded_q}"
                f"&start=0&max_results={max_results}"
            )
            xml_txt = _http_get_text(ax_url, timeout=16)
            root = ET.fromstring(xml_txt)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for idx, entry in enumerate(root.findall("atom:entry", ns), start=len(sources) + 1):
                title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ns) or "")).strip()
                summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", ns) or "")).strip()[:500]
                link = (entry.findtext("atom:id", "", ns) or "").strip()
                pub = (entry.findtext("atom:published", "", ns) or "")[:4]
                if title:
                    sources.append({"title": f"[arXiv] {title} ({pub})", "url": link})
                    blocks.append(f"[arXiv {idx}] {title} ({pub})\nLink: {link}\nÖzet: {summary}")
        except Exception:
            pass

    return "\n\n".join(blocks), sources


# =============================================================================
# 3. HAM PİYASA & MAKRO VERİ MOTORU (YFINANCE)
# =============================================================================

def fetch_market_data(query: str, period: str = "1mo") -> Tuple[str, List[Dict[str, str]]]:
    """Kullanıcı mesajındaki kur/endeks/emtia sembollerini tespit edip ham piyasa verisini çeker."""
    try:
        import yfinance as yf  # type: ignore
    except ImportError:
        return "[yfinance kurulu değil; web araması kullanılacak]", []

    low = query.replace("İ", "i").replace("I", "ı").lower()
    matched: List[Tuple[str, str]] = []
    seen_tickers = set()
    for kw, (ticker, label) in MARKET_TICKER_MAP.items():
        if kw in low and ticker not in seen_tickers:
            seen_tickers.add(ticker)
            matched.append((ticker, label))

    if not matched:
        return "", []

    blocks: List[str] = []
    sources: List[Dict[str, str]] = []
    for ticker, label in matched[:4]:
        try:
            hist = yf.Ticker(ticker).history(period=period)
            if hist is None or hist.empty:
                continue
            last_close = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else last_close
            first_close = float(hist["Close"].iloc[0])
            daily_pct = ((last_close - prev_close) / prev_close * 100) if prev_close else 0.0
            period_pct = ((last_close - first_close) / first_close * 100) if first_close else 0.0
            high_p = float(hist["High"].max())
            low_p = float(hist["Low"].min())
            last_date = str(hist.index[-1])[:10]

            yf_url = f"https://finance.yahoo.com/quote/{urllib.parse.quote(ticker)}"
            sources.append({"title": f"{label} ({ticker})", "url": yf_url})
            blocks.append(
                f"• {label} [{ticker}] (Son işlem: {last_date}): "
                f"Son Fiyat = {last_close:,.4f} | Günlük Değişim = %{daily_pct:+.2f} | "
                f"Dönem ({period}) Değişim = %{period_pct:+.2f} | Dönem Aralığı = {low_p:,.4f} - {high_p:,.4f}"
            )
        except Exception:
            continue

    if not blocks:
        return "", []
    return "HAM PİYASA VERİLERİ (Yahoo Finance):\n" + "\n".join(blocks), sources


# =============================================================================
# 4. RESMİ GAZETE GÜNLÜK MALİ & İKTİSADİ TARAYICI
# =============================================================================

def fetch_resmi_gazete(dt: Optional[datetime] = None) -> Tuple[str, List[Dict[str, str]]]:
    """Bugünün Resmi Gazete fihristini çeker ve başlıkları temiz metin olarak döndürür."""
    now = dt or datetime.now(TR_TZ)
    date_slug = now.strftime("%Y/%m/%d")
    rg_url = f"https://www.resmigazete.gov.tr/eskiler/{date_slug}.htm"
    jina_url = f"https://r.jina.ai/{rg_url}"

    try:
        text = _http_get_text(jina_url, timeout=18)
        clean_lines = [
            re.sub(r"\s+", " ", line).strip()
            for line in text.splitlines()
            if len(line.strip()) > 12 and not line.strip().startswith(("http", "![", "Markdown Content"))
        ]
        summary_body = "\n".join(clean_lines[:55])[:4500]
        if summary_body:
            return (
                f"RESMİ GAZETE GÜNLÜK FİHRİSTİ ({now.strftime('%d.%m.%Y')}):\n{summary_body}",
                [{"title": f"T.C. Resmi Gazete ({now.strftime('%d.%m.%Y')})", "url": rg_url}],
            )
    except Exception as exc:
        return f"[Resmi Gazete doğrudan erişim uyarısı: {exc}]", []

    return "", []


# =============================================================================
# 5. TAM SAYFA WEB OKUYUCU (JINA READER) & GPS TERS COĞRAFİ KODLAMA
# =============================================================================

def read_webpage_jina(url: str, max_chars: int = 4500) -> str:
    """Verilen URL'nin zararlı bağlantı kontrolünü yapıp reklam/HTML karmaşasından arındırılmış tam metnini okur."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return ""
    safety = check_url_safety(clean_url, timeout_s=4.5)
    if not safety.get("safe", True):
        reasons = ", ".join(safety.get("threats") or ["Şüpheli bağlantı"])
        return f"[Güvenlik engeli ({clean_url}): Bağlantı reddedildi — {reasons}]"
    try:
        txt = _http_get_text(f"https://r.jina.ai/{clean_url}", timeout=18)
        return txt.strip()[:max_chars]
    except Exception as exc:
        return f"[Sayfa okunamadı ({clean_url}): {exc}]"


def reverse_geocode_coords(lat: float, lon: float) -> Dict[str, str]:
    """Tarayıcı GPS koordinatından (enlem, boylam) şehir ve ilçe adını bulur (anahtarsız)."""
    url = (
        f"https://nominatim.openstreetmap.org/reverse?format=jsonv2"
        f"&lat={lat:.6f}&lon={lon:.6f}&accept-language=tr"
    )
    try:
        raw = _http_get_text(url, timeout=12)
        data = json.loads(raw)
        addr = data.get("address") or {}
        city = addr.get("province") or addr.get("city") or addr.get("state") or "İzmir"
        district = addr.get("town") or addr.get("county") or addr.get("suburb") or ""
        label = f"{district}, {city}".strip(", ")
        return {"city": city, "district": district, "label": label}
    except Exception:
        return {"city": "İzmir", "district": "", "label": "İzmir (Varsayılan)"}


# =============================================================================
# 6. GÜVENLİ ÖZ-GELİŞTİRME MOTORU (SANDBOX SELF-PATCHING)
# =============================================================================

ALLOWED_SELF_FILES = {
    "db.py",
    "rag_processor.py",
    "providers.py",
    "tools_sandbox.py",
    "google_tools.py",
    "google_auth.py",
    "google_apis_free.py",
    "agent_core.py",
    "main.py",
    "econ_templates.py",
    "voice_tts.py",
    "voice_stt.py",
    "faz5_routes.py",
    "pdf_engine.py",
    "self_code_bridge.py",
}


def read_own_code(filename: str) -> str:
    """Gökbörü'nün kendi app/ altındaki kaynak kodunu okumasını sağlar."""
    safe_name = Path(filename).name
    if safe_name not in ALLOWED_SELF_FILES:
        raise ValueError(f"İzin verilmeyen dosya: {safe_name}. İzinliler: {sorted(ALLOWED_SELF_FILES)}")
    target = APP_DIR / safe_name
    if not target.is_file():
        raise FileNotFoundError(f"Dosya bulunamadı: {safe_name}")
    return target.read_text(encoding="utf-8")


def test_and_apply_code_patch(
    filename: str,
    new_content: str,
    apply_if_valid: bool = False,
) -> Dict[str, Any]:
    """
    Önerilen kod değişikliğini önce geçici Sandbox ortamında kopyalar,
    sözdizimi ve birim testlerini çalıştırır. Testler %100 geçerse
    (ve apply_if_valid=True ise) eski sürümü backups/ altına yedekleyip canlıya uygular.
    """
    safe_name = Path(filename).name
    if safe_name not in ALLOWED_SELF_FILES:
        return {"ok": False, "stage": "validation", "message": f"İzin verilmeyen dosya: {safe_name}"}

    try:
        ast.parse(new_content)
    except SyntaxError as exc:
        return {
            "ok": False,
            "stage": "syntax",
            "message": f"Sözdizimi hatası (Satır {exc.lineno}): {exc.msg}",
        }

    with tempfile.TemporaryDirectory(prefix="gokboru_patch_") as tmpdir:
        sandbox_app = Path(tmpdir) / "app"
        shutil.copytree(APP_DIR, sandbox_app, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        patched_file = sandbox_app / safe_name
        patched_file.write_text(new_content, encoding="utf-8")

        try:
            proc = subprocess.run(
                [sys.executable, str(patched_file)],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=35,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "stage": "test_timeout", "message": "Sandbox testi zaman aşımına uğradı."}

        if proc.returncode != 0:
            return {
                "ok": False,
                "stage": "unit_tests",
                "message": "Birim testleri başarısız oldu; canlı sistem korundu.",
                "stderr": (proc.stderr or "")[:2000],
            }

        backup_path = ""
        if apply_if_valid:
            BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(TR_TZ).strftime("%Y%m%d_%H%M%S")
            b_file = BACKUPS_DIR / f"{safe_name}.{ts}.bak"
            shutil.copy2(APP_DIR / safe_name, b_file)
            (APP_DIR / safe_name).write_text(new_content, encoding="utf-8")
            backup_path = str(b_file)

        return {
            "ok": True,
            "applied": apply_if_valid,
            "backup_path": backup_path,
            "test_output": (proc.stdout or "").strip()[:1000],
        }


# =============================================================================
# DAHİLİ BİRİM TESTLERİ
# =============================================================================

def _run_self_tests() -> None:
    # 1. Python hesap + grafik motoru testi
    py_res = run_python_sandbox(
        """
import numpy as np
import matplotlib.pyplot as plt
x = np.linspace(0, 10, 50)
y = 2 * x + 3
print(f"Ortalama={np.mean(y):.2f}")
plt.figure(figsize=(5, 3))
plt.plot(x, y, color="#e5c158")
plt.title("Test Grafigi")
"""
    )
    assert py_res["ok"] and "Ortalama=13.00" in py_res["stdout"], f"Python motoru hatası: {py_res}"
    assert len(py_res["plots"]) == 1, "Grafik PNG üretilemedi!"
    # Test grafiğini temizle
    created_png = BASE_DIR / py_res["plots"][0].lstrip("/")
    if created_png.is_file():
        created_png.unlink()

    # 2. Güvenlik AST filtresi testi
    bad_res = run_python_sandbox("import subprocess; subprocess.run(['ls'])")
    assert not bad_res["ok"] and "Güvenlik kısıtı" in bad_res["stderr"]

    # 3. Kendi kodunu okuma + Sandbox doğrulama testi
    own_src = read_own_code("db.py")
    assert "DatabaseManager" in own_src
    broken_patch = test_and_apply_code_patch("db.py", "def broken(:\n pass", apply_if_valid=True)
    assert not broken_patch["ok"] and broken_patch["stage"] == "syntax"

    # 4. OpenAlex akademik arama canlı testi (internet varsa)
    acad_txt, acad_srcs = search_academic_papers("neurofinance prospect theory", max_results=2)
    print(f"OpenAlex Canlı Sonuç Sayısı: {len(acad_srcs)}")

    print("TÜM BÖLÜM v2.0-ADIM 2 (tools_sandbox.py) TESTLERİ BAŞARIYLA GEÇTİ (4/4)!")


def _select_evds_series(query: str) -> List[Tuple[str, str]]:
    """Sorguda geçen tüm ilgili TCMB EVDS serilerini (en fazla 3) seçer."""
    low = (query or "").lower()
    selected: List[Tuple[str, str]] = []
    if any(k in low for k in ("faiz", "politika faizi", "hafta repo", "aofm")):
        selected.append(("TP.APIFON4", "TCMB Politika Faizi / AOFM"))
    if any(k in low for k in ("enflasyon", "tüfe", "tufe", "fiyat endeks")):
        selected.append(("TP.FG.J0", "TÜFE Genel Endeksi (2003=100)"))
    if any(k in low for k in ("dolar", "usd", "kur", "döviz", "doviz")):
        selected.append(("TP.DK.USD.A.YTL", "TCMB USD/TRY Alış Kuru"))
    if any(k in low for k in ("euro", "eur")):
        selected.append(("TP.DK.EUR.A.YTL", "TCMB EUR/TRY Alış Kuru"))
    if not selected:
        selected.append(("TP.FG.J0", "TÜFE Genel Endeksi (2003=100)"))
    return selected[:3]


def fetch_evds_live(query: str, timeout_s: float = 8.0) -> Tuple[str, List[Dict[str, str]], Dict[str, Any]]:
    """TCMB EVDS 3 / EVDS 2 çoklu seri çekici (DD-MM-YYYY, path-segment, key başlığı).

    Sorguda hem politika faizi hem TÜFE/kur istenirse tüm ilgili serileri çeker;
    veri çekilemezse asla tahmini rakam uydurmaz ve PRIMARY_FAIL döndürür.
    """
    import json as _json
    import urllib.error as _uerr
    import urllib.request as _ureq
    from datetime import datetime as _dt, timedelta as _td

    series_targets = _select_evds_series(query)
    primary_code, primary_label = series_targets[0]

    try:
        from app.providers import load_all_env_keys
    except ImportError:
        from providers import load_all_env_keys  # type: ignore
    keys = load_all_env_keys()
    env_key = (keys.get("TCMB_EVDS_API_KEY") or keys.get("EVDS_API_KEY") or "").strip()

    now = _dt.now()
    start_s = (now - _td(days=430)).strftime("%d-%m-%Y")
    end_s = now.strftime("%d-%m-%Y")
    meta: Dict[str, Any] = {
        "series": primary_code,
        "series_list": [c for c, _ in series_targets],
        "label": primary_label,
        "http_status": 0,
        "ok": False,
        "primary_fail": True,
        "error": "",
    }
    if not env_key:
        meta["error"] = "EVDS_API_KEY / TCMB_EVDS_API_KEY tanımlı değil"
        txt = (
            f"=== TCMB EVDS CANLI VERİ SONUCU (PRIMARY_FAIL) ===\n"
            f"Seri: {primary_code} ({primary_label}) | Durum: {meta['error']}.\n"
            "KURAL: Canlı EVDS verisi alınamadığı için tahmini enflasyon/faiz/kur rakamı ASLA uydurma; "
            "kullanıcıya TCMB EVDS erişim hatasını dürüstçe bildir."
        )
        return txt, [], meta

    blocks: List[str] = []
    srcs: List[Dict[str, str]] = []
    errors: List[str] = []

    for series_code, series_label in series_targets:
        fetched = False
        last_err = ""
        for base in ("https://evds3.tcmb.gov.tr/igmevdsms-dis",):
            url = f"{base}/series={series_code}&startDate={start_s}&endDate={end_s}&type=json"
            req = _ureq.Request(
                url,
                headers={
                    "key": env_key,
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0 (compatible; GokboruAI/4.1)",
                },
            )
            try:
                with _ureq.urlopen(req, timeout=max(4.0, min(12.0, float(timeout_s)))) as r:
                    meta["http_status"] = r.status
                    raw = r.read().decode("utf-8", errors="replace").strip()
                    if not raw:
                        last_err = f"{base} boş yanıt döndü (HTTP {r.status})"
                        continue
                    data = _json.loads(raw)
                    items = [it for it in (data.get("items") or []) if isinstance(it, dict)]
                    col = series_code.replace(".", "_")
                    valid_items = [
                        it for it in items
                        if str(it.get(col, it.get(series_code, "")) or "").strip() not in ("", "None", "null")
                    ]
                    if valid_items:
                        tail = valid_items[-6:]
                        rows = [f"- {it.get('Tarih', '?')}: {it.get(col, it.get(series_code, '—'))}" for it in tail]
                        yoy_note = ""
                        if series_code == "TP.FG.J0" and len(valid_items) >= 13:
                            try:
                                v_now = float(str(valid_items[-1].get(col, valid_items[-1].get(series_code))).replace(",", "."))
                                v_prev = float(str(valid_items[-13].get(col, valid_items[-13].get(series_code))).replace(",", "."))
                                if v_prev > 0:
                                    yoy = ((v_now / v_prev) - 1.0) * 100.0
                                    yoy_note = f"\n- Hesaplanan Yıllık TÜFE Değişimi ({valid_items[-1].get('Tarih', '?')} vs {valid_items[-13].get('Tarih', '?')}): %{yoy:.2f}"
                            except Exception:
                                pass
                        blocks.append(
                            f"=== TCMB EVDS CANLI VERİ ({series_code} — {series_label}) ===\n"
                            f"Kaynak: {base} (HTTP {r.status}, {len(valid_items)} gözlem)\n"
                            + "\n".join(rows)
                            + yoy_note
                        )
                        srcs.append({"title": f"TCMB EVDS 3 ({series_code} — {series_label})", "url": "https://evds3.tcmb.gov.tr/"})
                        meta["endpoint"] = base
                        meta["count"] = int(meta.get("count", 0)) + len(valid_items)
                        fetched = True
                        break
                    last_err = f"{base} boş gözlem listesi döndü"
            except _uerr.HTTPError as he:
                meta["http_status"] = he.code
                last_err = f"{base} HTTP {he.code}"
            except Exception as exc:
                last_err = f"{base} {type(exc).__name__}"
        if not fetched:
            errors.append(f"{series_code}: {last_err or 'alınamadı'}")

    if blocks:
        meta["ok"] = True
        meta["primary_fail"] = False
        if errors:
            meta["partial_errors"] = errors
        txt = (
            "\n\n".join(blocks)
            + "\nKURAL: Yalnızca yukarıdaki gerçek TCMB EVDS gözlemlerini kullan; başka rakam uydurma."
        )
        return txt, srcs, meta

    meta["error"] = "; ".join(errors) or "EVDS verisi alınamadı"
    txt = (
        f"=== TCMB EVDS CANLI VERİ SONUCU (PRIMARY_FAIL) ===\n"
        f"Seri: {primary_code} ({primary_label}) | Hata: {meta['error']}.\n"
        "KURAL: Canlı EVDS verisi alınamadığı için tahmini enflasyon/faiz/kur rakamı ASLA uydurma; "
        "kullanıcıya bu teknik hatayı (PRIMARY_FAIL) dürüstçe bildir."
    )
    return txt, [], meta


def _select_fred_series(query: str) -> List[Tuple[str, str]]:
    """Sorguda geçen ABD makroekonomik göstergeleri için FRED seri kodlarını seçer."""
    low = (query or "").lower()
    selected: List[Tuple[str, str]] = []
    if any(k in low for k in ("faiz", "fed", "politika faizi", "federal funds", "fedfunds", "fomc")):
        selected.append(("FEDFUNDS", "ABD Effective Federal Funds Rate (%)"))
    if any(k in low for k in ("enflasyon", "tüfe", "tufe", "cpi")):
        selected.append(("CPIAUCSL", "ABD Tüketici Fiyat Endeksi (CPI-U)"))
    if any(k in low for k in ("işsizlik", "issizlik", "unemployment", "unrate")):
        selected.append(("UNRATE", "ABD İşsizlik Oranı (%)"))
    if any(k in low for k in ("tahvil", "10 yıllık", "10 yillik", "treasury", "dgs10")):
        selected.append(("DGS10", "ABD 10 Yıllık Hazine Tahvili Faizi (%)"))
    if any(k in low for k in ("gsyh", "gdp", "büyüme", "buyume")):
        selected.append(("GDP", "ABD Nominal GSYH (Milyar USD)"))
    if not selected:
        selected.append(("FEDFUNDS", "ABD Effective Federal Funds Rate (%)"))
    return selected[:3]


def fetch_fred_live(query: str, timeout_s: float = 8.0) -> Tuple[str, List[Dict[str, str]], Dict[str, Any]]:
    """St. Louis Fed (FRED) resmi API üzerinden canlı ABD makro veri çekici.

    API anahtarını asla log, hata veya kaynak URL'sine sızdırmaz;
    veri çekilemezse PRIMARY_FAIL döndürür ve tahmini sayı uydurmayı yasaklar.
    """
    import json as _json
    import urllib.error as _uerr
    import urllib.parse as _uparse
    import urllib.request as _ureq

    series_targets = _select_fred_series(query)
    primary_code, primary_label = series_targets[0]

    try:
        from app.providers import load_all_env_keys
    except ImportError:
        from providers import load_all_env_keys  # type: ignore
    keys = load_all_env_keys()
    env_key = (keys.get("FRED_API_KEY") or "").strip()

    meta: Dict[str, Any] = {
        "series": primary_code,
        "series_list": [c for c, _ in series_targets],
        "label": primary_label,
        "http_status": 0,
        "ok": False,
        "primary_fail": True,
        "error": "",
    }
    if not env_key:
        meta["error"] = "FRED_API_KEY tanımlı değil"
        txt = (
            f"=== FRED CANLI VERİ SONUCU (PRIMARY_FAIL) ===\n"
            f"Seri: {primary_code} ({primary_label}) | Durum: {meta['error']}.\n"
            "KURAL: Canlı FRED verisi alınamadığı için ABD faiz/enflasyon/GSYH rakamı ASLA uydurma."
        )
        return txt, [], meta

    blocks: List[str] = []
    srcs: List[Dict[str, str]] = []
    errors: List[str] = []

    for series_code, series_label in series_targets:
        qs = _uparse.urlencode({
            "series_id": series_code,
            "api_key": env_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 13 if series_code == "CPIAUCSL" else 6,
        })
        url = f"https://api.stlouisfed.org/fred/series/observations?{qs}"
        req = _ureq.Request(url, headers={"User-Agent": "gokboru-fred/1.0"})
        try:
            with _ureq.urlopen(req, timeout=max(3.0, min(8.0, float(timeout_s)))) as r:
                meta["http_status"] = r.status
                raw = r.read().decode("utf-8", errors="replace").strip()
                data = _json.loads(raw)
                obs = [
                    o for o in (data.get("observations") or [])
                    if isinstance(o, dict) and str(o.get("value", "")).strip() not in ("", ".")
                ]
                if obs:
                    tail = list(reversed(obs[:6]))
                    rows = [f"- {o.get('date', '?')}: {o.get('value', '—')}" for o in tail]
                    yoy_note = ""
                    if series_code == "CPIAUCSL" and len(obs) >= 13:
                        try:
                            v_now = float(obs[0]["value"])
                            v_prev = float(obs[12]["value"])
                            if v_prev > 0:
                                yoy = ((v_now / v_prev) - 1.0) * 100.0
                                yoy_note = f"\n- Hesaplanan ABD Yıllık CPI Enflasyonu ({obs[0].get('date')} vs {obs[12].get('date')}): %{yoy:.2f}"
                        except Exception:
                            pass
                    blocks.append(
                        f"=== FRED CANLI VERİ ({series_code} — {series_label}) ===\n"
                        f"Kaynak: St. Louis Fed FRED (HTTP {r.status}, {len(obs)} gözlem)\n"
                        + "\n".join(rows)
                        + yoy_note
                    )
                    srcs.append({"title": f"FRED ({series_code} — {series_label})", "url": f"https://fred.stlouisfed.org/series/{series_code}"})
                    meta["count"] = int(meta.get("count", 0)) + len(obs)
                else:
                    errors.append(f"{series_code}: boş gözlem listesi")
        except _uerr.HTTPError as he:
            meta["http_status"] = he.code
            errors.append(f"{series_code}: HTTP {he.code}")
        except Exception as exc:
            errors.append(f"{series_code}: {type(exc).__name__}")

    if blocks:
        meta["ok"] = True
        meta["primary_fail"] = False
        txt = (
            "\n\n".join(blocks)
            + "\nKURAL: Yalnızca yukarıdaki gerçek FRED gözlemlerini kullan; başka rakam uydurma."
        )
        return txt, srcs, meta

    meta["error"] = "; ".join(errors) or "FRED verisi alınamadı"
    txt = (
        f"=== FRED CANLI VERİ SONUCU (PRIMARY_FAIL) ===\n"
        f"Seri: {primary_code} ({primary_label}) | Hata: {meta['error']}.\n"
        "KURAL: Canlı FRED verisi alınamadığı için tahmini ABD verisi ASLA uydurma."
    )
    return txt, [], meta


if __name__ == "__main__":
    _run_self_tests()
