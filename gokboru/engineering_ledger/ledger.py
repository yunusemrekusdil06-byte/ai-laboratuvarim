"""
GÖKBÖRÜ AI — Mühendislik Veri Defteri (Learning Ledger)
Dosya: gokboru/engineering_ledger/ledger.py

Her fazda yapılan işi, kullanıcı geri bildirimlerini, yakalanan kök hataları ve
Gökbörü'nün kendi kod incelemelerini yapısal JSONL veri seti (events.jsonl) olarak
kaydeder ve her güncellemede tek sayfalık LESSONS_SUMMARY.md özetini yeniler.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

TR_TZ = timezone(timedelta(hours=3))
LEDGER_DIR = Path(__file__).resolve().parent
EVENTS_FILE = LEDGER_DIR / "events.jsonl"
SUMMARY_FILE = LEDGER_DIR / "LESSONS_SUMMARY.md"


def _now_iso() -> str:
    return datetime.now(TR_TZ).isoformat(timespec="seconds")


def load_events() -> List[Dict[str, Any]]:
    if not EVENTS_FILE.is_file():
        return []
    events: List[Dict[str, Any]] = []
    for line in EVENTS_FILE.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue
    return events


def append_event(
    *,
    event_id: str,
    phase: str,
    event_type: str,
    source: str,
    issue: str,
    root_cause: str,
    resolution: str,
    permanent_rule: str,
    metrics: Dict[str, Any] | None = None,
) -> bool:
    """
    Aynı `event_id` zaten kayıtlıysa mükerrer yazmaz.
    Yeni kayıt eklerse `LESSONS_SUMMARY.md` özetini de otomatik günceller.
    """
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    existing = load_events()
    if any(e.get("event_id") == event_id for e in existing):
        render_summary(existing)
        return False

    record = {
        "event_id": event_id,
        "ts": _now_iso(),
        "phase": phase,
        "type": event_type,
        "source": source,
        "issue": issue,
        "root_cause": root_cause,
        "resolution": resolution,
        "permanent_rule": permanent_rule,
        "metrics": metrics or {},
    }
    with EVENTS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    existing.append(record)
    render_summary(existing)
    return True


def render_summary(events: List[Dict[str, Any]] | None = None) -> Path:
    items = events if events is not None else load_events()
    lines = [
        "# GÖKBÖRÜ AI — Mühendislik Veri Defteri (Tek Sayfalık Yaşayan Özet)",
        "",
        f"**Son Güncelleme:** {_now_iso()} | **Toplam Kayıt:** {len(items)}",
        "",
        "> Her yeni faza ve her yeni projeye (ör. EconChess) başlarken bu sayfa okunur; aynı hatalar tekrarlanmaz.",
        "",
        "## 1. Kalıcı Mühendislik İlkeleri (Yaşanmış Hatalardan Damıtılan)",
        "",
    ]

    for idx, ev in enumerate(items, start=1):
        lines.append(f"{idx}. **[{ev.get('phase', '-')}]** {ev.get('permanent_rule', '')}")

    lines.extend(["", "## 2. Olay ve Hata Günlüğü", ""])
    lines.append("| ID | Faz | Kaynak | Sorun | Kök Neden | Çözüm |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for ev in items:
        def _esc(s: Any) -> str:
            return str(s or "").replace("|", "/").replace("\n", " ").strip()
        lines.append(
            f"| `{_esc(ev.get('event_id'))}` | {_esc(ev.get('phase'))} | {_esc(ev.get('source'))} | "
            f"{_esc(ev.get('issue'))} | {_esc(ev.get('root_cause'))} | {_esc(ev.get('resolution'))} |"
        )

    SUMMARY_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return SUMMARY_FILE


def seed_initial_history() -> int:
    """v1.0 - v4.2 arası yaşanmış gerçek kritik hataları ve Faz 1 çözümlerini deftere işler."""
    initial_records = [
        {
            "event_id": "HIST-001-REPLACE-PATCH-HELL",
            "phase": "v1-v4.2 (Öncesi)",
            "event_type": "mimari_hata",
            "source": "adli_rontgen",
            "issue": "10 adet tek-seferlik fix_*.py yama betiği birikti; .replace() yüzünden import sırası ve girinti kırıldı.",
            "root_cause": "Mevcut dosyaları bağımsız modüllere bölmek yerine string .replace() ile yamamak.",
            "resolution": "Faz 1'de 11 çöp dosya ve 4 backup klasörü silindi; sıfır .replace() anayasaya eklendi.",
            "permanent_rule": "Kod güncellemesinde .replace() yaması YASAK; yeni özellik bağımsız modül veya tam temiz dosya olarak yazılır.",
        },
        {
            "event_id": "HIST-002-ECONCHESS-MEMORY-LEAK",
            "phase": "Faz 1",
            "event_type": "halusinasyon_ve_sizinti",
            "source": "yunus_geri_bildirimi",
            "issue": "Gökbörü, gokboru_tum_kodlar.txt içinde EconChess (agents.py / çift ceza) kodu olduğunu iddia edip itiraza rağmen ısrar etti.",
            "root_cause": "_select_relevant_memories içinde minimum eşleşme eşiği olmaması + 45K dosya kesimi + otomatik hafıza yankı odası.",
            "resolution": "Çift katmanlı hafıza eleme (kelime eşiği + Gemini Decision 2), Belge-Hafıza duvarı, zehirli DB kayıtlarının arşivlenmesi.",
            "permanent_rule": "Yüklü belge varken alakasız geçmiş hafıza ve diğer projeler (EconChess/ÜRET-EM) asla bağlama enjekte edilemez.",
        },
        {
            "event_id": "HIST-003-HIDDEN-ASCII-CHART-RULE",
            "phase": "Faz 1",
            "event_type": "veritabani_kirlenmesi",
            "source": "adli_rontgen",
            "issue": "Grafik motoru bozuk ve ilkel metin/şekil çıktıları veriyordu.",
            "root_cause": "lessons_learned ID=9 kuralı her turda sabit genişlikli TEXT bloğu emrediyordu; önceki temizlik yanlış tablo adı (lessons) yüzünden çalışmamıştı.",
            "resolution": "lessons_learned tablosundan bozuk kural silindi, mükerrer kurallar temizlendi; Faz 4'te yeni Chart Studio kurulacak.",
            "permanent_rule": "Veritabanı temizliği ve migration her zaman gerçek şema adıyla doğrulanır ve blue_team_audit.py ile test edilir.",
        },
        {
            "event_id": "HIST-004-INDEX-TRIPLE-OVERRIDE",
            "phase": "Faz 3 (Planlandı)",
            "event_type": "frontend_cakismasi",
            "source": "adli_rontgen",
            "issue": "index.html içinde sendMessage() ve openChat() 3 kez, handleFileSelected() 2 kez üst üste tanımlanmış.",
            "root_cause": "v4.1 ve v4.2 yamalarının index.html sonuna <script> bloğu olarak üst üste eklenmesi.",
            "resolution": "blue_team_audit.py çakışmayı otomatik takip eder; Faz 3'te tek temiz harici JS modülüne taşınacak.",
            "permanent_rule": "Aynı fonksiyon tek projede asla iki kez tanımlanmaz; her faz sonunda blue_team_audit.py çakışma taraması yapılır.",
        },
        {
            "event_id": "HIST-005-DECISION-2-GATE",
            "phase": "Faz 1",
            "event_type": "mimari_yukseltme",
            "source": "canli_test",
            "issue": "Araç yönlendirme ve hafıza filtreleme genel sohbet modeline JSON promptu atarak yavaş ve kırılgan çalışıyordu.",
            "root_cause": "Karar alma (control-plane) ile metin üretimi (data-plane) ayrılmamıştı.",
            "resolution": "app/decision_gate.py eklendi; mevcut GEMINI_API_KEY ile gemini-decision-2 canlı 311ms HTTP 200 doğrulandı.",
            "permanent_rule": "Araç yönlendirme ve alaka eleme 0-output-token karar kapısı (gemini-decision-2) üzerinden yürütülür.",
            "metrics": {"live_latency_ms": 311, "output_tokens": 0},
        },
    ]
    added = 0
    for rec in initial_records:
        if append_event(**rec):
            added += 1
    return added


if __name__ == "__main__":
    cnt = seed_initial_history()
    print(f"Mühendislik Veri Defteri hazır: {EVENTS_FILE} (+{cnt} yeni kayıt) & {SUMMARY_FILE}")