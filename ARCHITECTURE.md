# Teknik harita

RC3 kodu FastAPI main.py → agent_core.py → katman içi model → akış → db.py SQLite → turso_sync.py yedek zinciridir. Vanilla JS ve HTML istemcisi akış ve belge kartlarını işler. Kod dalı review/gokboru-rc3-dec27, dağıtım hedefi deploy/render-live, depo varsayılanı main. Bu üçü farklıdır.

Mühendislik hafızası uygulama verisini kullanmaz. scripts/project_memory.py tek koordinatör olarak memory/events geçmişini ve memory/tasks durumunu aynı değişiklikte günceller. memory/runs ölçüm fişlerini taşır. HANDOFF.md, TASK_LEDGER.md ve eski oturum işaretçisi yeniden üretilir. Kod önce kendi dalına gönderilir. Merkez sonra uzak SHA'yı kaydeder. Ayrı dalın kayıtları otomatik olarak ürünün içine girmez.
