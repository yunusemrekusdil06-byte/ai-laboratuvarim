/**
 * Faz 55 — Güvenli İstemci Matematik İfade Ayrıştırıcısı (gokboru/static/math_safe.js)
 *
 * Güvenlik Anayasası:
 * - Dinamik kod yürütme ve CVE-2025-12735 (CVSS 9.8 RCE) içeren güvensiz ayrıştırıcılar KESİNLİKLE YASAKTIR.
 * - Katı regex izin listesi + saf özyinelemeli iniş (recursive-descent) ayrıştırıcı.
 * - Yalnızca sayısal değerler, değişkenler (x, t, Q, P ve sürgü parametreleri) ile
 *   beyaz listedeki matematik fonksiyonlarını çalıştırır.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.GokboruMathSafe = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const ALLOW_RE = /^[0-9a-zA-Z_+\-*/^().,\s]+$/;
  const FORBIDDEN_IDS = new Set([
    "eval",
    "function",
    "window",
    "document",
    "globalthis",
    "constructor",
    "__proto__",
    "prototype",
    "import",
    "require",
    "fetch",
  ]);

  const SAFE_FUNCS = Object.freeze({
    sin: Math.sin,
    cos: Math.cos,
    tan: Math.tan,
    asin: Math.asin,
    acos: Math.acos,
    atan: Math.atan,
    exp: Math.exp,
    ln: Math.log,
    log: Math.log,
    log10: Math.log10,
    sqrt: Math.sqrt,
    abs: Math.abs,
    min: Math.min,
    max: Math.max,
    pow: Math.pow,
    floor: Math.floor,
    ceil: Math.ceil,
  });

  const SAFE_CONSTS = Object.freeze({
    pi: Math.PI,
    PI: Math.PI,
    e: Math.E,
    E: Math.E,
  });

  function tokenize(expr) {
    const clean = String(expr || "").trim();
    if (!clean || clean.length > 220 || !ALLOW_RE.test(clean)) {
      throw new Error("Güvensiz veya geçersiz matematik ifadesi.");
    }
    const tokens = [];
    let i = 0;
    while (i < clean.length) {
      const ch = clean[i];
      if (/\s/.test(ch)) {
        i += 1;
        continue;
      }
      if (/[0-9.]/.test(ch)) {
        let j = i;
        let dotCount = 0;
        while (j < clean.length && /[0-9.]/.test(clean[j])) {
          if (clean[j] === ".") dotCount += 1;
          j += 1;
        }
        if (dotCount > 1) throw new Error("Geçersiz sayı biçimi.");
        tokens.push({ type: "num", value: Number(clean.slice(i, j)) });
        i = j;
        continue;
      }
      if (/[a-zA-Z_]/.test(ch)) {
        let j = i;
        while (j < clean.length && /[a-zA-Z0-9_]/.test(clean[j])) j += 1;
        const id = clean.slice(i, j);
        if (FORBIDDEN_IDS.has(id.toLowerCase())) {
          throw new Error("Yasaklı tanımlayıcı: " + id);
        }
        tokens.push({ type: "id", value: id });
        i = j;
        continue;
      }
      if ("+-*/^(),".includes(ch)) {
        tokens.push({ type: "op", value: ch });
        i += 1;
        continue;
      }
      throw new Error("Beklenmeyen karakter: " + ch);
    }
    return tokens;
  }

  function compileExpression(expr) {
    const tokens = tokenize(expr);
    let pos = 0;

    function peek() {
      return tokens[pos] || null;
    }
    function consume() {
      return tokens[pos++];
    }

    function parseExpr() {
      let node = parseTerm();
      while (peek() && peek().type === "op" && (peek().value === "+" || peek().value === "-")) {
        const op = consume().value;
        const right = parseTerm();
        node = { type: "bin", op, left: node, right };
      }
      return node;
    }

    function parseTerm() {
      let node = parsePower();
      while (peek() && peek().type === "op" && (peek().value === "*" || peek().value === "/")) {
        const op = consume().value;
        const right = parsePower();
        node = { type: "bin", op, left: node, right };
      }
      return node;
    }

    function parsePower() {
      let node = parseUnary();
      if (peek() && peek().type === "op" && peek().value === "^") {
        consume();
        const right = parsePower();
        node = { type: "bin", op: "^", left: node, right };
      }
      return node;
    }

    function parseUnary() {
      if (peek() && peek().type === "op" && (peek().value === "+" || peek().value === "-")) {
        const op = consume().value;
        return { type: "unary", op, arg: parseUnary() };
      }
      return parsePrimary();
    }

    function parsePrimary() {
      const tok = peek();
      if (!tok) throw new Error("Eksik ifade.");
      if (tok.type === "num") {
        consume();
        return { type: "num", value: tok.value };
      }
      if (tok.type === "id") {
        consume();
        if (peek() && peek().type === "op" && peek().value === "(") {
          consume();
          const args = [];
          if (!(peek() && peek().type === "op" && peek().value === ")")) {
            args.push(parseExpr());
            while (peek() && peek().type === "op" && peek().value === ",") {
              consume();
              args.push(parseExpr());
            }
          }
          if (!peek() || peek().value !== ")") {
            throw new Error("Kapanmamış fonksiyon parantezi.");
          }
          consume();
          const fn = SAFE_FUNCS[tok.value.toLowerCase()];
          if (!fn) throw new Error("İzin verilmeyen fonksiyon: " + tok.value);
          return { type: "call", fn, args };
        }
        return { type: "var", name: tok.value };
      }
      if (tok.type === "op" && tok.value === "(") {
        consume();
        const inner = parseExpr();
        if (!peek() || peek().value !== ")") throw new Error("Kapanmamış parantez.");
        consume();
        return inner;
      }
      throw new Error("Beklenmeyen belirteç: " + tok.value);
    }

    const ast = parseExpr();
    if (pos < tokens.length) {
      throw new Error("İfade sonunda fazlalık belirteç.");
    }

    function evalNode(node, scope) {
      switch (node.type) {
        case "num":
          return node.value;
        case "var":
          if (Object.prototype.hasOwnProperty.call(scope, node.name)) {
            return Number(scope[node.name]);
          }
          if (Object.prototype.hasOwnProperty.call(SAFE_CONSTS, node.name)) {
            return SAFE_CONSTS[node.name];
          }
          return NaN;
        case "unary": {
          const v = evalNode(node.arg, scope);
          return node.op === "-" ? -v : v;
        }
        case "bin": {
          const l = evalNode(node.left, scope);
          const r = evalNode(node.right, scope);
          if (node.op === "+") return l + r;
          if (node.op === "-") return l - r;
          if (node.op === "*") return l * r;
          if (node.op === "/") return r === 0 ? NaN : l / r;
          if (node.op === "^") return Math.pow(l, r);
          return NaN;
        }
        case "call": {
          const vals = node.args.map(function (a) {
            return evalNode(a, scope);
          });
          return node.fn.apply(null, vals);
        }
        default:
          return NaN;
      }
    }

    return function evaluate(scope) {
      const s = scope && typeof scope === "object" ? scope : {};
      const res = evalNode(ast, s);
      return Number.isFinite(res) ? res : NaN;
    };
  }

  return {
    compileExpression,
    evaluateExpression: function (expr, scope) {
      return compileExpression(expr)(scope);
    },
    isSafeExpression: function (expr) {
      try {
        compileExpression(expr);
        return true;
      } catch (_e) {
        return false;
      }
    },
  };
});
