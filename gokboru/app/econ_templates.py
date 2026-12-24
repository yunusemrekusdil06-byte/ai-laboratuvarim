"""
GÖKBÖRÜ AI — Faz 5 Katman 1: Deterministik Parametrik İktisat Şablon Motoru + SymPy Doğrulaması
Dosya: gokboru/app/econ_templates.py

Desteklenen şablonlar: Phillips, IS-LM, AD-AS, Solow, Edgeworth Kutusu, Tekel & Monopolcü Rekabet.
LLM sıfırdan serbest denklem uydurmaz; parametreler seçilir, SymPy türev/dışbükeylik/denge
işaretlerini cebirsel olarak kanıtlar ve doğrulanmış yayın kalitesi şablon kodu üretilir.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional
import sympy as sp

_BYPASS_RE = re.compile(
    r"(?:tablodaki|verilerle|zaman\s+serisi|tcmb|fred|evds|konveks\s+olmayan|non[-\s]?convex|"
    r"dalgalı|genel\s+dengenin\s+olmadığı|venn|akış\s+şeması|pasta\s+grafik|bar\s+grafik|sütun\s+grafik)",
    re.IGNORECASE,
)



_TR_COLOR_MAP: Dict[str, str] = {
    "pembe": "#EC4899",
    "mor": "#8B5CF6",
    "turuncu": "#F97316",
    "yeşil": "#10B981",
    "yesil": "#10B981",
    "kırmızı": "#EF4444",
    "kirmizi": "#EF4444",
    "mavi": "#2563EB",
    "sarı": "#EAB308",
    "sari": "#EAB308",
    "lacivert": "#1E3A8A",
    "turkuaz": "#06B6D4",
}


def extract_custom_style_directives(user_message: str) -> Dict[str, str]:
    """Kullanıcının grafikteki özel renk/üçgen/alan isteklerini (örn. pembe dara kaybı üçgeni) yakalar."""
    low = (user_message or "").lower()
    styles: Dict[str, str] = {}
    color_pat = "|".join(sorted(_TR_COLOR_MAP.keys(), key=len, reverse=True))

    def _find_color_near(region_pat: str) -> Optional[str]:
        m = re.search(rf"(?:{region_pat})[^.\n]{{0,45}}?\b({color_pat})\w*", low)
        if m:
            return _TR_COLOR_MAP.get(m.group(1))
        m2 = re.search(rf"\b({color_pat})\w*[^.\n]{{0,35}}?(?:{region_pat})", low)
        if m2:
            return _TR_COLOR_MAP.get(m2.group(1))
        return None

    for key, pat in (
        ("dwl_color", r"dara\s+kayb|ölü\s+yük|olu\s+yuk|deadweight|dwl|refah\s+kayb|üçgen|ucgen"),
        ("cs_color", r"tüketici\s+rant|tuketici\s+rant|consumer\s+surplus"),
        ("ps_color", r"üretici\s+rant|uretici\s+rant|producer\s+surplus"),
        ("tax_color", r"vergi\s+gelir|vergi\s+yansıma|vergi\s+yansima|tax\s+revenue"),
        ("gini_color", r"gini|eşitsizlik|esitsizlik|lorenz"),
    ):
        c = _find_color_near(pat)
        if c:
            styles[key] = c
    return styles


def detect_econ_template(
    user_message: str,
    doc_context: str = "",
    has_reference_image: bool = False,
) -> Optional[str]:
    if has_reference_image:
        return None
    msg = (user_message or "").strip()
    if not msg or _BYPASS_RE.search(msg):
        return None
    low = msg.lower()
    if re.search(r"\b(?:phill?ips|filips|nairu)\b", low):
        return "phillips"
    if re.search(r"\b(?:is\s*[-–/ ]\s*lm|islm)\b", low):
        return "islm"
    if re.search(r"\b(?:ad\s*[-–/ ]\s*as|adas)\b", low) or ("toplam talep" in low and "toplam arz" in low):
        return "adas"
    if re.search(r"\b(?:solow|solov)\b", low):
        return "solow"
    if re.search(r"\b(?:edgeworth|eçvört|eçvort|edgevort)\b", low):
        return "edgeworth"
    if re.search(
        r"(?:monopolc[üu]\s+rekabet|monopolistik\s+rekabet|monopolistic\s+competition|"
        r"tekelci\s+rekabet|\bmonopol(?:cü|istik)?\b|\btekel(?:in|de|ci)?\b)",
        low,
    ):
        return "monopoly_monopolistic"
    if re.search(r"\b(?:laffer|lafer)\b", low):
        return "laffer"
    if re.search(r"\b(?:lorenz|lorens|gini)\b", low):
        return "lorenz"
    if re.search(
        r"(?:t[üu]ketici\s+rant|[üu]retici\s+rant|dara\s+kayb|[öo]l[üu]\s+y[üu]k|deadweight|"
        r"vergi\s+yans[ıi]ma|spesifik\s+vergi|arz\s*[-–/ ]\s*talep)",
        low,
    ):
        return "welfare_tax"
    if re.search(
        r"(?:\bcournot\b|\bkurno\b|\bnash\b|\bne[şs]\s+deng|tepki\s+e[ğg]ri|\bd[üu]opol\b|oyun\s+teorisi\s+deng)",
        low,
    ):
        return "cournot_nash"
    if re.search(
        r"(?:uzun\s+d[öo]nem\s+ortalama\s+maliyet|zarf\s+e[ğg]ri|minimum\s+etkin\s+[öo]l[çc]ek|"
        r"(?:\blac\b[^.\n]{0,45}\bsac\b|\bsac\b[^.\n]{0,45}\blac\b)|"
        r"\blac\b[^.\n]{0,35}(?:zarf|maliyet|[öo]l[çc]ek|te[ğg]et))",
        low,
    ):
        return "lac_envelope"
    return None


def _num_after(msg: str, pattern: str, default: float, lo: float, hi: float) -> float:
    m = re.search(pattern + r"[^0-9\-]{0,16}(\d+(?:[.,]\d+)?)", msg, re.IGNORECASE)
    if not m:
        return default
    try:
        val = float(m.group(1).replace(",", "."))
        return max(lo, min(hi, val))
    except ValueError:
        return default


def extract_template_params(template_id: str, user_message: str) -> Dict[str, Any]:
    low = (user_message or "").lower()
    if template_id == "phillips":
        u_n = _num_after(user_message, r"(?:u_?n|nairu|doğal\s+işsizlik)", 5.0, 2.0, 10.0)
        pi_e = _num_after(user_message, r"(?:pi_?e|\\pi\^e|beklenen\s+enflasyon)", 4.0, 1.0, 15.0)
        shift = bool(re.search(r"(?:beklenti\s+art|kayma|uzun\s+dönem|şok|yeni\s+beklenti)", low))
        return {"u_n": u_n, "pi_e": pi_e, "gamma": round(u_n * (pi_e + 2.4), 2), "shift": shift, "pi_e2": round(pi_e + 2.5, 2)}
    if template_id == "islm":
        shift = "none"
        if re.search(r"(?:daraltıcı\s+maliye|vergi\s+art|kamu\s+harcama\w*\s+azal)", low):
            shift = "is_left"
        elif re.search(r"(?:genişletici\s+maliye|maliye\s+politika|kamu\s+harcama)", low):
            shift = "is_right"
        elif re.search(r"(?:daraltıcı\s+para|sıkı\s+para|para\s+arz\w*\s+azal)", low):
            shift = "lm_left"
        elif re.search(r"(?:genişletici\s+para|para\s+arz|para\s+politika)", low):
            shift = "lm_right"
        return {"a_is": 11.0, "b_is": 0.06, "a_lm": 1.0, "b_lm": 0.04, "shift": shift}
    if template_id == "adas":
        shift = "none"
        if re.search(r"(?:arz\s+şoku|stagflasyon|maliyet\s+art)", low):
            shift = "sras_up"
        elif re.search(r"(?:daraltıcı|talep\s+daral)", low):
            shift = "ad_left"
        elif re.search(r"(?:talep\s+art|talep\s+şoku|genişletici)", low):
            shift = "ad_right"
        return {"Y_p": 100.0, "P_e": 100.0, "eta": 0.85, "kappa": 0.55, "c": 0.004, "shift": shift}
    if template_id == "solow":
        alpha = _num_after(user_message, r"(?:alfa|alpha|\\alpha|sermaye\s+payı)", 0.35, 0.2, 0.65)
        s_rate = _num_after(user_message, r"(?:tasarruf\s+oranı|\bs\s*=)", 0.28, 0.1, 0.6)
        if s_rate > 1.0:
            s_rate = max(0.1, min(0.6, s_rate / 100.0))
        dep = _num_after(user_message, r"(?:amortisman|delta|\\delta)", 0.08, 0.03, 0.2)
        if dep > 1.0:
            dep = max(0.03, min(0.2, dep / 100.0))
        return {"A": 1.0, "alpha": alpha, "s": s_rate, "d_rate": dep}
    if template_id == "edgeworth":
        # Toplam mal miktarları: X=100, Y=100 veya Wx=..., Wy=...
        wx_m = re.search(r"(?:\bW_?x\b|toplam\s+X|\bX\b)\s*=\s*(\d+(?:[.,]\d+)?)", user_message, re.IGNORECASE)
        wy_m = re.search(r"(?:\bW_?y\b|toplam\s+Y|\bY\b)\s*=\s*(\d+(?:[.,]\d+)?)", user_message, re.IGNORECASE)
        Wx = float(wx_m.group(1).replace(",", ".")) if wx_m else 10.0
        Wy = float(wy_m.group(1).replace(",", ".")) if wy_m else (Wx if wx_m else 10.0)
        Wx = max(2.0, min(10000.0, Wx))
        Wy = max(2.0, min(10000.0, Wy))

        # Cobb-Douglas üsleri: U_A = X_A^0.5 Y_A^0.5, U_B = X_B^0.3 Y_B^0.7
        alpha = 0.45
        beta = 0.55
        ua_m = re.search(
            r"U_?A[^\n,;]{0,25}?X(?:_?A)?\s*\^\s*\{?(\d+(?:[.,]\d+)?)\}?[^\n,;]{0,16}?Y(?:_?A)?\s*\^\s*\{?(\d+(?:[.,]\d+)?)\}?",
            user_message,
            re.IGNORECASE,
        )
        if ua_m:
            a1, a2 = float(ua_m.group(1).replace(",", ".")), float(ua_m.group(2).replace(",", "."))
            if a1 > 0 and a2 > 0:
                alpha = max(0.12, min(0.88, round(a1 / (a1 + a2), 4)))
        else:
            alpha = _num_after(user_message, r"(?:\balpha\b|alfa)", 0.45, 0.12, 0.88)

        ub_m = re.search(
            r"U_?B[^\n,;]{0,25}?X(?:_?B)?\s*\^\s*\{?(\d+(?:[.,]\d+)?)\}?[^\n,;]{0,16}?Y(?:_?B)?\s*\^\s*\{?(\d+(?:[.,]\d+)?)\}?",
            user_message,
            re.IGNORECASE,
        )
        if ub_m:
            b1, b2 = float(ub_m.group(1).replace(",", ".")), float(ub_m.group(2).replace(",", "."))
            if b1 > 0 and b2 > 0:
                beta = max(0.12, min(0.88, round(b1 / (b1 + b2), 4)))
        else:
            beta = _num_after(user_message, r"(?:\bbeta\b)", 0.55, 0.12, 0.88)

        # Başlangıç donanımı: ω=(20, 80), omega=(20, 80), w=(20, 80)
        om_m = re.search(
            r"(?:ω|\\omega|omega|donan[ıi]m\w*|\bw\b)\s*(?:=|[:\s])\s*\(?\s*(\d+(?:[.,]\d+)?)\s*[,;]\s*(\d+(?:[.,]\d+)?)\s*\)?",
            user_message,
            re.IGNORECASE,
        )
        if om_m:
            wx_a = float(om_m.group(1).replace(",", "."))
            wy_a = float(om_m.group(2).replace(",", "."))
            wx_a = max(Wx * 0.05, min(Wx * 0.95, wx_a))
            wy_a = max(Wy * 0.05, min(Wy * 0.95, wy_a))
        else:
            wx_a = round(Wx * 0.25, 2)
            wy_a = round(Wy * 0.75, 2)
        return {"Wx": Wx, "Wy": Wy, "alpha": alpha, "beta": beta, "wx_a": wx_a, "wy_a": wy_a}
    if template_id == "monopoly_monopolistic":
        is_monopolistic = bool(re.search(r"(?:monopolc[üu]|monopolistik|monopolistic|tekelci\s+rekabet)", low))
        long_run_only = bool(
            re.search(r"uzun\s+d[öo]nem|te[ğg]et\s+denge|s[ıi]f[ıi]r\s+(?:ekonomik\s+)?k[âa]r", low)
            and not re.search(r"k[ıi]sa\s+d[öo]nem|s[üu]per\s*normal|rant|k[âa]r\s+alan", low)
        )
        # TC(Q) = F + c1*Q + c2*Q^2 -> U-şekilli ATC = F/Q + c1 + c2*Q ve artan MC = c1 + 2*c2*Q
        a_val = _num_after(user_message, r"(?:talep\s+kesim\w*|\ba\s*=)", 78.0, 62.0, 95.0)
        b_val = _num_after(user_message, r"(?:talep\s+eğim\w*|\bb\s*=)", 4.5, 3.0, 6.0)
        f_val = _num_after(user_message, r"(?:sabit\s+maliyet|\bF\s*=)", 121.5, 70.0, 155.0)
        return {
            "a": a_val,
            "b": b_val,
            "F": f_val,
            "c1": 6.0,
            "c2": 1.5,
            "is_monopolistic": is_monopolistic,
            "long_run": long_run_only,
            "q_lr": 6.0,
        }
    if template_id == "welfare_tax":
        styles = extract_custom_style_directives(user_message)
        has_tax = bool(
            re.search(
                r"(?:vergi|dara\s+kayb|[öo]l[üu]\s+y[üu]k|deadweight|dwl|yans[ıi]ma|tavan\s+fiyat|taban\s+fiyat)",
                low,
            )
        )
        tax_val = _num_after(user_message, r"(?:vergi|t\s*=|miktar\s+vergisi)", 20.0 if has_tax else 0.0, 0.0, 45.0)
        if has_tax and tax_val <= 0.0:
            tax_val = 20.0
        return {
            "a": 100.0,
            "b": 1.0,
            "c": 10.0,
            "d": 0.8,
            "tax": tax_val,
            "cs_color": styles.get("cs_color", "#3B82F6"),
            "ps_color": styles.get("ps_color", "#10B981"),
            "tax_color": styles.get("tax_color", "#F59E0B"),
            "dwl_color": styles.get("dwl_color", "#EC4899" if "pembe" in low else "#EF4444"),
        }
    if template_id == "laffer":
        t_opt = _num_after(user_message, r"(?:optimum|optimal|t\*|vergi\s+oran)", 50.0, 25.0, 75.0)
        if t_opt > 1.0:
            t_opt = t_opt / 100.0
        k_val = round((1.0 / t_opt) - 1.0, 4)
        return {"A": 400.0, "k": k_val, "t_opt": round(t_opt, 4)}
    if template_id == "lorenz":
        styles = extract_custom_style_directives(user_message)
        k_val = _num_after(user_message, r"(?:k\s*=|e[ğg]rilik)", 2.4, 1.3, 5.0)
        return {"k": k_val, "gini_color": styles.get("gini_color", "#6366F1")}
    if template_id == "cournot_nash":
        a_val = _num_after(user_message, r"(?:\ba\s*=|talep\s+kesi[şs]im)", 120.0, 40.0, 500.0)
        b_val = _num_after(user_message, r"(?:\bb\s*=|e[ğg]im)", 2.0, 0.5, 10.0)
        c_val = _num_after(user_message, r"(?:\bc\s*=|mc\s*=|marjinal\s+maliyet)", 30.0, 0.0, a_val * 0.7)
        return {"a": a_val, "b": b_val, "c": c_val}
    if template_id == "lac_envelope":
        q_mes = _num_after(user_message, r"(?:me[öo]|minimum\s+etkin|q_?mes)", 50.0, 25.0, 200.0)
        c_min = _num_after(user_message, r"(?:min\s+maliyet|c_?0|lac_?min)", 20.0, 8.0, 100.0)
        return {"q_mes": q_mes, "c_min": c_min, "k_lac": 0.015, "a_sac": 0.055}
    raise ValueError(f"Bilinmeyen şablon: {template_id}")


def verify_template_with_sympy(template_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Eğim, dışbükeylik/içbükeylik ve denge köklerini SymPy ile mekanik olarak doğrular."""
    if template_id == "phillips":
        u = sp.Symbol("u", positive=True)
        u_n, pi_e, gamma = sp.Float(params["u_n"]), sp.Float(params["pi_e"]), sp.Float(params["gamma"])
        pi_expr = pi_e + gamma * (1 / u - 1 / u_n)
        d1 = float(sp.diff(pi_expr, u).subs(u, u_n))
        d2 = float(sp.diff(pi_expr, u, 2).subs(u, u_n))
        at_nairu = float(pi_expr.subs(u, u_n))
        if not (d1 < 0 and d2 > 0 and abs(at_nairu - float(pi_e)) < 1e-6):
            raise AssertionError("Phillips SymPy eğim/dışbükeylik doğrulaması başarısız!")
        roots0 = [float(r) for r in sp.solve(sp.Eq(pi_expr, 0), u) if r.is_real and float(r) > 0]
        return {"verified": True, "d1": round(d1, 4), "d2": round(d2, 4), "u_zero": round(roots0[0], 2) if roots0 else None}

    if template_id == "islm":
        Y = sp.Symbol("Y", positive=True)
        r_is = sp.Float(params["a_is"]) - sp.Float(params["b_is"]) * Y
        r_lm = sp.Float(params["a_lm"]) + sp.Float(params["b_lm"]) * Y
        if not (float(sp.diff(r_is, Y)) < 0 and float(sp.diff(r_lm, Y)) > 0):
            raise AssertionError("IS-LM SymPy eğim doğrulaması başarısız!")
        y_star = float(sp.solve(sp.Eq(r_is, r_lm), Y)[0])
        r_star = float(r_is.subs(Y, y_star))
        if not (y_star > 0 and r_star > 0):
            raise AssertionError("IS-LM pozitif denge doğrulaması başarısız!")
        return {"verified": True, "Y_star": round(y_star, 2), "r_star": round(r_star, 2)}

    if template_id == "adas":
        Y = sp.Symbol("Y", positive=True)
        Yp, Pe, eta = sp.Float(params["Y_p"]), sp.Float(params["P_e"]), sp.Float(params["eta"])
        A_ad = Pe * (Yp ** eta)
        p_ad = A_ad / (Y ** eta)
        p_sras = Pe + sp.Float(params["kappa"]) * (Y - Yp) + sp.Float(params["c"]) * ((Y - Yp) ** 2)
        if not (float(sp.diff(p_ad, Y).subs(Y, Yp)) < 0 and float(sp.diff(p_ad, Y, 2).subs(Y, Yp)) > 0):
            raise AssertionError("AD SymPy negatif eğim/dışbükeylik doğrulaması başarısız!")
        if not (float(sp.diff(p_sras, Y).subs(Y, Yp)) > 0 and float(sp.diff(p_sras, Y, 2).subs(Y, Yp)) > 0):
            raise AssertionError("SRAS SymPy pozitif eğim doğrulaması başarısız!")
        return {"verified": True, "Y_star": float(Yp), "P_star": float(Pe), "A_ad": float(A_ad)}

    if template_id == "solow":
        k = sp.Symbol("k", positive=True)
        A, al, s_r, d_r = sp.Float(params["A"]), sp.Float(params["alpha"]), sp.Float(params["s"]), sp.Float(params["d_rate"])
        y_expr = A * (k ** al)
        if not (float(sp.diff(y_expr, k).subs(k, 1)) > 0 and float(sp.diff(y_expr, k, 2).subs(k, 1)) < 0):
            raise AssertionError("Solow üretim fonksiyonu içbükeylik (Inada) doğrulaması başarısız!")
        k_star = float(((s_r * A) / d_r) ** (1 / (1 - al)))
        y_star = float(y_expr.subs(k, k_star))
        i_star = float(s_r * y_star)
        return {"verified": True, "k_star": round(k_star, 3), "y_star": round(y_star, 3), "i_star": round(i_star, 3)}

    if template_id == "edgeworth":
        x, y = sp.symbols("x y", positive=True)
        Wx, Wy = sp.Float(params["Wx"]), sp.Float(params["Wy"])
        al, be = sp.Float(params["alpha"]), sp.Float(params["beta"])
        wx_a, wy_a = sp.Float(params["wx_a"]), sp.Float(params["wy_a"])
        u0 = (wx_a ** al) * (wy_a ** (1 - al))
        y_ic = (u0 / (x ** al)) ** (1 / (1 - al))
        if not (float(sp.diff(y_ic, x).subs(x, wx_a)) < 0 and float(sp.diff(y_ic, x, 2).subs(x, wx_a)) > 0):
            raise AssertionError("Edgeworth farksızlık eğrisi dışbükeylik doğrulaması başarısız!")
        mrs_a = (al * y) / ((1 - al) * x)
        mrs_b = (be * (Wy - y)) / ((1 - be) * (Wx - x))
        cc_expr = sp.simplify(sp.solve(sp.Eq(mrs_a, mrs_b), y)[0])
        # Walrasgil denge (py = 1 normalizasyonu)
        px = float((al * wy_a + be * (Wy - wy_a)) / ((1 - al) * wx_a + (1 - be) * (Wx - wx_a)))
        x_eq = float(al * (px * wx_a + wy_a) / px)
        y_eq = float((1 - al) * (px * wx_a + wy_a))
        if not (0 < x_eq < float(Wx) and 0 < y_eq < float(Wy)):
            raise AssertionError("Edgeworth iç Walrasgil denge doğrulaması başarısız!")
        return {"verified": True, "px_py": round(px, 4), "x_eq": round(x_eq, 3), "y_eq": round(y_eq, 3), "cc_formula": str(cc_expr)}

    if template_id == "monopoly_monopolistic":
        Q = sp.Symbol("Q", positive=True)
        a_d, b_d = sp.Float(params["a"]), sp.Float(params["b"])
        F_c, c1, c2 = sp.Float(params["F"]), sp.Float(params["c1"]), sp.Float(params["c2"])

        tc_expr = F_c + c1 * Q + c2 * (Q ** 2)
        atc_expr = tc_expr / Q
        mc_expr = sp.diff(tc_expr, Q)

        # 1) U-şekilli ATC ve tam minimum noktasından kesen artan MC doğrulaması
        q_min_roots = [float(r) for r in sp.solve(sp.Eq(sp.diff(atc_expr, Q), 0), Q) if r.is_real and float(r) > 0]
        if not q_min_roots:
            raise AssertionError("U-şekilli ATC için pozitif minimum noktası bulunamadı!")
        q_min = q_min_roots[0]
        d_atc_at_min = float(sp.diff(atc_expr, Q).subs(Q, q_min))
        d2_atc_at_min = float(sp.diff(atc_expr, Q, 2).subs(Q, q_min))
        atc_min_val = float(atc_expr.subs(Q, q_min))
        mc_at_min = float(mc_expr.subs(Q, q_min))
        d_mc = float(sp.diff(mc_expr, Q))
        if not (abs(d_atc_at_min) < 1e-6 and d2_atc_at_min > 0 and d_mc > 0 and abs(mc_at_min - atc_min_val) < 1e-6):
            raise AssertionError("SymPy ATC minimum / artan MC kesişim doğrulaması başarısız!")

        if params.get("long_run"):
            # Uzun dönem Chamberlin teğet dengesi: P_lr'(Q_lr) == ATC'(Q_lr), P_lr(Q_lr) == ATC(Q_lr), MR_lr == MC
            q_lr = float(params["q_lr"])
            slope_atc = float(sp.diff(atc_expr, Q).subs(Q, q_lr))
            if slope_atc >= 0:
                raise AssertionError("Uzun dönem teğet denge ATC'nin azalan kolunda (Q_lr < Q_min) olmalıdır!")
            b_lr = -slope_atc
            p_lr_star = float(atc_expr.subs(Q, q_lr))
            a_lr = p_lr_star + b_lr * q_lr
            p_expr = sp.Float(a_lr) - sp.Float(b_lr) * Q
            mr_expr = sp.diff(p_expr * Q, Q)
            mr_val = float(mr_expr.subs(Q, q_lr))
            mc_val = float(mc_expr.subs(Q, q_lr))
            if abs(mr_val - mc_val) > 1e-5:
                raise AssertionError("Uzun dönem MR = MC doğrulaması başarısız!")
            q_comp = float(sp.solve(sp.Eq(p_expr, mc_expr), Q)[0])
            p_comp = float(p_expr.subs(Q, q_comp))
            dwl = 0.5 * (p_lr_star - mc_val) * (q_comp - q_lr)
            return {
                "verified": True,
                "mode": "long_run",
                "a_eff": round(a_lr, 4),
                "b_eff": round(b_lr, 4),
                "Q_star": round(q_lr, 3),
                "P_star": round(p_lr_star, 3),
                "ATC_star": round(p_lr_star, 3),
                "MC_star": round(mc_val, 3),
                "MR_star": round(mr_val, 3),
                "Q_min": round(q_min, 3),
                "ATC_min": round(atc_min_val, 3),
                "Q_comp": round(q_comp, 3),
                "P_comp": round(p_comp, 3),
                "profit": 0.0,
                "dwl": round(dwl, 3),
            }

        # 2) Kısa dönem MR(Q*) = MC(Q*) ve P* > ATC(Q*) süper normal kâr / rant doğrulaması
        p_expr = a_d - b_d * Q
        mr_expr = sp.diff(p_expr * Q, Q)
        q_star = float(sp.solve(sp.Eq(mr_expr, mc_expr), Q)[0])
        mr_star = float(mr_expr.subs(Q, q_star))
        mc_star = float(mc_expr.subs(Q, q_star))
        p_star = float(p_expr.subs(Q, q_star))
        atc_star = float(atc_expr.subs(Q, q_star))
        if not (q_star > 0 and abs(mr_star - mc_star) < 1e-6 and p_star > atc_star):
            raise AssertionError("Kısa dönem MR(Q*)=MC(Q*) veya P* > ATC(Q*) doğrulaması başarısız!")

        q_comp = float(sp.solve(sp.Eq(p_expr, mc_expr), Q)[0])
        p_comp = float(p_expr.subs(Q, q_comp))
        if not (q_comp > q_star and p_star > p_comp > mc_star):
            raise AssertionError("Ölü yük (DWL) üçgeni geometri sıralaması doğrulanamadı!")

        profit = (p_star - atc_star) * q_star
        dwl = 0.5 * (p_star - mc_star) * (q_comp - q_star)
        return {
            "verified": True,
            "mode": "short_run",
            "a_eff": float(a_d),
            "b_eff": float(b_d),
            "Q_star": round(q_star, 3),
            "P_star": round(p_star, 3),
            "ATC_star": round(atc_star, 3),
            "MC_star": round(mc_star, 3),
            "MR_star": round(mr_star, 3),
            "Q_min": round(q_min, 3),
            "ATC_min": round(atc_min_val, 3),
            "Q_comp": round(q_comp, 3),
            "P_comp": round(p_comp, 3),
            "profit": round(profit, 3),
            "dwl": round(dwl, 3),
        }

    if template_id == "welfare_tax":
        Q = sp.Symbol("Q", positive=True)
        a, b, c, d, tax = (
            sp.Float(params["a"]),
            sp.Float(params["b"]),
            sp.Float(params["c"]),
            sp.Float(params["d"]),
            sp.Float(params["tax"]),
        )
        P_d = a - b * Q
        P_s = c + d * Q
        q_star = float(sp.solve(sp.Eq(P_d, P_s), Q)[0])
        p_star = float(P_d.subs(Q, q_star))
        q_t = float(sp.solve(sp.Eq(P_d, P_s + tax), Q)[0]) if float(tax) > 0 else q_star
        p_c = float(P_d.subs(Q, q_t))
        p_p = float(P_s.subs(Q, q_t))
        cs = 0.5 * (float(a) - p_c) * q_t
        ps = 0.5 * (p_p - float(c)) * q_t
        tax_rev = float(tax) * q_t
        dwl = 0.5 * float(tax) * (q_star - q_t)
        if not (q_star > 0 and p_star > 0 and q_t > 0 and dwl >= 0):
            raise AssertionError("Refah/Vergi/Dara Kaybı SymPy denge doğrulaması başarısız!")
        return {
            "verified": True,
            "Q_star": round(q_star, 2),
            "P_star": round(p_star, 2),
            "Q_t": round(q_t, 2),
            "P_c": round(p_c, 2),
            "P_p": round(p_p, 2),
            "CS": round(cs, 2),
            "PS": round(ps, 2),
            "tax_rev": round(tax_rev, 2),
            "DWL": round(dwl, 2),
        }

    if template_id == "laffer":
        t = sp.Symbol("t", positive=True)
        A, k = sp.Float(params["A"]), sp.Float(params["k"])
        R = A * t * ((1 - t) ** k)
        dR = sp.diff(R, t)
        d2R = sp.diff(R, t, 2)
        t_star = 1.0 / (1.0 + float(k))
        d1_at_opt = float(dR.subs(t, t_star))
        d2_at_opt = float(d2R.subs(t, t_star))
        r_max = float(R.subs(t, t_star))
        if not (abs(d1_at_opt) < 1e-4 and d2_at_opt < 0 and r_max > 0):
            raise AssertionError("Laffer Eğrisi SymPy maksimum/içbükeylik doğrulaması başarısız!")
        return {"verified": True, "t_star_pct": round(t_star * 100.0, 1), "R_max": round(r_max, 2), "d2": round(d2_at_opt, 3)}

    if template_id == "lorenz":
        p = sp.Symbol("p", positive=True)
        k = sp.Float(params["k"])
        L_expr = p ** k
        area_under = float(sp.integrate(L_expr, (p, 0, 1)))
        gini = 1.0 - 2.0 * area_under
        if not (0.0 < gini < 1.0):
            raise AssertionError("Lorenz/Gini SymPy integral doğrulaması başarısız!")
        return {"verified": True, "gini": round(gini, 4), "k": round(float(k), 2)}

    if template_id == "cournot_nash":
        q1, q2 = sp.symbols("q1 q2", positive=True)
        a_v, b_v, c_v = sp.Float(params["a"]), sp.Float(params["b"]), sp.Float(params["c"])
        P = a_v - b_v * (q1 + q2)
        pi1 = (P - c_v) * q1
        pi2 = (P - c_v) * q2
        foc1 = sp.diff(pi1, q1)
        foc2 = sp.diff(pi2, q2)
        soc1 = float(sp.diff(pi1, q1, 2))
        soc2 = float(sp.diff(pi2, q2, 2))
        sol = sp.solve([foc1, foc2], (q1, q2), dict=True)
        if not sol:
            raise AssertionError("Cournot-Nash SymPy çözümü bulunamadı!")
        q1_s = float(sol[0][q1])
        q2_s = float(sol[0][q2])
        p_s = float(P.subs({q1: q1_s, q2: q2_s}))
        pi_s = float(pi1.subs({q1: q1_s, q2: q2_s}))
        q_monop = float((a_v - c_v) / (2.0 * b_v))
        q_comp = float((a_v - c_v) / b_v)
        if not (q1_s > 0 and q2_s > 0 and p_s > float(c_v) and soc1 < 0 and soc2 < 0 and q_monop < q_comp):
            raise AssertionError("Cournot-Nash SymPy kâr maksimizasyonu/stabilite doğrulaması başarısız!")
        return {
            "verified": True,
            "q1_star": round(q1_s, 2),
            "q2_star": round(q2_s, 2),
            "P_star": round(p_s, 2),
            "pi_star": round(pi_s, 2),
            "q_monop": round(q_monop, 2),
            "q_comp": round(q_comp, 2),
        }

    if template_id == "lac_envelope":
        Q = sp.Symbol("Q", real=True)
        q_mes = sp.Float(params["q_mes"])
        c_min = sp.Float(params["c_min"])
        k_lac = sp.Float(params["k_lac"])
        a_sac = sp.Float(params["a_sac"])
        lac_expr = c_min + k_lac * ((Q - q_mes) ** 2)
        d_lac = sp.diff(lac_expr, Q)
        d2_lac = float(sp.diff(lac_expr, Q, 2))
        if not (abs(float(d_lac.subs(Q, q_mes))) < 1e-6 and d2_lac > 0 and float(a_sac) > float(k_lac)):
            raise AssertionError("LAC zarf eğrisi konvekslik/MEÖ doğrulaması başarısız!")

        step = float(q_mes) * 0.30
        plant_qs = [round(float(q_mes) + m * step, 2) for m in (-2, -1, 0, 1, 2)]
        tangency_pts = []
        for qi in plant_qs:
            lac_qi = float(lac_expr.subs(Q, qi))
            slope_qi = float(d_lac.subs(Q, qi))
            sac_i = sp.Float(lac_qi) + sp.Float(slope_qi) * (Q - sp.Float(qi)) + a_sac * ((Q - sp.Float(qi)) ** 2)
            # Teğetlik ve alt zarf garantisi: SAC_i(qi) == LAC(qi) ve SAC_i'(qi) == LAC'(qi)
            if abs(float(sac_i.subs(Q, qi)) - lac_qi) > 1e-6:
                raise AssertionError(f"SAC({qi}) teğetlik değer doğrulaması başarısız!")
            if abs(float(sp.diff(sac_i, Q).subs(Q, qi)) - slope_qi) > 1e-6:
                raise AssertionError(f"SAC({qi}) teğetlik eğim doğrulaması başarısız!")
            tangency_pts.append((qi, round(lac_qi, 2), round(slope_qi, 4)))
        return {
            "verified": True,
            "q_mes": round(float(q_mes), 2),
            "c_min": round(float(c_min), 2),
            "tangency_pts": tangency_pts,
        }

    raise ValueError(f"Bilinmeyen şablon: {template_id}")


def build_template_matplotlib_code(template_id: str, params: Dict[str, Any], proof: Dict[str, Any]) -> str:
    hdr = (
        "import numpy as np\nimport matplotlib.pyplot as plt\n"
        "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.1})\n"
        "fig, ax = plt.subplots(figsize=(8.8, 5.6), dpi=180, facecolor='#FFFFFF')\n"
        "ax.set_facecolor('#FFFFFF')\n"
        "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
        "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
    )
    if template_id == "phillips":
        u_n, pi_e, g, pi_e2, sh = params["u_n"], params["pi_e"], params["gamma"], params["pi_e2"], params["shift"]
        u0 = proof.get("u_zero")
        extra = (
            f"pi2 = {pi_e2} + {g} * (1.0 / u - 1.0 / {u_n})\n"
            f"ax.plot(u, np.where(pi2 <= y_hi - 0.6, pi2, np.nan), '--', color='#DC2626', lw=2.1, label=r'SRPC$_2$ ($\\pi^e={pi_e2:.1f}$%)')\n"
            f"ax.scatter([{u_n}], [{pi_e2}], color='#DC2626', s=52, zorder=5)\n"
            if sh else ""
        )
        zero_line = (
            f"ax.scatter([{u0:.2f}], [0.0], color='#B45309', s=46, zorder=5)\n"
            if (u0 is not None and 1.8 <= u0 <= 11.2) else ""
        )
        return hdr + (
            f"u = np.linspace(1.8, 11.5, 450)\n"
            f"pi = {pi_e} + {g} * (1.0 / u - 1.0 / {u_n})\n"
            f"y_lo, y_hi = min(-1.5, float(np.min(pi)) - 1.0), {pi_e2 if sh else pi_e} + 8.5\n"
            f"ax.plot(u, np.where(pi <= y_hi - 0.6, pi, np.nan), color='#1D4ED8', lw=2.6, label=r'Kısa Dönem Phillips (SRPC, $\\pi^e={pi_e:.1f}$%)')\n"
            f"ax.axvline({u_n}, color='#0F766E', lw=2.2, label=r'Uzun Dönem Phillips (LRPC, $u_n={u_n:.1f}$%)')\n"
            f"ax.axhline(0.0, color='#64748B', lw=0.9, ls='-')\n"
            f"ax.plot([1.4, {u_n}], [{pi_e}, {pi_e}], ':', color='#475569', lw=1.2)\n"
            f"ax.scatter([{u_n}], [{pi_e}], color='#0F172A', s=60, zorder=6)\n"
            f"ax.annotate('E₀ (uₙ={u_n:.1f}%, π={pi_e:.1f}%)', xy=({u_n}, {pi_e}), xytext=(max(1.65, {u_n}-2.85), {pi_e}-2.15),\n"
            f"            fontsize=10, fontweight='bold', color='#0F172A', arrowprops=dict(arrowstyle='->', color='#334155', lw=1.2))\n"
            + extra + zero_line +
            f"ax.set_xlim(1.4, 11.8)\nax.set_ylim(y_lo, y_hi)\n"
            f"ax.set_xlabel('İşsizlik Oranı u (%)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            f"ax.set_ylabel('Enflasyon Oranı π (%)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            f"ax.set_title('Phillips Eğrisi ve Doğal İşsizlik Dengesi (NAIRU)', fontsize=13.5, fontweight='bold', color='#0F172A', pad=12)\n"
            f"ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=9.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Phillips dπ/du={proof['d1']} < 0, d²π/du²={proof['d2']} > 0, NAIRU u_n={u_n}%, π^e={pi_e}%')\n"
        )

    if template_id == "islm":
        a_is, b_is, a_lm, b_lm, sh = params["a_is"], params["b_is"], params["a_lm"], params["b_lm"], params["shift"]
        Ys, rs = proof["Y_star"], proof["r_star"]
        sh_code = ""
        if sh in ("is_right", "is_left"):
            da = 1.8 if sh == "is_right" else -1.8
            y2 = round((a_is + da - a_lm) / (b_is + b_lm), 2)
            r2 = round(a_lm + b_lm * y2, 2)
            sh_code = (
                f"ax.plot(Y, {a_is + da} - {b_is}*Y, '--', color='#DC2626', lw=2.2, label='IS\\' (Politika Kayması)')\n"
                f"ax.scatter([{y2}], [{r2}], color='#DC2626', s=55, zorder=6)\n"
                f"ax.annotate('E1 (Y={y2:.0f}, r={r2:.1f}%)', xy=({y2}, {r2}), xytext=({y2}+8, {r2}+1.1), fontsize=9.8, color='#DC2626', fontweight='bold', arrowprops=dict(arrowstyle='->', color='#DC2626', lw=1.1))\n"
            )
        elif sh in ("lm_right", "lm_left"):
            da = -1.4 if sh == "lm_right" else 1.4
            y2 = round((a_is - (a_lm + da)) / (b_is + b_lm), 2)
            r2 = round(a_is - b_is * y2, 2)
            sh_code = (
                f"ax.plot(Y, {a_lm + da} + {b_lm}*Y, '--', color='#059669', lw=2.2, label='LM\\' (Para Politikası)')\n"
                f"ax.scatter([{y2}], [{r2}], color='#059669', s=55, zorder=6)\n"
                f"ax.annotate('E1 (Y={y2:.0f}, r={r2:.1f}%)', xy=({y2}, {r2}), xytext=({y2}+8, {r2}-1.4), fontsize=9.8, color='#059669', fontweight='bold', arrowprops=dict(arrowstyle='->', color='#059669', lw=1.1))\n"
            )
        return hdr + (
            f"Y = np.linspace(20, 175, 400)\n"
            f"ax.plot(Y, {a_is} - {b_is}*Y, color='#1D4ED8', lw=2.6, label='IS Eğrisi (Mal Piyasası)')\n"
            f"ax.plot(Y, {a_lm} + {b_lm}*Y, color='#B45309', lw=2.6, label='LM Eğrisi (Para Piyasası)')\n"
            f"ax.plot([20, {Ys}], [{rs}, {rs}], ':', color='#64748B', lw=1.1)\n"
            f"ax.plot([{Ys}, {Ys}], [0, {rs}], ':', color='#64748B', lw=1.1)\n"
            f"ax.scatter([{Ys}], [{rs}], color='#0F172A', s=60, zorder=6)\n"
            f"ax.annotate('E0 (Y*={Ys:.0f}, r*={rs:.1f}%)', xy=({Ys}, {rs}), xytext=({Ys}-36, {rs}+1.6), fontsize=10, fontweight='bold', color='#0F172A', arrowprops=dict(arrowstyle='->', color='#334155', lw=1.2))\n"
            + sh_code +
            "ax.set_xlim(20, 180)\nax.set_ylim(0, 12.5)\n"
            "ax.set_xlabel('Reel Gelir / Çıktı (Y)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Reel Faiz Oranı r (%)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('IS-LM Makroekonomik Denge Modeli', fontsize=13.5, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=9.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: IS-LM Denge Y*={Ys}, r*={rs}%')\n"
        )

    if template_id == "adas":
        Yp, Pe, eta, kap, c_v, sh = params["Y_p"], params["P_e"], params["eta"], params["kappa"], params["c"], params["shift"]
        A_ad = proof["A_ad"]
        sh_code = ""
        if sh == "sras_up":
            sh_code = f"ax.plot(Y, {Pe}+14 + {kap}*(Y-{Yp}) + {c_v}*(Y-{Yp})**2, '--', color='#DC2626', lw=2.1, label='SRAS\\' (Arz Şoku)')\n"
        elif sh in ("ad_right", "ad_left"):
            mult = 1.14 if sh == "ad_right" else 0.88
            sh_code = f"ax.plot(Y, ({A_ad * mult})/(Y**{eta}), '--', color='#7C3AED', lw=2.1, label='AD\\' (Talep Kayması)')\n"
        return hdr + (
            f"Y = np.linspace(60, 145, 400)\n"
            f"P_ad = {A_ad} / (Y ** {eta})\n"
            f"P_sras = {Pe} + {kap}*(Y - {Yp}) + {c_v}*((Y - {Yp})**2)\n"
            f"ax.plot(Y, P_ad, color='#1D4ED8', lw=2.6, label='Toplam Talep (AD)')\n"
            f"ax.plot(Y, P_sras, color='#B45309', lw=2.6, label='Kısa Dönem Toplam Arz (SRAS)')\n"
            f"ax.axvline({Yp}, color='#0F766E', lw=2.3, label='Uzun Dönem Toplam Arz (LRAS, Yp)')\n"
            f"ax.plot([60, {Yp}], [{Pe}, {Pe}], ':', color='#64748B', lw=1.1)\n"
            f"ax.scatter([{Yp}], [{Pe}], color='#0F172A', s=62, zorder=6)\n"
            f"ax.annotate('E0 (Yp={Yp:.0f}, P*={Pe:.0f})', xy=({Yp}, {Pe}), xytext=({Yp}+8, {Pe}-18), fontsize=10, fontweight='bold', color='#0F172A', arrowprops=dict(arrowstyle='->', color='#334155', lw=1.2))\n"
            + sh_code +
            "ax.set_xlim(60, 150)\nax.set_ylim(60, 165)\n"
            "ax.set_xlabel('Reel Çıktı (Y)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Fiyatlar Genel Düzeyi (P)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('AD-AS Toplam Talep ve Toplam Arz Dengesi', fontsize=13.5, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=9.6)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: AD-AS Uzun Dönem Denge Yp={Yp}, P*={Pe}')\n"
        )

    if template_id == "solow":
        A, al, s_r, d_r = params["A"], params["alpha"], params["s"], params["d_rate"]
        ks, ys, ist = proof["k_star"], proof["y_star"], proof["i_star"]
        kmax = round(ks * 1.75, 2)
        ymax = round(A * (kmax ** al) * 1.18, 2)
        return hdr + (
            f"k = np.linspace(0.0, {kmax}, 450)\n"
            f"y = {A} * (k ** {al})\ni_inv = {s_r} * y\ndep = {d_r} * k\n"
            f"ax.plot(k, y, color='#1D4ED8', lw=2.5, label=r'Üretim $y = f(k) = k^{{{al:.2f}}}$')\n"
            f"ax.plot(k, i_inv, color='#059669', lw=2.5, label=r'Yatırım $s \\cdot f(k)$ ($s={s_r:.2f}$)')\n"
            f"ax.plot(k, dep, color='#DC2626', lw=2.3, label=r'Başabaş Yatırım $\\delta k$ ($\\delta={d_r:.2f}$)')\n"
            f"ax.plot([{ks}, {ks}], [0, {ys}], ':', color='#475569', lw=1.2)\n"
            f"ax.scatter([{ks}, {ks}], [{ist}, {ys}], color='#0F172A', s=56, zorder=6)\n"
            f"ax.annotate('E* (k*={ks:.2f}, i*={ist:.2f})', xy=({ks}, {ist}), xytext=({ks}+0.18*{kmax}, {ist}*0.72), fontsize=9.8, fontweight='bold', color='#0F172A', arrowprops=dict(arrowstyle='->', color='#334155', lw=1.2))\n"
            f"ax.annotate('y*={ys:.2f}', xy=({ks}, {ys}), xytext=({ks}-0.24*{kmax}, {ys}+0.09*{ymax}), fontsize=9.8, fontweight='bold', color='#1D4ED8', arrowprops=dict(arrowstyle='->', color='#1D4ED8', lw=1.1))\n"
            f"ax.set_xlim(0, {kmax})\nax.set_ylim(0, {ymax})\n"
            "ax.set_xlabel('İşçi Başına Sermaye (k)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('İşçi Başına Çıktı ve Yatırım (y, i)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('Solow-Swan Büyüme Modeli ve Kararlı Durum Dengesi', fontsize=13.5, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper left', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=9.6)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Solow Kararlı Durum k*={ks}, y*={ys}, i*={ist}')\n"
        )

    if template_id == "edgeworth":
        Wx, Wy, al, be, wxa, wya = params["Wx"], params["Wy"], params["alpha"], params["beta"], params["wx_a"], params["wy_a"]
        xe, ye, px = proof["x_eq"], proof["y_eq"], proof["px_py"]
        # Orantılı ve kutu içine kilitli etiket konumları
        wx_tx = round(min(Wx * 0.80, max(Wx * 0.10, wxa + (0.09 * Wx if wxa < Wx * 0.65 else -0.22 * Wx))), 2)
        wy_ty = round(min(Wy * 0.90, max(Wy * 0.12, wya + (0.08 * Wy if wya < Wy * 0.80 else -0.12 * Wy))), 2)
        ex_tx = round(min(Wx * 0.78, max(Wx * 0.12, xe + (0.10 * Wx if xe < Wx * 0.62 else -0.24 * Wx))), 2)
        ey_ty = round(min(Wy * 0.88, max(Wy * 0.14, ye - (0.14 * Wy if ye > Wy * 0.28 else -0.14 * Wy))), 2)
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(8.2, 7.2), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            f"Wx, Wy, al, be = {Wx}, {Wy}, {al}, {be}\n"
            "eps_x = Wx * 0.012\n"
            "x = np.linspace(eps_x, Wx - eps_x, 600)\n"
            "y_cc = (be * (1 - al) * Wy * x) / (al * (1 - be) * (Wx - x) + be * (1 - al) * x)\n"
            "ax.plot(x, y_cc, color='#0F766E', lw=2.8, zorder=4, label='Pareto Sözleşme Eğrisi (CC)')\n"
            # Başlangıç donanımı farksızlık eğrileri & Çekirdek (Core) merceği
            f"ua_w = ({wxa} ** al) * ({wya} ** (1 - al))\n"
            f"ub_w = ((Wx - {wxa}) ** be) * ((Wy - {wya}) ** (1 - be))\n"
            "ya_w = (ua_w / (x ** al)) ** (1.0 / (1 - al))\n"
            "yb_w = Wy - (ub_w / ((Wx - x) ** be)) ** (1.0 / (1 - be))\n"
            "in_lens = (ya_w <= yb_w) & (ya_w >= 0) & (yb_w <= Wy)\n"
            "ax.fill_between(x, ya_w, yb_w, where=in_lens, color='#10B981', alpha=0.18, zorder=2, label='Çekirdek (Core) / Pareto İyileşme Merceği')\n"
            "ax.plot(x, np.where((ya_w >= 0) & (ya_w <= Wy), ya_w, np.nan), ls=':', color='#1D4ED8', lw=1.9, label=r'$U_A(\\omega)$ (Başlangıç)')\n"
            "ax.plot(x, np.where((yb_w >= 0) & (yb_w <= Wy), yb_w, np.nan), ls=':', color='#DC2626', lw=1.9, label=r'$U_B(\\omega)$ (Başlangıç)')\n"
            # Walrasgil denge farksızlık eğrileri
            f"ua_e = ({xe} ** al) * ({ye} ** (1 - al))\n"
            f"ub_e = ((Wx - {xe}) ** be) * ((Wy - {ye}) ** (1 - be))\n"
            "ya_e = (ua_e / (x ** al)) ** (1.0 / (1 - al))\n"
            "yb_e = Wy - (ub_e / ((Wx - x) ** be)) ** (1.0 / (1 - be))\n"
            "ax.plot(x, np.where((ya_e >= 0) & (ya_e <= Wy), ya_e, np.nan), ls='-', color='#1D4ED8', lw=2.1, label=r'$U_A^*$ (Denge)')\n"
            "ax.plot(x, np.where((yb_e >= 0) & (yb_e <= Wy), yb_e, np.nan), ls='-', color='#DC2626', lw=2.1, label=r'$U_B^*$ (Denge)')\n"
            f"y_bud = {wya} - {px} * (x - {wxa})\n"
            f"ax.plot(x, np.where((y_bud >= 0) & (y_bud <= Wy), y_bud, np.nan), '--', color='#475569', lw=1.7, label='Bütçe Doğrusu ($p_x/p_y={px:.2f}$)')\n"
            f"ax.scatter([{wxa}], [{wya}], color='#D97706', s=76, zorder=6, edgecolor='#FFFFFF', lw=1.3)\n"
            f"ax.annotate('ω ({wxa:.1f}, {wya:.1f})', xy=({wxa}, {wya}), xytext=({wx_tx}, {wy_ty}), fontsize=9.2, fontweight='bold', color='#92400E', bbox=dict(boxstyle='round,pad=0.25', facecolor='#FFFBEB', edgecolor='#D97706', alpha=0.95), arrowprops=dict(arrowstyle='->', color='#D97706', lw=1.2))\n"
            f"ax.scatter([{xe}], [{ye}], color='#0F172A', s=82, zorder=7, edgecolor='#FFFFFF', lw=1.4)\n"
            f"ax.annotate('E* ({xe:.1f}, {ye:.1f})', xy=({xe}, {ye}), xytext=({ex_tx}, {ey_ty}), fontsize=9.4, fontweight='bold', color='#0F172A', bbox=dict(boxstyle='round,pad=0.28', facecolor='#F0FDF4', edgecolor='#0F766E', alpha=0.96), arrowprops=dict(arrowstyle='->', color='#0F766E', lw=1.3))\n"
            "ax.set_xlim(0, Wx)\nax.set_ylim(0, Wy)\n"
            "ax.grid(True, linestyle=':', linewidth=0.55, color='#CBD5E1')\n"
            "ax.set_xlabel('A Tüketicisi X Malı ($x_A$)', fontsize=10.8, fontweight='bold', color='#1D4ED8')\n"
            "ax.set_ylabel('A Tüketicisi Y Malı ($y_A$)', fontsize=10.8, fontweight='bold', color='#1D4ED8')\n"
            # B tüketicisi ters üst ve sağ eksenler
            "ax_top = ax.twiny()\nax_top.set_xlim(Wx, 0)\n"
            "ax_top.set_xlabel('B Tüketicisi X Malı ($x_B$)', fontsize=10.5, fontweight='bold', color='#DC2626', labelpad=8)\n"
            "ax_right = ax.twinx()\nax_right.set_ylim(Wy, 0)\n"
            "ax_right.set_ylabel('B Tüketicisi Y Malı ($y_B$)', fontsize=10.5, fontweight='bold', color='#DC2626', labelpad=8)\n"
            f"fig.suptitle('Edgeworth Kutusu: Sözleşme Eğrisi, Çekirdek ve Rekabetçi Denge (X={Wx:.0f}, Y={Wy:.0f})', fontsize=12.0, fontweight='bold', color='#0F172A', y=0.99)\n"
            "ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.3)\n"
            "fig.tight_layout(rect=[0, 0.04, 1, 0.95])\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Edgeworth | X={Wx}, Y={Wy}, alpha={al}, beta={be}, omega=({wxa},{wya}), E*=({xe}, {ye}), px/py={px}')\n"
        )

    if template_id == "monopoly_monopolistic":
        F_c, c1, c2 = params["F"], params["c1"], params["c2"]
        a_e, b_e = proof["a_eff"], proof["b_eff"]
        qs, ps, atcs, mcs = proof["Q_star"], proof["P_star"], proof["ATC_star"], proof["MC_star"]
        qmin, atcmin = proof["Q_min"], proof["ATC_min"]
        qc, pc = proof["Q_comp"], proof["P_comp"]
        prof_val, dwl_val = proof["profit"], proof["dwl"]
        is_mono_comp = bool(params.get("is_monopolistic"))
        is_lr = proof.get("mode") == "long_run"
        market_title = (
            "Monopolcü Rekabet Uzun Dönem Teğet Dengesi (P* = ATC)"
            if is_lr
            else (
                "Monopolcü Rekabet Kısa Dönem Dengesi ve Süper Normal Kâr"
                if is_mono_comp
                else "Tekel (Monopol) Dengesi, Rant Dikdörtgeni ve Ölü Yük"
            )
        )
        rect_code = (
            ""
            if is_lr
            else (
                f"profit_rect = patches.Rectangle((0.0, {atcs}), {qs}, {ps - atcs}, "
                f"facecolor='#EF4444', alpha=0.22, edgecolor='#DC2626', linewidth=1.4, zorder=2, "
                f"label='Süper Normal Kâr / Rant (Π*={prof_val:.1f})')\n"
                "ax.add_patch(profit_rect)\n"
                f"ax.text({qs * 0.46:.2f}, {(ps + atcs) / 2.0:.2f}, 'Ekonomik Kâr / Rant\\n(P* − ATC)·Q* = {prof_val:.1f}', "
                "ha='center', va='center', fontsize=9.1, fontweight='bold', color='#991B1B', zorder=5, "
                "bbox=dict(boxstyle='round,pad=0.22', facecolor='#FFF1F2', edgecolor='none', alpha=0.88))\n"
            )
        )
        atc_guide = (
            ""
            if is_lr
            else (
                f"ax.plot([0, {qs}], [{atcs}, {atcs}], '--', color='#DC2626', lw=1.25)\n"
                f"ax.scatter([{qs}], [{atcs}], color='#B91C1C', s=46, zorder=6)\n"
                f"ax.text(0.32, {atcs - 2.6:.2f}, 'ATC(Q*)={atcs:.2f}', fontsize=9.0, fontweight='bold', color='#991B1B')\n"
            )
        )
        e_xytext = f"({max(1.0, qs - 4.2):.2f}, {ps + 13.0:.2f})" if is_lr else f"({qs + 1.5:.2f}, {ps + 8.5:.2f})"
        dwl_xytext = f"({qc + 0.6:.2f}, {pc + 18.0:.2f})" if is_lr else f"({qc + 0.6:.2f}, {pc + 18.5:.2f})"
        atc_min_xytext = f"({qmin - 0.5:.2f}, {max(5.5, atcmin - 20.0):.2f})"
        mr_mc_xytext = f"({max(1.2, qs - 3.6):.2f}, {max(4.5, mcs - 16.5):.2f})"
        lbl_bbox = "dict(boxstyle='round,pad=0.18', facecolor='#FFFFFF', edgecolor='none', alpha=0.86)"
        xlim_max = round(max(16.6, qmin * 1.65, qc * 1.45), 2)
        ylim_max = round(max(86.0, a_e * 1.18), 2)
        q_span_end = round(xlim_max - 0.4, 2)
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\nimport matplotlib.patches as patches\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(9.2, 5.9), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            f"Q_cost = np.linspace(2.2, {q_span_end}, 450)\n"
            f"Q_dem = np.linspace(0.0, {q_span_end}, 450)\n"
            f"P_d = {a_e} - {b_e} * Q_dem\n"
            f"MR = {a_e} - {2.0 * b_e} * Q_dem\n"
            f"ATC = ({F_c} / Q_cost) + {c1} + {c2} * Q_cost\n"
            f"MC = {c1} + {2.0 * c2} * Q_dem\n"
            + rect_code +
            f"dwl_poly = patches.Polygon([[{qs}, {mcs}], [{qs}, {ps}], [{qc}, {pc}]], closed=True, "
            f"facecolor='#F59E0B', alpha=0.30, edgecolor='#B45309', linewidth=1.2, zorder=2, "
            f"label='Ölü Yük / DWL ({dwl_val:.1f})')\n"
            "ax.add_patch(dwl_poly)\n"
            "ax.plot(Q_dem, np.where(P_d >= 0, P_d, np.nan), color='#1D4ED8', lw=2.6, label='Talep (D = AR)')\n"
            "ax.plot(Q_dem, np.where(MR >= -6, MR, np.nan), '--', color='#2563EB', lw=2.1, label='Marjinal Gelir (MR)')\n"
            "ax.plot(Q_cost, ATC, color='#0F766E', lw=2.6, label='Ortalama Toplam Maliyet (U-Şekilli ATC)')\n"
            "ax.plot(Q_dem, MC, color='#DC2626', lw=2.5, label='Marjinal Maliyet (MC)')\n"
            f"ax.plot([0, {qs}], [{ps}, {ps}], '--', color='#1E293B', lw=1.25)\n"
            f"ax.plot([{qs}, {qs}], [0, {ps}], ':', color='#334155', lw=1.35)\n"
            f"ax.plot([{qmin}, {qmin}], [0, {atcmin}], ':', color='#0F766E', lw=1.15)\n"
            + atc_guide +
            f"ax.scatter([{qs}, {qs}, {qmin}, {qc}], [{ps}, {mcs}, {atcmin}, {pc}], color='#0F172A', s=52, zorder=7)\n"
            f"ax.text(0.32, {ps + 1.8:.2f}, 'P*={ps:.2f}', fontsize=9.5, fontweight='bold', color='#0F172A')\n"
            f"ax.annotate('E* (Q*={qs:.1f}, P*={ps:.2f})', xy=({qs}, {ps}), xytext={e_xytext}, "
            f"fontsize=9.6, fontweight='bold', color='#0F172A', bbox={lbl_bbox}, arrowprops=dict(arrowstyle='->', color='#1E293B', lw=1.15))\n"
            f"ax.annotate('MR = MC ({mcs:.1f})', xy=({qs}, {mcs}), xytext={mr_mc_xytext}, "
            f"fontsize=9.3, fontweight='bold', color='#1E3A8A', bbox={lbl_bbox}, arrowprops=dict(arrowstyle='->', color='#1E3A8A', lw=1.1))\n"
            f"ax.annotate('ATC min (Q={qmin:.1f}, {atcmin:.1f})', xy=({qmin}, {atcmin}), xytext={atc_min_xytext}, "
            f"fontsize=9.1, fontweight='bold', color='#0F766E', bbox={lbl_bbox}, arrowprops=dict(arrowstyle='->', color='#0F766E', lw=1.1))\n"
            f"ax.annotate('Ölü Yük (DWL)', xy=({(qs + qc) / 2.0:.2f}, {(ps + mcs + pc) / 3.0:.2f}), "
            f"xytext={dwl_xytext}, fontsize=9.2, fontweight='bold', color='#B45309', bbox={lbl_bbox}, "
            "arrowprops=dict(arrowstyle='->', color='#B45309', lw=1.1))\n"
            f"ax.set_xlim(0, {xlim_max})\nax.set_ylim(0, {ylim_max})\n"
            "ax.set_xlabel('Üretim Miktarı (Q)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Fiyat ve Maliyet (P, MC, ATC)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            f"ax.set_title('{market_title}', fontsize=13.0, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: {market_title} | MR(Q*)=MC(Q*)={mcs}, Q*={qs}, P*={ps}, ATC(Q*)={atcs}, "
            f"ATC_min(Q={qmin})={atcmin}=MC({qmin}), Kâr={prof_val}, DWL={dwl_val}')\n"
        )

    if template_id == "welfare_tax":
        a, b, c, d, tax = params["a"], params["b"], params["c"], params["d"], params["tax"]
        qs, ps_v = proof["Q_star"], proof["P_star"]
        qt, pc, pp = proof["Q_t"], proof["P_c"], proof["P_p"]
        cs_val, ps_val, tr_val, dwl_val = proof["CS"], proof["PS"], proof["tax_rev"], proof["DWL"]
        cs_col, ps_col, tax_col, dwl_col = params["cs_color"], params["ps_color"], params["tax_color"], params["dwl_color"]
        tax_block = ""
        if tax > 0:
            tax_block = (
                f"S_tax = {c} + {tax} + {d} * Q\n"
                "ax.plot(Q, S_tax, '--', color='#B91C1C', lw=2.2, label='Vergi Sonrası Arz (S + t)')\n"
                f"tax_rect = patches.Rectangle((0, {pp}), {qt}, {pc - pp}, facecolor='{tax_col}', alpha=0.28, edgecolor='{tax_col}', lw=1.2, zorder=2, label='Vergi Geliri ({tr_val:.1f})')\n"
                "ax.add_patch(tax_rect)\n"
                f"dwl_tri = patches.Polygon([[{qt}, {pp}], [{qt}, {pc}], [{qs}, {ps_v}]], closed=True, facecolor='{dwl_col}', alpha=0.45, edgecolor='{dwl_col}', lw=1.6, zorder=4, label='Dara Kaybı / DWL ({dwl_val:.1f})')\n"
                "ax.add_patch(dwl_tri)\n"
                f"ax.plot([0, {qt}], [{pc}, {pc}], ':', color='#1E293B', lw=1.1)\n"
                f"ax.plot([0, {qt}], [{pp}, {pp}], ':', color='#1E293B', lw=1.1)\n"
                f"ax.plot([{qt}, {qt}], [0, {pc}], ':', color='#334155', lw=1.2)\n"
                f"ax.scatter([{qt}, {qt}, {qs}], [{pc}, {pp}, {ps_v}], color='#0F172A', s=48, zorder=7)\n"
                f"ax.annotate('Dara Kaybı (DWL={dwl_val:.1f})', xy=({(qt + qs) / 2.0:.2f}, {(pc + pp + ps_v) / 3.0:.2f}), xytext=({min(qs + 10, 72):.1f}, {min(pc + 10, 88):.1f}), fontsize=9.4, fontweight='bold', color='{dwl_col}', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', edgecolor='{dwl_col}', alpha=0.95), arrowprops=dict(arrowstyle='->', color='{dwl_col}', lw=1.3))\n"
            )
        else:
            tax_block = (
                f"ax.plot([0, {qs}], [{ps_v}, {ps_v}], '--', color='#1E293B', lw=1.15)\n"
                f"ax.plot([{qs}, {qs}], [0, {ps_v}], ':', color='#334155', lw=1.2)\n"
                f"ax.scatter([{qs}], [{ps_v}], color='#0F172A', s=54, zorder=7)\n"
            )
        wt_title = "Tüketici & Üretici Rantı ve Vergi Dara Kaybı (DWL)" if tax > 0 else "Tüketici & Üretici Rantı (Piyasa Refah Dengesi)"
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\nimport matplotlib.patches as patches\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(9.2, 5.8), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            "Q = np.linspace(0, 92, 400)\n"
            f"D = {a} - {b} * Q\n"
            f"S = {c} + {d} * Q\n"
            f"cs_poly = patches.Polygon([[0, {pc}], [0, {a}], [{qt}, {pc}]], closed=True, facecolor='{cs_col}', alpha=0.26, edgecolor='{cs_col}', lw=1.2, zorder=2, label='Tüketici Rantı ({cs_val:.1f})')\n"
            f"ps_poly = patches.Polygon([[0, {c}], [0, {pp}], [{qt}, {pp}]], closed=True, facecolor='{ps_col}', alpha=0.26, edgecolor='{ps_col}', lw=1.2, zorder=2, label='Üretici Rantı ({ps_val:.1f})')\n"
            "ax.add_patch(cs_poly)\nax.add_patch(ps_poly)\n"
            "ax.plot(Q, np.where(D >= 0, D, np.nan), color='#1D4ED8', lw=2.6, label='Talep (D)')\n"
            "ax.plot(Q, S, color='#DC2626', lw=2.6, label='Arz (S)')\n"
            + tax_block +
            f"ax.annotate('E₀ (Q*={qs:.1f}, P*={ps_v:.1f})', xy=({qs}, {ps_v}), xytext=({min(qs + 10, 68):.1f}, {max(ps_v - 16, 12):.1f}), fontsize=9.4, fontweight='bold', color='#0F172A', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', edgecolor='#CBD5E1', alpha=0.95), arrowprops=dict(arrowstyle='->', color='#1E293B', lw=1.15))\n"
            "ax.set_xlim(0, 92)\nax.set_ylim(0, 108)\n"
            "ax.set_xlabel('Miktar (Q)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Fiyat (P)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            f"ax.set_title('{wt_title}', fontsize=13.0, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Refah & Vergi | Q*={qs}, P*={ps_v}, CS={cs_val}, PS={ps_val}, Vergi={tr_val}, DWL={dwl_val}')\n"
        )

    if template_id == "laffer":
        A, k = params["A"], params["k"]
        t_pct, r_max = proof["t_star_pct"], proof["R_max"]
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(9.0, 5.5), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            "t = np.linspace(0.0, 1.0, 400)\n"
            f"R = {A} * t * ((1.0 - t) ** {k})\n"
            "t_pct_arr = t * 100.0\n"
            f"ax.axvspan(0, {t_pct}, color='#10B981', alpha=0.09, label='Normal Vergi Bölgesi (dR/dt > 0)')\n"
            f"ax.axvspan({t_pct}, 100, color='#EF4444', alpha=0.09, label='Yasaklayıcı Bölge (dR/dt < 0)')\n"
            "ax.plot(t_pct_arr, R, color='#1E3A8A', lw=2.8, label='Laffer Eğrisi R(t)')\n"
            f"ax.axvline({t_pct}, color='#B45309', ls='--', lw=1.6)\n"
            f"ax.scatter([{t_pct}], [{r_max}], color='#B45309', s=64, zorder=7)\n"
            f"ax.annotate('Optimum Vergi Oranı (t*=%{t_pct:.1f}, R_max={r_max:.1f})', xy=({t_pct}, {r_max}), xytext=({min(t_pct + 8, 56):.1f}, {r_max * 0.92:.1f}), fontsize=9.5, fontweight='bold', color='#0F172A', bbox=dict(boxstyle='round,pad=0.25', facecolor='white', edgecolor='#B45309', alpha=0.95), arrowprops=dict(arrowstyle='->', color='#B45309', lw=1.2))\n"
            "ax.set_xlim(0, 100)\n"
            f"ax.set_ylim(0, {r_max * 1.22:.2f})\n"
            "ax.set_xlabel('Vergi Oranı (t, %)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Toplam Vergi Geliri (R)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('Laffer Eğrisi ve Optimum Vergilendirme Sınırı', fontsize=13.0, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='lower center', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Laffer | t*=%{t_pct}, R_max={r_max}')\n"
        )

    if template_id == "lorenz":
        k_val, gini_val = proof["k"], proof["gini"]
        g_col = params["gini_color"]
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(7.4, 6.2), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            "p = np.linspace(0.0, 1.0, 300)\n"
            f"L = p ** {k_val}\n"
            "ax.plot(p * 100, p * 100, '--', color='#0F172A', lw=2.0, label='Mutlak Eşitlik Doğrusu (45°)')\n"
            f"ax.plot(p * 100, L * 100, color='{g_col}', lw=2.8, label='Lorenz Eğrisi (L(p)=p^{k_val})')\n"
            f"ax.fill_between(p * 100, L * 100, p * 100, color='{g_col}', alpha=0.22, label='Eşitsizlik Alanı A (Gini={gini_val:.3f})')\n"
            f"ax.annotate('Gini = A / (A + B) = {gini_val:.3f}', xy=(55, (0.55 ** {k_val}) * 100), xytext=(16, 68), fontsize=10.0, fontweight='bold', color='#0F172A', bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='{g_col}', alpha=0.95), arrowprops=dict(arrowstyle='->', color='{g_col}', lw=1.3))\n"
            "ax.set_xlim(0, 100)\nax.set_ylim(0, 100)\n"
            "ax.set_xlabel('Kümülatif Nüfus Payı (%)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Kümülatif Gelir Payı (%)', fontsize=11.5, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('Lorenz Eğrisi ve Gini Gelir Eşitsizliği Katsayısı', fontsize=13.0, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper left', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.8)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Lorenz & Gini | k={k_val}, Gini={gini_val}')\n"
        )

    if template_id == "cournot_nash":
        a_v, b_v, c_v = params["a"], params["b"], params["c"]
        q1_s, q2_s = proof["q1_star"], proof["q2_star"]
        p_s, pi_s = proof["P_star"], proof["pi_star"]
        q_m, q_c = proof["q_monop"], proof["q_comp"]
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(7.8, 6.2), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            f"q_m, q_c = {q_m}, {q_c}\n"
            f"q1_s, q2_s = {q1_s}, {q2_s}\n"
            "q1_for_r1 = np.linspace(0.0, q_m, 250)\n"
            "q2_r1 = np.maximum(0.0, 2.0 * (q_m - q1_for_r1))\n"
            "q1_for_r2 = np.linspace(0.0, q_c, 250)\n"
            "q2_r2 = np.maximum(0.0, q_m - 0.5 * q1_for_r2)\n"
            "ax.plot(q1_for_r1, q2_r1, color='#2563EB', lw=2.8, label=f'Firma 1 Tepki Eğrisi R₁(Q₂): Q₁ = {q_m:.1f} − 0.5 Q₂')\n"
            "ax.plot(q1_for_r2, q2_r2, color='#DC2626', lw=2.8, label=f'Firma 2 Tepki Eğrisi R₂(Q₁): Q₂ = {q_m:.1f} − 0.5 Q₁')\n"
            "ax.plot([q1_s, q1_s], [0, q2_s], linestyle='--', color='#64748B', lw=1.2)\n"
            "ax.plot([0, q1_s], [q2_s, q2_s], linestyle='--', color='#64748B', lw=1.2)\n"
            "ax.scatter([q1_s], [q2_s], color='#059669', s=95, zorder=6, edgecolor='#FFFFFF', linewidth=1.6, label=f'Cournot-Nash Dengesi E*({q1_s:.1f}, {q2_s:.1f})')\n"
            f"ax.annotate('Nash Dengesi E*\\nQ₁* = {q1_s:.1f}, Q₂* = {q2_s:.1f}\\nP* = {p_s:.1f} | π* = {pi_s:.0f}', xy=(q1_s, q2_s), xytext=(q_c * 0.52, q_c * 0.56), fontsize=9.5, fontweight='bold', color='#0F172A', bbox=dict(boxstyle='round,pad=0.4', facecolor='#F0FDF4', edgecolor='#059669', lw=1.2, alpha=0.96), arrowprops=dict(arrowstyle='->', color='#059669', lw=1.5, connectionstyle='arc3,rad=-0.12'))\n"
            "ax.text(q_m, -q_c * 0.045, f'{q_m:.1f}', ha='center', va='top', fontsize=8.5, color='#2563EB', fontweight='bold')\n"
            "ax.text(q_c, -q_c * 0.045, f'{q_c:.1f}', ha='center', va='top', fontsize=8.5, color='#DC2626', fontweight='bold')\n"
            "ax.text(-q_c * 0.03, q_m, f'{q_m:.1f}', ha='right', va='center', fontsize=8.5, color='#DC2626', fontweight='bold')\n"
            "ax.text(-q_c * 0.03, q_c, f'{q_c:.1f}', ha='right', va='center', fontsize=8.5, color='#2563EB', fontweight='bold')\n"
            "ax.set_xlim(0, q_c * 1.12)\nax.set_ylim(0, q_c * 1.12)\n"
            "ax.set_xlabel('Firma 1 Üretim Miktarı (Q₁)', fontsize=11.5, fontweight='bold', color='#1E293B', labelpad=12)\n"
            "ax.set_ylabel('Firma 2 Üretim Miktarı (Q₂)', fontsize=11.5, fontweight='bold', color='#1E293B', labelpad=12)\n"
            f"ax.set_title('Cournot Düopolü — Tepki Eğrileri ve Nash Dengesi (P={a_v:.0f}−{b_v:.0f}Q, MC={c_v:.0f})', fontsize=12.0, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper right', frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.5)\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: Cournot-Nash | Q1*={q1_s}, Q2*={q2_s}, P*={p_s}, pi*={pi_s}')\n"
        )

    if template_id == "lac_envelope":
        q_mes = params["q_mes"]
        c_min = params["c_min"]
        k_lac = params["k_lac"]
        a_sac = params["a_sac"]
        t_pts = proof["tangency_pts"]
        q_lo = max(2.0, round(q_mes * 0.12, 2))
        q_hi = round(q_mes * 1.88, 2)
        q_left_div = round(q_mes * 0.86, 2)
        q_right_div = round(q_mes * 1.14, 2)
        lac_edge = c_min + k_lac * ((q_mes * 0.85) ** 2)
        y_top = round(lac_edge * 1.65, 2)
        y_cap = round(y_top * 0.86, 2)
        return (
            "import numpy as np\nimport matplotlib.pyplot as plt\n"
            "plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#334155', 'axes.linewidth': 1.15})\n"
            "fig, ax = plt.subplots(figsize=(9.2, 6.2), dpi=180, facecolor='#FFFFFF')\n"
            "ax.set_facecolor('#FFFFFF')\n"
            "ax.spines['top'].set_visible(False)\nax.spines['right'].set_visible(False)\n"
            "ax.grid(True, linestyle=':', linewidth=0.65, color='#CBD5E1', alpha=0.85)\n"
            f"q_mes, c_min, k_lac, a_sac = {q_mes}, {c_min}, {k_lac}, {a_sac}\n"
            f"Q = np.linspace({q_lo}, {q_hi}, 500)\n"
            "LAC = c_min + k_lac * ((Q - q_mes) ** 2)\n"
            # 3 ölçek bölgesi arka plan gölgelendirmesi
            f"ax.axvspan({q_lo}, {q_left_div}, color='#DBEAFE', alpha=0.22, zorder=0)\n"
            f"ax.axvspan({q_left_div}, {q_right_div}, color='#D1FAE5', alpha=0.28, zorder=0)\n"
            f"ax.axvspan({q_right_div}, {q_hi}, color='#FEE2E2', alpha=0.22, zorder=0)\n"
            f"ax.axvline({q_left_div}, color='#64748B', ls='--', lw=1.3, zorder=2)\n"
            f"ax.axvline({q_right_div}, color='#64748B', ls='--', lw=1.3, zorder=2)\n"
            # 5 adet U-şekilli SAC eğrisi (y_cap üstü temiz maskelenir -> sıfır kesilme)
            f"t_pts = {t_pts!r}\n"
            "sac_colors = ['#3B82F6', '#0EA5E9', '#059669', '#F59E0B', '#EF4444']\n"
            "for idx_s, (qi, lac_qi, sl_qi) in enumerate(t_pts, start=1):\n"
            "    q_span = np.linspace(max(2.0, qi - q_mes * 0.42), min(q_mes * 1.88, qi + q_mes * 0.42), 260)\n"
            "    sac_y = lac_qi + sl_qi * (q_span - qi) + a_sac * ((q_span - qi) ** 2)\n"
            f"    sac_masked = np.where(sac_y <= {y_cap}, sac_y, np.nan)\n"
            "    lbl = f'SAC_{idx_s} (MEÖ)' if idx_s == 3 else f'SAC_{idx_s}'\n"
            "    ax.plot(q_span, sac_masked, color=sac_colors[idx_s - 1], lw=2.0 if idx_s != 3 else 2.5, alpha=0.92, label=lbl, zorder=3)\n"
            "    ax.scatter([qi], [lac_qi], color=sac_colors[idx_s - 1], s=42, zorder=5, edgecolor='#FFFFFF', lw=1.0)\n"
            # Kalın LAC Zarf Eğrisi
            f"ax.plot(Q, np.where(LAC <= {y_cap}, LAC, np.nan), color='#0F172A', lw=3.2, label='Uzun Dönem Ortalama Maliyet (LAC Zarfı)', zorder=4)\n"
            f"ax.scatter([{q_mes}], [{c_min}], color='#059669', s=95, zorder=6, edgecolor='#FFFFFF', lw=1.6)\n"
            f"ax.annotate('Minimum Etkin Ölçek (MEÖ)\\nQ*={q_mes:.0f}, LAC_min={c_min:.0f}', xy=({q_mes}, {c_min}), xytext=({q_mes} + {q_mes}*0.16, {c_min} * 0.48), fontsize=9.0, fontweight='bold', color='#065F46', bbox=dict(boxstyle='round,pad=0.3', facecolor='#ECFDF5', edgecolor='#059669', alpha=0.96), arrowprops=dict(arrowstyle='->', color='#059669', lw=1.4))\n"
            # 3 Bölge Başlığı (üstte güvenli bantta)
            f"y_lbl = {y_top} * 0.93\n"
            f"ax.text(({q_lo} + {q_left_div})/2, y_lbl, 'Ölçeğe Göre Artan Getiri\\n(Ölçek Ekonomileri)', ha='center', va='top', fontsize=8.6, fontweight='bold', color='#1E40AF')\n"
            f"ax.text({q_mes}, y_lbl, 'Sabit Getiri\\n(MEÖ)', ha='center', va='top', fontsize=8.6, fontweight='bold', color='#065F46')\n"
            f"ax.text(({q_right_div} + {q_hi})/2, y_lbl, 'Ölçeğe Göre Azalan Getiri\\n(Ölçek Negatif Ekonomileri)', ha='center', va='top', fontsize=8.6, fontweight='bold', color='#991B1B')\n"
            f"ax.set_xlim({q_lo}, {q_hi})\n"
            f"ax.set_ylim(0, {y_top})\n"
            "ax.set_xlabel('Üretim Miktarı (Q)', fontsize=11.2, fontweight='bold', color='#1E293B')\n"
            "ax.set_ylabel('Ortalama Maliyet (TL / Birim)', fontsize=11.2, fontweight='bold', color='#1E293B')\n"
            "ax.set_title('Uzun Dönem Ortalama Maliyet (LAC) Zarf Eğrisi ve Ölçek Ekonomileri', fontsize=12.6, fontweight='bold', color='#0F172A', pad=12)\n"
            "ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True, facecolor='#F8FAFC', edgecolor='#CBD5E1', fontsize=8.5)\n"
            "fig.tight_layout(rect=[0, 0.04, 1, 1])\n"
            f"print('KATMAN-1 SYMPY DOĞRULANDI: LAC Zarf Eğrisi | MEÖ Q*={q_mes}, LAC_min={c_min}, 5 SAC teğet noktası doğrulandı')\n"
        )

    raise ValueError(f"Bilinmeyen şablon: {template_id}")
