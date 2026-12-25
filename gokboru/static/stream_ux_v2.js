/* Faz 91, 92, 93, 94 — Akıllı Kaydırma, Akış Aşamaları, Kesinti Toparlama & Mobil Taşma Koruması
 * (gokboru/static/stream_ux_v2.js) — %100 Yerel Vanilla JS.
 */
(function (root) {
  "use strict";

  var STAGE_LABELS = {
    routing: "Sorgu yönlendiriliyor...",
    tools: "Kaynak ve veriler doğrulanıyor...",
    thinking: "Analitik çözüm kurgulanıyor...",
    writing: "Yanıt yazılıyor...",
    done: "Yanıt tamamlandı.",
    interrupted: "Akış kesildi — kısmi yanıt korundu.",
  };

  /* Faz 91: Kullanıcı yukarı kaydırdıysa otomatik kaydırmayı duraklat */
  function shouldAutoScroll(scrollTop, clientHeight, scrollHeight, thresholdPx) {
    var thr = typeof thresholdPx === "number" ? thresholdPx : 72;
    var distanceFromBottom = Number(scrollHeight) - (Number(scrollTop) + Number(clientHeight));
    return distanceFromBottom <= thr;
  }

  /* Faz 92: Erişilebilir aşama metni */
  function getStageLabel(stage) {
    var key = String(stage || "routing").toLowerCase();
    return STAGE_LABELS[key] || STAGE_LABELS.writing;
  }

  /* Faz 93: Kesinti / çevrimdışı toparlama durumu */
  function buildRecoveryBannerState(messageStatus, isOnline) {
    var online = isOnline !== false;
    var status = String(messageStatus || "complete").toLowerCase();
    if (!online) {
      return {
        visible: true,
        severity: "warn",
        canRetry: true,
        text: "İnternet bağlantısı kesildi. Yazdığınız metin korundu; bağlantı gelince yeniden deneyebilirsiniz.",
      };
    }
    if (status === "interrupted") {
      return {
        visible: true,
        severity: "info",
        canRetry: true,
        text: "Yanıt akışı yarıda kesildi, üretilen kısım kaydedildi. Kaldığı yerden yeniden deneyebilirsiniz.",
      };
    }
    if (status === "failed") {
      return {
        visible: true,
        severity: "error",
        canRetry: true,
        text: "Sağlayıcı geçici olarak yanıt veremedi. Tek dokunuşla yeniden deneyebilirsiniz.",
      };
    }
    return { visible: false, severity: "none", canRetry: false, text: "" };
  }

  /* Faz 94: Geniş tablo/grafik/kod bloğu taşma sınıflandırıcı & güvenli kopyalama */
  function needsHorizontalScrollGuard(contentWidth, containerWidth) {
    return Number(contentWidth) > Number(containerWidth) + 2;
  }

  function copyTextSafe(text, navObj) {
    var payload = String(text || "");
    if (navObj && navObj.clipboard && typeof navObj.clipboard.writeText === "function") {
      return navObj.clipboard.writeText(payload).then(
        function () { return true; },
        function () { return false; }
      );
    }
    return Promise.resolve(false);
  }

  var api = {
    STAGE_LABELS: STAGE_LABELS,
    shouldAutoScroll: shouldAutoScroll,
    getStageLabel: getStageLabel,
    buildRecoveryBannerState: buildRecoveryBannerState,
    needsHorizontalScrollGuard: needsHorizontalScrollGuard,
    copyTextSafe: copyTextSafe,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.GokboruStreamUXV2 = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
