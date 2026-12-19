/* Ortak yardımcılar (tek kaynak): HTML kaçış fonksiyonu. */
window.gbEsc = function (str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
};
