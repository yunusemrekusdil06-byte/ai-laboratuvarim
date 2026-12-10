import os
from datetime import datetime
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
HAFIZA_DOSYASI = "MEMORY.md"


def hafizayi_oku() -> str:
    if os.path.exists(HAFIZA_DOSYASI):
        with open(HAFIZA_DOSYASI, "r", encoding="utf-8") as dosya:
            return dosya.read()
    return ""


def hafizaya_ekle(not_metni: str) -> None:
    zaman = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(HAFIZA_DOSYASI, "a", encoding="utf-8") as dosya:
        dosya.write(f"- [{zaman}] {not_metni.strip()}\n")


if not API_KEY:
    print("Hata: .env icinde GROQ_API_KEY bulunamadi.")
    raise SystemExit(1)

mevcut_hafiza = hafizayi_oku()

mesajlar = [
    {
        "role": "system",
        "content": (
            "Sen Yunus'un kisisel akademik ve teknik asistanisin. "
            "Kisa, net ve mekanizma odakli yanit ver.\n"
            "Eger kullanici kalici hafizaya kaydedilmesini istedigi net bir bilgi, "
            "karar veya hedef paylasirsa, cevabinin en alt satirina tam olarak "
            "su formatta bir satir ekle:\n"
            "HAFIZA_KAYIT: <kaydedilecek kisa ozet>\n\n"
            f"Mevcut kalici hafiza:\n{mevcut_hafiza}"
        ),
    }
]

print("Ajan hazir. Cikmak icin 'cikis' yazabilirsin.")

while True:
    kullanici_girdisi = input("\nSen: ").strip()
    if not kullanici_girdisi:
        continue
    if kullanici_girdisi.lower() in {"cikis", "exit", "q"}:
        print("Oturum kapatildi.")
        break

    mesajlar.append({"role": "user", "content": kullanici_girdisi})

    basliklar = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    paket = {
        "model": MODEL,
        "messages": mesajlar,
    }

    yanit = requests.post(API_URL, headers=basliklar, json=paket, timeout=30)

    if yanit.status_code != 200:
        print(f"Hata kodu: {yanit.status_code}")
        print(yanit.text)
        mesajlar.pop()
        continue

    veri = yanit.json()
    ham_cevap = veri["choices"][0]["message"]["content"]

    gorunen_satirlar = []
    for satir in ham_cevap.splitlines():
        if satir.strip().startswith("HAFIZA_KAYIT:"):
            kayit_icerigi = satir.split("HAFIZA_KAYIT:", 1)[1].strip()
            if kayit_icerigi:
                hafizaya_ekle(kayit_icerigi)
                print(f"[Hafizaya islendi: {kayit_icerigi}]")
        else:
            gorunen_satirlar.append(satir)

    temiz_cevap = "\n".join(gorunen_satirlar).strip()
    print(f"\nAsistan: {temiz_cevap}")
    mesajlar.append({"role": "assistant", "content": temiz_cevap})
