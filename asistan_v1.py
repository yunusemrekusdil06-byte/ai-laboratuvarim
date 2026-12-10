import os
from datetime import datetime

HAFIZA_DOSYASI = "MEMORY.md"

print("=== GECMIS HAFIZA ===")
if os.path.exists(HAFIZA_DOSYASI):
    with open(HAFIZA_DOSYASI, "r", encoding="utf-8") as dosya:
              print(dosya.read())
else:
    print("Henüz kayitli hafiza yok. Ilk kayit olusturuluyor...")

hedef = input("Yeni notun veya hedefin nedir? ")
zaman = datetime.now().strftime("%Y-%m-%d %H:%M")

with open(HAFIZA_DOSYASI, "a",encoding="utf-8") as dosya:
    dosya.write(f"[{zaman}] {hedef}\n")

print("Bilgi MEMORY.md dosyasna kalici olarak islendi.")
