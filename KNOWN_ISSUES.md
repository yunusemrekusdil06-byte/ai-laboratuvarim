# Açık riskler

- [#39 Kurtarma](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/39) · Eski yedek atlaması ve hatalı yanıt kabulü. RC3 gerçek servis kabulü açık.
- UI-MD-01 · RC4 adayında Qt QJSEngine 24/24 parser eşdeğerliği ve Firefox/Chromium gerçek UI 16/16 kanıtlandı. Ayrı görev kaydı henüz bağımsız kabul almadı.
- [#40 Otomasyon](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/40) · İki işçi, kota ve yeniden başlatma kabulü açık.
- Tek yazıcı işletim kuralıdır. Sunucu tarafı dal kısıtları ayrıca doğrulanmalı. Yalnız yerel dosyalar uzaktan kurtarılamaz.

- 28 Aralık: RC4-UI rev 3, INTERRUPTED; [df3d9e10](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/commit/df3d9e10380560f010f7ca379bd388a01387a471) kontrol noktası korunuyor. Bağlantılı RC4-PANEL aynı SHA üzerine devam ediyor. Eski, erişilemeyen yerel farkların bulunmadığına hükmedilemez; varsa uzlaştırılmalı.
- APP-02/03/04/06: ayrı gerçek test hedefi ve maliyet/yetki sınırı kayda geçirilene kadar bloke; sentetik CI gerçek servis kabulü değildir. APP-05/UI-MD-01 ayrı iki motorlu tarayıcı kanıtı bekler; RC4-UI ile aynı UI/markdown kapsamı çakışabilir.

- 28 Aralık · RC4-PANEL rev 3 REVIEW, [efb36c0d](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/commit/efb36c0d940a87a3e3328c81d86b4a8fe1f1b85b) birleşik aday: V3/V4 çifte montaj ve panel durum uyuşmazlığı iki gerçek motorda düzeldi; 16/16 senaryo, 2 ek resize/reload senaryosu, 211+29 geçit. Bağımsız inceleme açık; RC4 kabul edilmedi. V4'te kaldırılmış akademik panelin Notlar dışı eski komutları açık bildirimle sonuçlanıyor; ilgili özellikleri ayrı çalışma yüzeyine yeniden bağlama ve Canvas sanitizer denetimi açık.
- Merkez tüm-dosya secret tarayıcısı index.html içindeki eski LIVE_SECRET_RE tanımının kendi token ön eklerini yanlış pozitif görüyor. Eşleşen satır önceki uzak kod ile aynı ve regex tanımı; yeni/değişen satırlar ayrı tarandı ve eşleşme yok. Tarama kapatılmadı. Bu yanlış pozitif, gerçek sırların tespitini gevşetmeden ayrı sözleşmeyle ele alınmalı.

- RC4-PANEL inceleme talebi yeni açıklar nedeniyle sahibi tarafından withdraw rev 4 ile geri çekildi; bağımsız inceleme yapılmadı. efb36c0d uzak yeşil SHA/fişleri korundu. RC4-STUDIO aynı tabandan nesil 1 rev 1 kapsamına ayrıldı; 8. faz değil. Yeni merkez geçişi yalnız REVIEW sahibine, aynı uzak yeşil SHA'da, kesinti sonrası da dal karşılaştırmasıyla izin verir; VERIFIED durumundan geri çekmeye izin vermez. Secret tarayıcısının ön ek/regex yanlış pozitifi, gerçek token gövdesi eşleşmesi ve ayrı kırmızı/yeşil testlerle düzeltildi.
