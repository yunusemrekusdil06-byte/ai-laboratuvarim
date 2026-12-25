"""Faz 54 — Evrensel Şablonsuz `chart-spec-v2` Pydantic v2 Şeması (gokboru/app/chart_spec_v2.py).

Sunucu sıcak yolunda Matplotlib/SciPy/SymPy alt süreci çalıştırmadan
(512 MB Render'da sıfır OOM) tüm grafik isteklerini doğrulanmış JSON
sözleşmesine dönüştürür:
- engine="theory"  -> İstemci JSXGraph / Vektör Teori Motoru + 1D Kesişim Çözücü + Sürgüler
- engine="data"    -> İstemci Apache ECharts v6.1 (SVG)
- engine="diagram" -> İstemci Mermaid v13

En fazla 1 hafif JSON onarım turu (single-pass repair) destekler.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, field_validator, model_validator

SAFE_MATH_EXPR_RE = re.compile(r"^[0-9a-zA-Z_+\-*/^().,\s]+$")
FORBIDDEN_JS_TOKENS = (
    "eval",
    "Function",
    "window",
    "document",
    "globalThis",
    "constructor",
    "__proto__",
    "prototype",
    "import",
    "require",
    "fetch",
)


def is_safe_math_expression(expr: str) -> bool:
    clean = (expr or "").strip()
    if not clean or len(clean) > 220:
        return False
    if not SAFE_MATH_EXPR_RE.match(clean):
        return False
    low = clean.lower()
    for bad in FORBIDDEN_JS_TOKENS:
        if re.search(rf"\b{re.escape(bad.lower())}\b", low):
            return False
    return True


class AxisBoundsV2(BaseModel):
    x_min: float = 0.0
    x_max: float = 100.0
    y_min: float = 0.0
    y_max: float = 100.0
    margin_ratio: float = Field(default=0.15, ge=0.05, le=0.35)

    @model_validator(mode="after")
    def _validate_order(self) -> "AxisBoundsV2":
        if self.x_max <= self.x_min:
            self.x_max = self.x_min + 10.0
        if self.y_max <= self.y_min:
            self.y_max = self.y_min + 10.0
        return self


class SliderParamV2(BaseModel):
    name: str = Field(min_length=1, max_length=24)
    label: str = Field(min_length=1, max_length=60)
    min: float
    max: float
    step: float = Field(default=0.5, gt=0.0)
    default: float

    @field_validator("name")
    @classmethod
    def _valid_ident(cls, v: str) -> str:
        clean = v.strip()
        if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", clean):
            raise ValueError(f"Geçersiz sürgü değişken adı: {v}")
        return clean

    @model_validator(mode="after")
    def _clamp_default(self) -> "SliderParamV2":
        if self.max <= self.min:
            self.max = self.min + max(1.0, self.step)
        self.default = min(self.max, max(self.min, self.default))
        return self


class TheoryCurveV2(BaseModel):
    id: str = Field(min_length=1, max_length=32)
    label: str = Field(min_length=1, max_length=80)
    expr: str = Field(min_length=1, max_length=220)
    color: str = Field(default="#38bdf8", max_length=24)
    dashed: bool = False
    domain: Optional[Tuple[float, float]] = None

    @field_validator("expr")
    @classmethod
    def _safe_expr(cls, v: str) -> str:
        clean = v.strip()
        if not is_safe_math_expression(clean):
            raise ValueError(f"Güvensiz veya geçersiz matematik ifadesi: {v}")
        return clean


class IntersectionRequestV2(BaseModel):
    curve_a: str = Field(min_length=1, max_length=32)
    curve_b: str = Field(min_length=1, max_length=32)
    label: str = Field(default="E*", max_length=48)
    show_guides: bool = True


class ShadedRegionV2(BaseModel):
    label: str = Field(default="", max_length=60)
    upper_curve: str = Field(min_length=1, max_length=32)
    lower_curve: str = Field(min_length=1, max_length=32)
    x_from: float = 0.0
    x_to: Optional[float] = None
    color: str = Field(default="rgba(56, 189, 248, 0.18)", max_length=40)


class ChartSpecV2(BaseModel):
    schema_version: Literal["chart-spec-v2"] = "chart-spec-v2"
    engine: Literal["theory", "data", "diagram"]
    title: str = Field(min_length=1, max_length=140)
    subtitle: str = Field(default="", max_length=220)
    x_label: str = Field(default="Q", max_length=60)
    y_label: str = Field(default="P", max_length=60)
    bounds: AxisBoundsV2 = Field(default_factory=AxisBoundsV2)
    curves: List[TheoryCurveV2] = Field(default_factory=list)
    sliders: List[SliderParamV2] = Field(default_factory=list)
    intersections: List[IntersectionRequestV2] = Field(default_factory=list)
    shaded_regions: List[ShadedRegionV2] = Field(default_factory=list)
    data_option: Optional[Dict[str, Any]] = None
    mermaid_code: Optional[str] = None
    verification_notes: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_engine_payload(self) -> "ChartSpecV2":
        if self.engine == "theory" and not self.curves:
            raise ValueError("engine='theory' için en az 1 eğri (curves) gereklidir.")
        if self.engine == "data" and not self.data_option:
            raise ValueError("engine='data' için data_option (ECharts yapılandırması) gereklidir.")
        if self.engine == "diagram" and not (self.mermaid_code or "").strip():
            raise ValueError("engine='diagram' için mermaid_code gereklidir.")
        return self


def _extract_json_object(raw_text: str) -> str:
    txt = (raw_text or "").strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end != -1 and end > start:
        return txt[start : end + 1]
    return txt


def validate_or_repair_chart_spec_v2(
    raw_payload: Any,
    repair_fn: Optional[Callable[[str, str], str]] = None,
) -> Tuple[Optional[ChartSpecV2], Optional[str], bool]:
    """chart-spec-v2 doğrulaması yapar; başarısızsa EN FAZLA 1 hafif onarım turu çalıştırır.

    Dönüş: (spec_veya_None, hata_mesaji_veya_None, repaired_bool)
    """
    first_err = ""
    raw_str = ""
    try:
        if isinstance(raw_payload, ChartSpecV2):
            return raw_payload, None, False
        if isinstance(raw_payload, dict):
            return ChartSpecV2.model_validate(raw_payload), None, False
        raw_str = _extract_json_object(str(raw_payload or ""))
        parsed = json.loads(raw_str)
        return ChartSpecV2.model_validate(parsed), None, False
    except Exception as exc:
        first_err = str(exc)

    if repair_fn is None:
        return None, first_err, False

    try:
        repaired_raw = repair_fn(raw_str or str(raw_payload), first_err)
        repaired_json = _extract_json_object(repaired_raw)
        parsed2 = json.loads(repaired_json)
        return ChartSpecV2.model_validate(parsed2), None, True
    except Exception as exc2:
        return None, f"İlk hata: {first_err} | Onarım hatası: {exc2}", True
