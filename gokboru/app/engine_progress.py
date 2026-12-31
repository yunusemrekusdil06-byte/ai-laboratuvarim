"""Short, local summaries of observable stages. Never echo user or provider text."""
import re

# Match common Turkish stems; only curated display labels may leave this module.
_TOPICS = (
    ("ders programı", r"ders program|ders plan"),
    ("not ortalaması", r"not ortalama|\b(?:gno|agno|gpa)\b"),
    ("burs", r"\bburs"),
    ("yurt", r"\byurt(?:ta|tan|lar|um| ücreti|\b)"),
    ("bütçe", r"bütçe|harcama|gelir gider"),
    ("staj", r"\bstaj"),
    ("sınav", r"sınav|vize|final"),
    ("ders tekrarı", r"ders tekrarı|dersten kal|kaldığım ders"),
    ("geçme notu", r"geçme not|kaç almalı|kaç almam"),
    ("mezuniyet", r"mezuniyet|mezun ol"),
    ("yüksek lisans", r"yüksek lisans|lisansüstü"),
    ("kira", r"\bkira"),
    ("borç", r"\bborç|\bkredi kart"),
    ("iş ve okul dengesi", r"çalışırken oku|hem çalışıp hem oku|iş ve okul"),
    ("mikroiktisat", r"mikro ?iktisat|tüketici dengesi"),
    ("makroiktisat", r"makro ?iktisat|is[- ]lm"),
    ("iktisat", r"iktisat|iktisad"),
    ("enflasyon", r"enflasyon|tüfe"),
    ("faiz", r"faiz"),
    ("döviz", r"döviz|kur şoku"),
    ("işsizlik", r"işsizlik"),
    ("veri analizi", r"veri analiz|regresyon|ekonometri"),
    ("kod", r"\bpython\b|javascript|\bkod\b"),
    ("çalışma planı", r"çalışma plan|zaman yönet"),
    ("karar", r"kararsız|seçenek|hangisini|tercih"),
)


def progress_topic(message):
    text = message.replace("İ", "i").replace("I", "ı").lower()
    topics = [name for name, pattern in _TOPICS if re.search(pattern, text)]
    if "mikroiktisat" in topics or "makroiktisat" in topics:
        topics = [topic for topic in topics if topic != "iktisat"]
    return " ve ".join(topics[:2]) or "sorunuz"


def analysis_instruction(tier):
    return {
        "yalin": "Önce doğrudan sonucu ver. Gereken en kısa açıklamayla destekle. Koşullu çıkarımlarda öncülleri sağlayan bir karşı örnek olup olmadığını kontrol et. Kanıt yetersizse kesin hüküm verme.",
        "alaz": "Sonucu ve gerekçesini ver. İlgili varsayımları belirt, önemli bir alternatifi karşılaştır ve sayıları kontrol et.",
        "kun": ("Karmaşık soruda kullanıcının hedefini ve kısıtlarını ayır. Varsayımları açıkla. "
                "Uygun olduğunda alternatif senaryoları karşılaştır, hesapları ve birimleri kontrol et, "
                "en güçlü karşı örneği ve sonucun hangi koşulda değişeceğini tart. "
                "Kanıtı tahminden ayır. Somut, uygulanabilir bir öneriyle bitir. "
                "Veri yoksa uydurma. Basit soruyu gereksiz yere uzatma."),
    }[tier]
