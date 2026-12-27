# Açık riskler

- [#39 Kurtarma](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/39) · Eski yedek atlaması ve hatalı yanıt kabulü. RC3 gerçek servis kabulü açık.
- UI-MD-01 · Qt gözleminde marked.min.js ayrıştırma hatası. Metin görünse de biçimlendirme doğrulanmalı.
- [#40 Otomasyon](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/issues/40) · İki işçi, kota ve yeniden başlatma kabulü açık.
- Tek yazıcı işletim kuralıdır. Sunucu tarafı dal kısıtları ayrıca doğrulanmalı. Yalnız yerel dosyalar uzaktan kurtarılamaz.

- 28 Aralık: RC4-UI rev 2, dexter-1, IN_PROGRESS; [df3d9e10 uzak checkpoint](https://github.com/yunusemrekusdil06-byte/ai-laboratuvarim/commit/df3d9e10380560f010f7ca379bd388a01387a471), RC3 tabanından yeni kontrollü aday. Yerel geçit yeşil. Eski, erişilemeyen yerel farkların bulunmadığına hükmedilemez; varsa yeni çalışma ile uzlaştırılmalı. Sağ panel görünürken state.workspaceOpen false; glass_ui_v4.js kapsam dışı, tek sahipli durum/yükleme sözleşmesi ve gerekirse kapsam izni ile düzeltilecek. İkinci gerçek DOM tarayıcısı ve bağımsız inceleme açık. Canvas ayrı sanitizer sınırı da denetlenmeli.
- APP-02/03/04/06: ayrı gerçek test hedefi ve maliyet/yetki sınırı kayda geçirilene kadar bloke; sentetik CI gerçek servis kabulü değildir. APP-05/UI-MD-01 ayrı iki motorlu tarayıcı kanıtı bekler; RC4-UI ile aynı UI/markdown kapsamı çakışabilir.
