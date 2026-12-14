"""
GÖKBÖRÜ AI v3.0 — Canlı Beta Telemetri, Sürtünme İzleyici ve Yönetici Gelişim Raporu Katmanı
Dosya: gokboru/app/telemetry_lab.py (Faz 3 — Part 2 / Eksiksiz Tam Sürüm)

Sorumluluklar:
1. 15-16+ beta kullanıcısının karşılaştığı API hataları, zaman aşımları, yavaş yanıtlar
   ve memnuniyetsizlik/sürtünme sinyallerini (durdurma, mesaj düzenleme, boş yanıt,
   sağlayıcı yedeğe düşme) özel sohbet içeriklerini ifşa etmeden kaydetmek.
2. Kullanıcıların tek tıkla gönderdiği 'Hata / Fikir Bildir' kayıtlarını kategorize etmek.
3. YALNIZCA yönetici (is_admin=True, varsayılan 'yunus') yetkisiyle erişilebilen
   yapısal istatistikler, model sağlık karnesi, tekrarlayan hata grupları, otomatik
   iyileştirme önerileri ve indirilebilir Markdown Gelişim Raporu üretmek.

Test Etme:
    python gokboru/app/telemetry_lab.py
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

try:
    from app.db import DEFAULT_PROFILE_ID, DatabaseManager
except ImportError:
    from db import DEFAULT_PROFILE_ID, DatabaseManager


TR_TZ = timezone(timedelta(hours=3))

SLOW_TURN_THRESHOLD_MS = 15_000

FRICTION_EVENT_TYPES = {
    "stream_aborted",
    "message_edited",
    "empty_reply",
    "provider_fallback",
    "upload_error",
}

CATEGORY_LABELS: Dict[str, str] = {
    "bug": "Hata (Bug)",
    "idea": "Yeni Fikir",
    "ux": "Arayüz / Kullanım (UX)",
    "quality": "Yanıt Kalitesi",
}


def _now_tr_str() -> str:
    return datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M (UTC+3)")


def ensure_admin(db: DatabaseManager, requester_profile_id: str) -> Dict[str, Any]:
    """
    Yönetici yetkisini sıkı şekilde doğrular.
    Yönetici olmayan (is_admin=False) beta kullanıcılarının sistem raporlarını görmesini engeller.
    """
    user = db.get_user(requester_profile_id)
    if not user:
        raise PermissionError(f"Tanımlı kullanıcı bulunamadı: {requester_profile_id}")
    if not user.get("is_admin"):
        raise PermissionError(
            "Bu telemetri ve gelişim raporuna yalnızca sistem yöneticisi erişebilir."
        )
    return user


# =============================================================================
# 1. SESSİZ TELEMETRİ VE SÜRTÜNME KAYIT YARDIMCILARI
# =============================================================================

def record_turn_metrics(
    db: DatabaseManager,
    profile_id: str,
    model_used: str = "",
    mode: str = "fast",
    latency_ms: int = 0,
    ok: bool = True,
    error_summary: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> int:
    """
    Her sohbet turu tamamlandığında veya hatayla kesildiğinde performans/hata metriğini kaydeder.
    Kullanıcının özel mesaj metnini kaydetmez; yalnızca teknik durum ve gecikme bilgisini tutar.
    """
    safe_latency = max(0, int(latency_ms))
    if not ok:
        event_type = "stream_error"
        severity = "error"
        summary = (error_summary or "Sohbet akışı hatayla kesildi.").strip()[:400]
    elif safe_latency >= SLOW_TURN_THRESHOLD_MS:
        event_type = "slow_turn"
        severity = "warn"
        summary = f"Yavaş yanıt ({safe_latency} ms) — {model_used or 'bilinmeyen model'}"
    else:
        event_type = "turn_ok"
        severity = "info"
        summary = f"Başarılı tur ({safe_latency} ms)"

    return db.log_telemetry_event(
        profile_id=profile_id,
        event_type=event_type,
        severity=severity,
        model_used=model_used or "",
        mode=mode or "fast",
        latency_ms=safe_latency,
        summary=summary,
        details=details or {},
    )


def record_friction_signal(
    db: DatabaseManager,
    profile_id: str,
    signal_type: str,
    summary: str = "",
    model_used: str = "",
    mode: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> int:
    """
    Kullanıcı memnuniyetsizliği veya teknik sürtünme sinyallerini kaydeder:
    - stream_aborted    : Kullanıcı yanıtı kare butonla yarıda kesti
    - message_edited    : Kullanıcı mesajını düzenleyip yeniden yanıt istedi
    - empty_reply       : Model boş yanıt döndürdü
    - provider_fallback : Ana API kotası/hatası yüzünden yedek sağlayıcıya düşüldü
    - upload_error      : Belge/dosya yükleme başarısız oldu
    """
    clean_type = signal_type.strip().lower()
    if clean_type not in FRICTION_EVENT_TYPES:
        clean_type = "friction_other"

    severity = "error" if clean_type in ("empty_reply", "upload_error") else "warn"
    return db.log_telemetry_event(
        profile_id=profile_id,
        event_type=clean_type,
        severity=severity,
        model_used=model_used,
        mode=mode,
        latency_ms=0,
        summary=(summary or f"Sürtünme sinyali: {clean_type}")[:400],
        details=details or {},
    )


def submit_user_feedback(
    db: DatabaseManager,
    profile_id: str,
    message: str,
    category: str = "bug",
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Beta kullanıcısının tek tıkla gönderdiği 'Hata / Fikir Bildir' kaydını işler."""
    fb_id = db.add_beta_feedback(
        profile_id=profile_id,
        message=message,
        category=category,
        context=context or {},
    )
    db.log_telemetry_event(
        profile_id=profile_id,
        event_type="user_feedback",
        severity="info",
        summary=f"Yeni geri bildirim ({category}): {message.strip()[:120]}",
        details={"feedback_id": fb_id, "category": category},
    )
    return {"id": fb_id, "profile_id": profile_id, "category": category, "status": "open"}


# =============================================================================
# 2. YÖNETİCİ ANALİZ MOTORU & OTOMATİK GELİŞİM ÖNERİLERİ
# =============================================================================

def _percentile(sorted_values: List[int], p: float) -> int:
    if not sorted_values:
        return 0
    idx = int(round(p * (len(sorted_values) - 1)))
    idx = max(0, min(len(sorted_values) - 1, idx))
    return int(sorted_values[idx])


def _generate_improvement_suggestions(
    error_rate_pct: float,
    model_stats: List[Dict[str, Any]],
    event_counts: Dict[str, int],
    open_feedback: List[Dict[str, Any]],
    p95_latency_ms: int,
) -> List[Dict[str, str]]:
    """Toplanan beta verisinden somut, öncelikli mühendislik aksiyon önerileri üretir."""
    suggestions: List[Dict[str, str]] = []

    if error_rate_pct >= 10.0:
        suggestions.append(
            {
                "priority": "kritik",
                "title": f"Yüksek Hata Oranı (%{error_rate_pct:.1f})",
                "action": "En çok hata veren sağlayıcıyı kontrol et; .env anahtar havuzuna (Key Pool) ek anahtar ekle veya zaman aşımı korumasını artır.",
            }
        )

    for ms in model_stats:
        if ms["total"] >= 3 and ms["error_rate_pct"] >= 25.0:
            suggestions.append(
                {
                    "priority": "yüksek",
                    "title": f"Kararsız Model: {ms['model']}",
                    "action": f"{ms['model']} modelinde %{ms['error_rate_pct']:.1f} hata oranı var. Yönlendirici önceliğini düşür veya yedek zincirini güncelle.",
                }
            )

    if event_counts.get("empty_reply", 0) >= 1:
        suggestions.append(
            {
                "priority": "kritik",
                "title": f"Boş Yanıt Tespit Edildi ({event_counts['empty_reply']} kez)",
                "action": "Gemini düşünme token bütçesi ile nihai yanıt bütçesini ayır ve akış kesintisinde otomatik yedek modele geç.",
            }
        )

    if event_counts.get("provider_fallback", 0) >= 3:
        suggestions.append(
            {
                "priority": "orta",
                "title": f"Sık Sağlayıcı Düşüşü ({event_counts['provider_fallback']} kez)",
                "action": "Ana ücretsiz API kotası 15-16 kullanıcıda dolmaya başlamış olabilir; ek ücretsiz anahtar rotasyonunu devreye al.",
            }
        )

    if p95_latency_ms >= SLOW_TURN_THRESHOLD_MS:
        suggestions.append(
            {
                "priority": "orta",
                "title": f"P95 Gecikmesi Yüksek ({p95_latency_ms} ms)",
                "action": "Hızlı soruların Gökbörü Yalın (Groq/Cerebras) hattına yönlendiğini doğrula ve uzun bağlamı sıkıştır.",
            }
        )

    if event_counts.get("stream_aborted", 0) + event_counts.get("message_edited", 0) >= 4:
        suggestions.append(
            {
                "priority": "orta",
                "title": "Kullanıcı Sürtünme Sinyali (Durdurma / Düzenleme)",
                "action": "Beta kullanıcıları yanıtları sıkça durduruyor veya soruyu düzeltiyor; sistem istemi netliğini ve ilk yanıt hızını gözden geçir.",
            }
        )

    bug_count = sum(1 for f in open_feedback if f.get("category") == "bug")
    if bug_count > 0:
        suggestions.append(
            {
                "priority": "yüksek",
                "title": f"{bug_count} Açık Kullanıcı Hata Bildirimi Bekliyor",
                "action": "Aşağıdaki açık geri bildirim listesini inceleyip ilgili fazdaki görevlere bağla.",
            }
        )

    if not suggestions:
        suggestions.append(
            {
                "priority": "düşük",
                "title": "Sistem Sağlıklı Görünüyor",
                "action": "Kritik arıza veya yüksek sürtünme tespit edilmedi; yeni beta kullanıcılarının saha verisi birikmeye devam ediyor.",
            }
        )

    return suggestions


def build_admin_report(
    db: DatabaseManager,
    requester_profile_id: str = DEFAULT_PROFILE_ID,
    event_limit: int = 300,
    feedback_limit: int = 100,
) -> Dict[str, Any]:
    """
    Yalnızca yönetici ('yunus') için 15-16+ kullanıcılık Canlı Beta Laboratuvarı
    performans, hata ve geri bildirim raporunu derler.
    """
    admin_user = ensure_admin(db, requester_profile_id)

    users = db.list_profiles()
    events = db.list_telemetry_events(limit=event_limit)
    all_feedback = db.list_beta_feedback(status=None, limit=feedback_limit)
    open_feedback = [f for f in all_feedback if f.get("status") == "open"]

    event_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    active_users_seen: set[str] = set()
    latencies: List[int] = []

    model_buckets: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "errors": 0, "latencies": []}
    )
    recurring_issues: Counter[str] = Counter()

    turn_total = 0
    turn_errors = 0

    for ev in events:
        etype = str(ev.get("event_type") or "unknown")
        sev = str(ev.get("severity") or "info")
        pid = str(ev.get("profile_id") or "")
        model = str(ev.get("model_used") or "").strip()
        lat = int(ev.get("latency_ms") or 0)
        summary = str(ev.get("summary") or "").strip()

        event_counts[etype] += 1
        severity_counts[sev] += 1
        if pid:
            active_users_seen.add(pid)
        if lat > 0:
            latencies.append(lat)

        if etype in ("turn_ok", "slow_turn", "stream_error"):
            turn_total += 1
            if etype == "stream_error":
                turn_errors += 1

        if model:
            b = model_buckets[model]
            b["total"] += 1
            if sev == "error":
                b["errors"] += 1
            if lat > 0:
                b["latencies"].append(lat)

        if sev in ("error", "warn"):
            issue_key = f"[{etype}] {summary[:90]}"
            recurring_issues[issue_key] += 1

    latencies.sort()
    avg_latency_ms = int(round(sum(latencies) / len(latencies))) if latencies else 0
    p95_latency_ms = _percentile(latencies, 0.95)
    error_rate_pct = round((turn_errors / turn_total) * 100.0, 2) if turn_total else 0.0

    model_stats: List[Dict[str, Any]] = []
    for model_name, b in sorted(model_buckets.items(), key=lambda kv: -kv[1]["total"]):
        m_lats = b["latencies"]
        m_avg = int(round(sum(m_lats) / len(m_lats))) if m_lats else 0
        m_err_rate = round((b["errors"] / b["total"]) * 100.0, 2) if b["total"] else 0.0
        model_stats.append(
            {
                "model": model_name,
                "total": b["total"],
                "errors": b["errors"],
                "error_rate_pct": m_err_rate,
                "avg_latency_ms": m_avg,
            }
        )

    top_issues = [
        {"issue": issue_text, "count": cnt}
        for issue_text, cnt in recurring_issues.most_common(10)
    ]

    suggestions = _generate_improvement_suggestions(
        error_rate_pct=error_rate_pct,
        model_stats=model_stats,
        event_counts=dict(event_counts),
        open_feedback=open_feedback,
        p95_latency_ms=p95_latency_ms,
    )

    report = {
        "generated_at": _now_tr_str(),
        "generated_for": admin_user["name"],
        "overview": {
            "registered_users": len(users),
            "pin_protected_users": sum(1 for u in users if u.get("has_pin")),
            "active_users_in_window": len(active_users_seen),
            "total_events": len(events),
            "total_turns": turn_total,
            "error_turns": turn_errors,
            "error_rate_pct": error_rate_pct,
            "avg_latency_ms": avg_latency_ms,
            "p95_latency_ms": p95_latency_ms,
            "open_feedback_count": len(open_feedback),
            "total_feedback_count": len(all_feedback),
        },
        "severity_counts": dict(severity_counts),
        "event_counts": dict(event_counts),
        "model_stats": model_stats,
        "top_issues": top_issues,
        "suggestions": suggestions,
        "open_feedback": open_feedback[:30],
        "recent_errors": [e for e in events if e.get("severity") == "error"][:20],
    }
    return report


def render_markdown_report(report: Dict[str, Any]) -> str:
    """Yönetici beta raporunu okunabilir ve indirilebilir Markdown metnine dönüştürür."""
    ov = report.get("overview") or {}
    lines: List[str] = [
        "# GÖKBÖRÜ AI v3.0 — Canlı Beta Telemetri ve Gelişim Raporu",
        f"**Rapor Tarihi:** {report.get('generated_at', '')}  ",
        f"**Hazırlanan Yönetici:** {report.get('generated_for', 'Yunus Emre Kuşdil')}",
        "",
        "## 1. Genel Sağlık Özeti",
        f"- **Kayıtlı Kullanıcı Sayısı:** {ov.get('registered_users', 0)} (PIN Korumalı: {ov.get('pin_protected_users', 0)})",
        f"- **Son Penceredeki Aktif Kullanıcı:** {ov.get('active_users_in_window', 0)}",
        f"- **Toplam Sohbet Turu:** {ov.get('total_turns', 0)} | **Hatalı Tur:** {ov.get('error_turns', 0)} (**%{ov.get('error_rate_pct', 0.0)}**)",
        f"- **Ortalama Yanıt Süresi:** {ov.get('avg_latency_ms', 0)} ms | **P95 Gecikme:** {ov.get('p95_latency_ms', 0)} ms",
        f"- **Açık Beta Geri Bildirimleri:** {ov.get('open_feedback_count', 0)} / {ov.get('total_feedback_count', 0)}",
        "",
        "## 2. Öncelikli İyileştirme Önerileri",
    ]

    for s in report.get("suggestions") or []:
        lines.append(f"- **[{s['priority'].upper()}] {s['title']}:** {s['action']}")

    lines.extend(["", "## 3. Model Performans Karnesi"])
    model_stats = report.get("model_stats") or []
    if model_stats:
        lines.append("| Model | Toplam | Hata | Hata Oranı | Ort. Süre |")
        lines.append("| :--- | :---: | :---: | :---: | :---: |")
        for m in model_stats:
            lines.append(
                f"| `{m['model']}` | {m['total']} | {m['errors']} | %{m['error_rate_pct']} | {m['avg_latency_ms']} ms |"
            )
    else:
        lines.append("_Henüz model performans kaydı birikmedi._")

    lines.extend(["", "## 4. En Sık Tekrarlanan Hata ve Uyarılar"])
    top_issues = report.get("top_issues") or []
    if top_issues:
        for item in top_issues:
            lines.append(f"- **{item['count']}x** — {item['issue']}")
    else:
        lines.append("_Tekrarlanan hata veya uyarı yok._")

    lines.extend(["", "## 5. Açık Beta Kullanıcı Geri Bildirimleri"])
    open_fb = report.get("open_feedback") or []
    if open_fb:
        for fb in open_fb:
            cat_label = CATEGORY_LABELS.get(str(fb.get("category", "")), str(fb.get("category", "")))
            lines.append(
                f"- **#{fb['id']} [{cat_label}]** (`{fb['profile_id']}`, {fb['created_at']}): {fb['message']}"
            )
    else:
        lines.append("_Açık geri bildirim bulunmuyor._")

    return "\n".join(lines) + "\n"


# =============================================================================
# DAHİLİ BİRİM TESTLERİ (FAZ 3 — PART 2 KABUL TESTİ)
# =============================================================================

def _run_self_tests() -> None:
    db = DatabaseManager(":memory:")
    try:
        # 1. Beta kullanıcısı oluştur ve telemetri/sürtünme/geri bildirim kaydet
        db.create_user(name="Mehmet Kaya", role="İİBF Beta Testçisi", pin="4321")

        record_turn_metrics(
            db, profile_id="mehmet_kaya", model_used="groq/openai/gpt-oss-120b",
            mode="fast", latency_ms=850, ok=True,
        )
        record_turn_metrics(
            db, profile_id="mehmet_kaya", model_used="gemini/gemini-4-hydrogen",
            mode="deep", latency_ms=17200, ok=True,
        )
        record_turn_metrics(
            db, profile_id="samet", model_used="gemini/gemini-4-hydrogen",
            mode="deep", latency_ms=3400, ok=False, error_summary="HTTP 429 Kota Aşımı",
        )
        record_friction_signal(
            db, profile_id="mehmet_kaya", signal_type="empty_reply",
            summary="IMF PDF sonrası boş yanıt", model_used="gemini/gemini-4-hydrogen",
        )
        fb = submit_user_feedback(
            db, profile_id="mehmet_kaya",
            message="Telefon ekranında alıntı balonu klavyenin altında kalıyor.",
            category="bug",
            context={"device": "mobile"},
        )
        assert fb["id"] > 0 and fb["status"] == "open"

        # 2. Yetki Koruması: Beta kullanıcısı veya Samet yönetici raporunu GÖREMEMELİ
        denied = False
        try:
            build_admin_report(db, requester_profile_id="mehmet_kaya")
        except PermissionError:
            denied = True
        assert denied is True, "KRİTİK GÜVENLİK AÇIĞI: Yönetici olmayan kullanıcı raporu açabildi!"

        # 3. Yönetici ('yunus') raporu tam ve doğru istatistiklerle almalı
        report = build_admin_report(db, requester_profile_id="yunus")
        ov = report["overview"]
        assert ov["registered_users"] == 3
        assert ov["pin_protected_users"] == 1
        assert ov["total_turns"] == 3
        assert ov["error_turns"] == 1
        assert ov["open_feedback_count"] == 1
        assert ov["p95_latency_ms"] >= 15000
        assert len(report["model_stats"]) == 2
        assert any("Boş Yanıt" in s["title"] for s in report["suggestions"])

        # 4. İndirilebilir Markdown Raporu doğrulaması
        md = render_markdown_report(report)
        assert "GÖKBÖRÜ AI v3.0 — Canlı Beta Telemetri ve Gelişim Raporu" in md
        assert "Mehmet" not in md or "mehmet_kaya" in md
        assert "HTTP 429 Kota Aşımı" in md
        assert "Telefon ekranında alıntı balonu" in md

        print("FAZ 3 — PART 2 (telemetry_lab.py — CANLI BETA TELEMETRİ & YÖNETİCİ RAPORU) TÜM TESTLER GEÇTİ (4/4)!")
    finally:
        db.close()


if __name__ == "__main__":
    _run_self_tests()