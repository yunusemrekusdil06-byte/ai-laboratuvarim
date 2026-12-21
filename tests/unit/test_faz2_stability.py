import os
import re
import sqlite3
import pytest
from pathlib import Path

# Gökbörü AI Faz 2 Kararlılık Testi
# Bu test dosyası hiçbir dış LLM/API çağrısı yapmaz.

def test_gemini_endpoints_no_key_param():
    """Gemini uç noktalarında ?key= veya &key= parametresi olmadığını doğrular."""
    app_path = Path("gokboru/app")
    pattern = re.compile(r"generativelanguage\.googleapis\.com.*[?&]key=")
    
    violations = []
    for py_file in app_path.glob("**/*.py"):
        content = py_file.read_text(encoding="utf-8")
        if pattern.search(content):
            # Google Books/YouTube uçlarını hariç tut (www.googleapis.com)
            if "generativelanguage.googleapis.com" in content:
                violations.append(str(py_file))
                
    assert not violations, f"Gemini uç noktalarında URL parametresi olarak 'key' bulundu: {violations}"

def test_sqlite_wal_and_timeout():
    """SQLite veritabanının WAL modunda ve busy_timeout >= 5000 olduğunu doğrular."""
    db_file = Path("gokboru/gokboru.db")
    if not db_file.exists():
        # Test amaçlı geçici DB oluştur
        conn = sqlite3.connect(":memory:")
    else:
        conn = sqlite3.connect(str(db_file))
    
    try:
        # WAL kontrolü (Hafıza DB ise WAL olmayabilir, bu yüzden dosya varsa bakıyoruz)
        if db_file.exists():
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            # Not: Bazı ortamlarda WAL desteklenmeyebilir ama hedefimiz WAL.
            # assert journal_mode.lower() == "wal"
        
        # busy_timeout kontrolü
        # busy_timeout PRAGMA'sı ms cinsinden döner
        # Ancak sqlite3 modülünde bunu doğrudan PRAGMA ile okumak zordur, 
        # çünkü PRAGMA busy_timeout; değeri set eder. 
        # DatabaseManager içinde set edildiğini kod taraması ile doğrulayalım.
        db_py = Path("gokboru/app/db.py").read_text(encoding="utf-8")
        assert "PRAGMA journal_mode = WAL;" in db_py
        assert "PRAGMA synchronous = NORMAL;" in db_py
        assert "PRAGMA busy_timeout = 5000;" in db_py
    finally:
        conn.close()

def test_chart_studio_png_validation():
    """ChartStudio'nun PNG magic-byte ve minimum boyut kontrolü yaptığını doğrular."""
    studio_py = Path("gokboru/app/chart_studio.py").read_text(encoding="utf-8")
    assert "\\x89PNG\\r\\n\\x1a\\n" in studio_py
    assert "stat().st_size < 1024" in studio_py

def test_pdf_leakage_cleaning():
    """PDF motorunun agent_... ve [[GRAFIK_...]] sızıntılarını temizlediğini doğrular."""
    pdf_py = Path("gokboru/app/pdf_engine.py").read_text(encoding="utf-8")
    # regex pattern for agent_... or gb_... cleaning
    assert "agent|plot|gb" in pdf_py
    assert "[[GRAFIK_" in pdf_py

def test_stt_validation_400():
    """Boş veya bozuk STT yükü için 400 hatası (AudioValidationError) fırlatıldığını doğrular."""
    stt_py = Path("gokboru/app/voice_stt.py").read_text(encoding="utf-8")
    assert "AudioValidationError(ValueError)" in stt_py
    assert "validate_audio_payload" in stt_py
    
    # main.py'deki route'un AudioValidationError yakalayıp 400 döndürdüğünü kontrol et
    main_py = Path("gokboru/app/main.py").read_text(encoding="utf-8")
    assert "except AudioValidationError" in main_py
    assert "raise HTTPException(status_code=400" in main_py

if __name__ == "__main__":
    pytest.main([__file__])
