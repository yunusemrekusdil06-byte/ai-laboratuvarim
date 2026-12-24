"""
GÖKBÖRÜ AI — Bölüm 2: Belge Yükleme, Sonsuz Döngüsüz Parçalama ve RAG Arama Motoru
Dosya: app/rag_processor.py

Sorumluluklar:
1. PDF (sayfa bazlı) ve metin/kod dosyalarını (.py, .txt, .md, .json vb.) okuma
2. Matematiksel olarak sonsuz döngü korumalı, örtüşmeli (overlap) metin ve kod parçalama
3. Türkçe karakter (İ/I) ve soru numarası ("9. sorudaki", "Soru 12", "19)") uyumlu puanlama
4. "Özetle / genel bakış" isteklerinde belgenin başı, ortası ve sonundan dengeli örnekleme

Çalıştırma ve Kendi Kendini Test Etme:
    python gokboru/app/rag_processor.py
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


CODE_EXTENSIONS = {".py", ".js", ".ts", ".html", ".css", ".json", ".sql", ".sh", ".yaml", ".yml"}
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log"}

# Türkçe arama puanlamasında gürültü yaratacak yaygın dolgu kelimeleri
TURKISH_STOPWORDS: Set[str] = {
    "acaba", "ama", "ancak", "aslında", "az", "bana", "bazı", "belki", "ben", "beni",
    "benim", "bir", "birçok", "biri", "birkaç", "biz", "bize", "bu", "bunu", "bunun",
    "çok", "çünkü", "da", "daha", "de", "değil", "diğer", "diye", "eğer", "en", "gibi",
    "hangi", "hatta", "hem", "hep", "hepsi", "her", "hiç", "için", "ile", "ise", "işte",
    "kadar", "karşı", "kendi", "ki", "kim", "mı", "mi", "mu", "mü", "nasıl", "ne",
    "neden", "nedir", "nerede", "niçin", "niye", "o", "olan", "olarak", "oldu", "olur",
    "ona", "onu", "örneğin", "peki", "sadece", "sana", "sen", "seni", "senin", "siz",
    "şu", "şunu", "tüm", "ve", "veya", "ya", "yani", "yine", "yok", "zaten",
    "çöz", "anlat", "açıkla", "ver", "yaz", "bak", "göster", "misin", "mısın",
}

SUMMARY_HINTS: Tuple[str, ...] = (
    "özet", "ozet", "genel bakış", "genel olarak", "ana fikir",
    "tamamı", "tamamını", "ne anlatıyor", "kaç soru", "içindekiler", "konular neler",
)

# "9. sorudaki", "Soru 12'yi", "19) soru", "3. madde" gibi kalıpları yakalar
_Q_NUM_AFTER_LABEL = re.compile(
    r"\b(?:soru|madde|örnek|ornek|problem|bölüm|bolum)\s*[:#-]?\s*(\d{1,3})\b"
)
_Q_NUM_BEFORE_LABEL = re.compile(
    r"(?<!\d)(\d{1,3})\s*(?:\.\s*|\)\s*|'?(?:inci|ıncı|uncu|üncü)\s+)?(?:soru|madde|örnek|ornek|problem)"
)


def turkish_lower(text: str) -> str:
    """Türkçe büyük İ/I dönüşümünü doğru yapan küçük harf çevirici."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def tokenize_turkish(text: str) -> List[str]:
    """Metni Türkçe uyumlu kelimelere böler ve dolgu kelimelerini temizler."""
    lowered = turkish_lower(text)
    raw_tokens = re.findall(r"[a-zçğıöşü0-9_]+", lowered)
    return [tok for tok in raw_tokens if len(tok) >= 2 and tok not in TURKISH_STOPWORDS]


def extract_question_numbers(query: str) -> List[int]:
    """Kullanıcı mesajında geçen soru/madde numaralarını sırayla çıkarır."""
    q_norm = turkish_lower(query)
    found: List[int] = []
    for pattern in (_Q_NUM_AFTER_LABEL, _Q_NUM_BEFORE_LABEL):
        for match in pattern.finditer(q_norm):
            num = int(match.group(1))
            if num not in found:
                found.append(num)
    return found


def is_summary_query(query: str) -> bool:
    """Kullanıcının belgenin tamamına dair özet/genel bakış isteyip istemediğini kontrol eder."""
    q_norm = turkish_lower(query)
    return any(hint in q_norm for hint in SUMMARY_HINTS)


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 200) -> List[str]:
    """
    Metni anlam bütünlüğünü koruyarak örtüşmeli parçalara böler.
    Garanti: Her döngüde başlangıç indeksi kesin olarak artar; sonsuz döngü imkânsızdır.
    """
    clean = re.sub(r"\r\n?", "\n", text or "").strip()
    if not clean:
        return []

    safe_max = max(100, int(max_chars))
    safe_overlap = max(0, min(int(overlap), safe_max // 2))

    n = len(clean)
    if n <= safe_max:
        return [clean]

    chunks: List[str] = []
    start = 0
    while start < n:
        end = min(start + safe_max, n)

        if end < n:
            # Parçayı kelime/cümle ortasından kesmemek için doğal sınır ara
            search_floor = start + int(safe_max * 0.6)
            split_pos = -1
            for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
                pos = clean.rfind(sep, search_floor, end)
                if pos != -1:
                    split_pos = pos + len(sep)
                    break
            if split_pos > start:
                end = split_pos

        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= n:
            break

        # Matematiksel ilerleme garantisi
        start = max(start + 1, end - safe_overlap)

    return chunks


def chunk_code_lines(
    code_text: str,
    max_chars: int = 1400,
    overlap_lines: int = 4,
) -> List[Tuple[str, str]]:
    """Kod dosyalarını satır numaralarını koruyarak ('Satır 1-42', kod) biçiminde parçalar."""
    clean = re.sub(r"\r\n?", "\n", code_text or "").strip("\n")
    if not clean.strip():
        return []

    lines = clean.split("\n")
    total = len(lines)
    safe_max = max(200, int(max_chars))
    safe_overlap = max(0, min(int(overlap_lines), 15))

    result: List[Tuple[str, str]] = []
    i = 0
    while i < total:
        buf: List[str] = []
        char_count = 0
        j = i

        while j < total:
            line = lines[j]
            added_len = len(line) + 1
            if buf and (char_count + added_len) > safe_max:
                break
            buf.append(line)
            char_count += added_len
            j += 1

        label = f"Satır {i + 1}-{j}"
        result.append((label, "\n".join(buf)))

        if j >= total:
            break

        next_i = max(i + 1, j - safe_overlap)
        i = next_i

    return result


def extract_pdf_pages(file_bytes: bytes) -> List[Tuple[str, str]]:
    """
    PDF ikili verisinden sayfa bazlı ('Sayfa 1', metin) listesi çıkarır.
    Önce PyMuPDF (fitz), yoksa pypdf kullanır.
    Bozuk, boş veya parola korumalı PDF'lerde anlaşılır Türkçe RuntimeError üretir.
    """
    if not file_bytes or len(file_bytes) < 8 or not file_bytes.lstrip()[:5].startswith(b"%PDF"):
        raise RuntimeError("Geçersiz veya bozuk PDF dosyası: geçerli PDF başlığı bulunamadı.")

    try:
        import fitz  # type: ignore

        pages: List[Tuple[str, str]] = []
        try:
            with fitz.open(stream=file_bytes, filetype="pdf") as doc:
                if getattr(doc, "needs_pass", False):
                    raise RuntimeError("PDF dosyası parola korumalı olduğu için okunamıyor.")
                if len(doc) == 0:
                    raise RuntimeError("PDF dosyası boş (0 sayfa).")
                for idx, page in enumerate(doc, start=1):
                    page_text = (page.get_text("text") or "").strip()
                    if page_text:
                        pages.append((f"Sayfa {idx}", page_text))
        except Exception as exc:
            msg = str(exc)
            if "parola korumalı" in msg or "boş (0 sayfa)" in msg:
                raise
            raise RuntimeError(f"Bozuk veya okunamayan PDF dosyası: {msg}") from exc
        return pages
    except ImportError:
        pass

    try:
        from io import BytesIO
        from pypdf import PdfReader  # type: ignore

        try:
            reader = PdfReader(BytesIO(file_bytes))
            if getattr(reader, "is_encrypted", False):
                raise RuntimeError("PDF dosyası parola korumalı olduğu için okunamıyor.")
            if len(reader.pages) == 0:
                raise RuntimeError("PDF dosyası boş (0 sayfa).")
            pages = []
            for idx, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    pages.append((f"Sayfa {idx}", page_text))
            return pages
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Bozuk veya okunamayan PDF dosyası: {exc}") from exc
    except ImportError as exc:
        raise RuntimeError(
            "PDF okumak için 'pymupdf' veya 'pypdf' kütüphanesi kurulu olmalıdır."
        ) from exc


def process_uploaded_file(
    filename: str,
    file_bytes: bytes,
    max_chars: int = 1200,
    overlap: int = 200,
) -> Tuple[str, str, List[Tuple[str, str]]]:
    """
    Yüklenen herhangi bir PDF, kod veya metin dosyasını işler.
    Dönüş: (file_type, full_text, [(location_label, chunk_content), ...])
    """
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        pages = extract_pdf_pages(file_bytes)
        if not pages:
            raise ValueError("PDF içinden okunabilir metin çıkarılamadı (taranmış görsel olabilir).")
        chunks: List[Tuple[str, str]] = []
        full_parts: List[str] = []
        for page_label, page_text in pages:
            full_parts.append(f"[{page_label}]\n{page_text}")
            sub_chunks = chunk_text(page_text, max_chars=max_chars, overlap=overlap)
            for part_idx, sub in enumerate(sub_chunks, start=1):
                label = page_label if len(sub_chunks) == 1 else f"{page_label} (Parça {part_idx})"
                chunks.append((label, sub))
        return "pdf", "\n\n".join(full_parts), chunks

    # Kod veya düz metin dosyası
    if not file_bytes:
        raise ValueError("Yüklenen dosya boş.")
    try:
        decoded = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = file_bytes.decode("latin-1", errors="replace")
    if not decoded.strip():
        raise ValueError("Yüklenen dosya okunabilir metin içermiyor.")

    if ext in CODE_EXTENSIONS:
        code_chunks = chunk_code_lines(decoded, max_chars=max_chars)
        return ext.lstrip(".") or "code", decoded, code_chunks

    text_chunks = [
        (f"Bölüm {idx}", piece)
        for idx, piece in enumerate(chunk_text(decoded, max_chars=max_chars, overlap=overlap), start=1)
    ]
    file_type = ext.lstrip(".") if ext in TEXT_EXTENSIONS else "text"
    return file_type, decoded, text_chunks


def _chunk_matches_question(chunk_lower: str, q_num: int) -> bool:
    """Parçanın içinde '9.', '9)', 'Soru 9' gibi gerçek soru başlığı olup olmadığını kontrol eder."""
    pattern = rf"(?:^|\n|\s)(?:soru\s*[:#-]?\s*{q_num}\b|{q_num}\s*[\.\)\-:])(?=\s|$|[^\d])"
    return re.search(pattern, chunk_lower) is not None


def search_chunks(
    query: str,
    chunks: Sequence[Dict[str, Any]],
    top_k: int = 4,
    max_total_chars: int = 4800,
) -> List[Dict[str, Any]]:
    """
    Veritabanından gelen belge parçaları içinden sorguyla en alakalı olanları puanlayıp seçer.
    Token taşmasını önlemek için toplam karakter bütçesini (max_total_chars) aşmaz.
    """
    if not chunks:
        return []

    q_nums = extract_question_numbers(query)
    q_tokens = tokenize_turkish(query)

    # Özet/genel bakış sorusunda (ve belirli soru numarası yoksa) belgeden dengeli örnekleme al
    if is_summary_query(query) and not q_nums:
        total = len(chunks)
        if total <= top_k:
            indices = list(range(total))
        else:
            step = (total - 1) / max(1, top_k - 1)
            indices = sorted({min(total - 1, round(i * step)) for i in range(top_k)})
        selected: List[Dict[str, Any]] = []
        used_chars = 0
        for idx in indices:
            item = dict(chunks[idx])
            item["score"] = 1.0
            c_len = len(item.get("content", ""))
            if selected and (used_chars + c_len) > max_total_chars:
                break
            selected.append(item)
            used_chars += c_len
        return selected

    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for pos, ch in enumerate(chunks):
        content = str(ch.get("content", ""))
        c_lower = turkish_lower(content)
        score = 0.0

        # 1. Doğrudan soru numarası eşleşmesi (en güçlü sinyal)
        for num in q_nums:
            if _chunk_matches_question(c_lower, num):
                score += 25.0

        # 2. Türkçe kök/kelime eşleşmesi
        if q_tokens:
            chunk_tokens = set(tokenize_turkish(content))
            for tok in q_tokens:
                if tok in chunk_tokens:
                    score += 3.0
                elif len(tok) >= 4 and tok[:4] in c_lower:
                    # Türkçe sondan eklemeli kök yakınsaması ("enflasyonun" ~ "enflasyon")
                    score += 1.5

        if score > 0:
            item = dict(ch)
            item["score"] = round(score, 2)
            scored.append((score, pos, item))

    # Hiç doğrudan eşleşme yoksa ilk parçaları güvenli yedek olarak ver
    if not scored:
        fallback = []
        used_chars = 0
        for ch in chunks[:top_k]:
            item = dict(ch)
            item["score"] = 0.0
            c_len = len(item.get("content", ""))
            if fallback and (used_chars + c_len) > max_total_chars:
                break
            fallback.append(item)
            used_chars += c_len
        return fallback

    scored.sort(key=lambda x: (-x[0], x[1]))

    results: List[Dict[str, Any]] = []
    used_chars = 0
    for _, _, item in scored:
        c_len = len(item.get("content", ""))
        if results and (used_chars + c_len) > max_total_chars:
            continue
        results.append(item)
        used_chars += c_len
        if len(results) >= top_k:
            break

    return results


def format_chunks_for_prompt(chunks: Sequence[Dict[str, Any]]) -> str:
    """Seçilen parçaları dil modeline verilecek temiz, kaynak etiketli metne dönüştürür."""
    if not chunks:
        return ""
    blocks = []
    for ch in chunks:
        fname = ch.get("filename", "Belge")
        loc = ch.get("location_label", "")
        header = f"[{fname} — {loc}]" if loc else f"[{fname}]"
        blocks.append(f"{header}\n{ch.get('content', '').strip()}")
    return "\n\n---\n\n".join(blocks)


# =============================================================================
# DAHİLİ BİRİM TESTLERİ (SONSUZ DÖNGÜ, TÜRKÇE REGEX VE RAG DOĞRULAMASI)
# =============================================================================

def _run_self_tests() -> None:
    # 1. Sonsuz döngü koruması ve uç durum testleri
    assert chunk_text("") == []
    assert chunk_text("Kısa metin.") == ["Kısa metin."]
    giant_word = "A" * 3500  # Hiç boşluk veya noktalama olmayan zorlayıcı metin
    giant_chunks = chunk_text(giant_word, max_chars=500, overlap=9999)
    assert len(giant_chunks) >= 7 and all(len(c) <= 500 for c in giant_chunks), "Sonsuz döngü veya boyut hatası!"

    # 2. Türkçe soru numarası çıkarıcı testi (eski bozuk regex'in kaçırdığı tüm örnekler)
    assert extract_question_numbers("9. sorudaki güncel enflasyon nedir?") == [9]
    assert extract_question_numbers("Soru 12'yi detaylı çöz") == [12]
    assert extract_question_numbers("19. soruyu ve 20. soruyu karşılaştır") == [19, 20]
    assert extract_question_numbers("2025 yılında enflasyon %45 oldu") == []

    # 3. Uzun (20 soruluk) belge parçalama ve geç soru bulma testi (kör kesme yok!)
    exam_lines = [
        f"{i}. Soru: İktisat politikasında konu {i} ve {'varyans hesabı' if i == 19 else 'para arzı'} analizi. "
        + ("Ek açıklama metni. " * 25)
        for i in range(1, 21)
    ]
    long_exam = "\n\n".join(exam_lines)
    assert len(long_exam) > 10000
    pieces = chunk_text(long_exam, max_chars=1200, overlap=200)
    db_like_chunks = [
        {"filename": "iktisat_sinav.pdf", "location_label": f"Sayfa {idx + 1}", "content": p}
        for idx, p in enumerate(pieces)
    ]
    hits = search_chunks("19. sorudaki varyans hesabı nedir?", db_like_chunks, top_k=2)
    assert hits and "19. Soru" in hits[0]["content"], "19. soru bulunamadı!"

    # 4. Kod dosyası (.py) satır etiketli parçalama ve arama testi
    sample_py = "\n".join([f"def func_{i}(x):\n    return x * {i}\n" for i in range(1, 60)])
    ftype, _, code_chunks = process_uploaded_file("math_engine.py", sample_py.encode("utf-8"), max_chars=400)
    assert ftype == "py" and len(code_chunks) > 2 and code_chunks[0][0].startswith("Satır 1-")
    code_db_chunks = [
        {"filename": "math_engine.py", "location_label": lbl, "content": txt}
        for lbl, txt in code_chunks
    ]
    code_hits = search_chunks("func_45 ne döndürüyor?", code_db_chunks, top_k=1)
    assert code_hits and "func_45" in code_hits[0]["content"], "Kod fonksiyonu bulunamadı!"

    # 5. Özet sorgusunda dengeli örnekleme testi (baş-orta-son)
    summary_hits = search_chunks("Bu PDF'i genel olarak özetle", db_like_chunks, top_k=3)
    assert len(summary_hits) == 3
    assert summary_hits[0]["location_label"] == "Sayfa 1"
    assert summary_hits[-1]["location_label"] == db_like_chunks[-1]["location_label"]

    print("TÜM BÖLÜM 2 TESTLERİ BAŞARIYLA GEÇTİ (5/5)!")


if __name__ == "__main__":
    _run_self_tests()
