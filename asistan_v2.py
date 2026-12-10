import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
HAFIZA_DOSYASI = "MEMORY.md"

hafiza = ""
if os.path.exists(HAFIZA_DOSYASI):
    with open(HAFIZA_DOSYASI, "r", encoding="utf-8") as dosya:
        hafiza = dosya.read()

soru = input("Asistana ne sormak istersin? ")

basliklar = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "appication/json"
}

paket = { 
    "model": MODEL,
    "messages":[ 
        {
            "role": "system",
            "content": f"Sen Yunus'un kisisel asistanisin. Kullanici hafizasi:\n{hafiza}"
        },
        {
            "role": "user",
            "content": soru 
        }
    ]
}

yanit = requests.post(API_URL, headers=basliklar,json=paket, timeout=30)

if yanit.status_code == 200:
    veri = yanit.json()
    cevap = veri["choices"][0]["message"]["content"]
    print("\n=== ASISTAN CEVABI ===")
    print(cevap)
else:
    print(f"Hata kodu: {yanit.status_code}")
    print(yanit.text) 