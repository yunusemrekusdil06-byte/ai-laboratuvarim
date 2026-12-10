import platform
from datetime import datetime

kullanici =  "yunus"
zaman = datetime.now() .strftime("%Y-%m-%d %H:%M")

print(f"Sistem aktif. Hos geldin {kullanici}.")
print(f"Calistigin isletim sistemi: {platform.system()}")
print(f"Sunucu zamani (UTC): {zaman}")

hedef = input("Bugunku calisma hedefin nedir? ")
print(f"Kaydedilen hedef: {hedef}")