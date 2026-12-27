# Açık riskler

- [#39 Kurtarma](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/39) · Eski yedek atlaması ve hatalı yanıt kabulü. RC3 gerçek servis kabulü açık.
- UI-MD-01 · Qt gözleminde marked.min.js ayrıştırma hatası. Metin görünse de biçimlendirme doğrulanmalı.
- [#40 Otomasyon](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/40) · İki işçi, kota ve yeniden başlatma kabulü açık.
- Tek yazıcı işletim kuralıdır. Sunucu tarafı dal kısıtları ayrıca doğrulanmalı. Yalnız yerel dosyalar uzaktan kurtarılamaz.

- 28 Aralık: RC4-UI rev 1, dexter-1, CLAIMED; GitHub'da iş dalı bulunamadı (404), uzak SHA ve gate fişi yok. Son doğrulanmış kurtarma tabanı RC3 0df3306548794d33252c79ded10511e785a3d43f. Eski yerel değişikliklerin bulunmadığına hükmedilemez. Eski işçiyi durdurup yerel farkları uzlaştırmadan yeni bir nesil oluşturma.
- APP-02/03/04/06: ayrı gerçek test hedefi ve maliyet/yetki sınırı kayda geçirilene kadar bloke; sentetik CI gerçek servis kabulü değildir. APP-05/UI-MD-01 ayrı iki motorlu tarayıcı kanıtı bekler; RC4-UI ile aynı UI/markdown kapsamı çakışabilir.
