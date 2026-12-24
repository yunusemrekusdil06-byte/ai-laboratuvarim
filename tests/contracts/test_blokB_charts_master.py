from __future__ import annotations

import gc
import io
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parents[2]
GOKBORU_DIR = REPO_ROOT / "gokboru"
if str(GOKBORU_DIR) not in sys.path:
    sys.path.insert(0, str(GOKBORU_DIR))

from app import agent_core, econ_templates  # noqa: E402


def _exec_chart_and_get_png(code: str) -> bytes:
    """Üretilen Matplotlib kodunu gerçek Agg arka ucunda çalıştırıp PNG çıktısını doğrular."""
    plt.close("all")
    ns: dict = {}
    exec(compile(code, "<gokboru_chart_test>", "exec"), ns)
    fig = plt.gcf()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
    plt.close("all")
    gc.collect()
    return buf.getvalue()


def test_all_nine_econ_and_maliye_templates_verify_and_render_real_png() -> None:
    prompts = [
        ("phillips", "Phillips eğrisi ve NAIRU dengesini çiz"),
        ("islm", "Genişletici maliye politikasıyla IS-LM dengesini çiz"),
        ("adas", "Arz şoku altında AD-AS grafiğini çiz"),
        ("solow", "Solow büyüme modelini alfa=0.35 ile çiz"),
        ("edgeworth", "Edgeworth kutusu ve sözleşme eğrisini çiz"),
        ("monopoly_monopolistic", "Monopolcü rekabet kısa dönem dengesini çiz"),
        ("welfare_tax", "Tüketici rantı, üretici rantı ve spesifik vergi dara kaybını çiz"),
        ("laffer", "Laffer eğrisini optimum vergi oranı %50 ile çiz"),
        ("lorenz", "Lorenz eğrisi ve Gini katsayısını çiz"),
    ]
    for expected_tid, prompt in prompts:
        tid = econ_templates.detect_econ_template(prompt)
        assert tid == expected_tid, f"Expected {expected_tid}, got {tid} for: {prompt}"
        params = econ_templates.extract_template_params(tid, prompt)
        sym = econ_templates.verify_template_with_sympy(tid, params)
        assert sym.get("verified") is True
        code = econ_templates.build_template_matplotlib_code(tid, params, sym)
        png = _exec_chart_and_get_png(code)
        assert png.startswith(b"\x89PNG"), f"{tid} did not produce valid PNG header"
        assert len(png) > 10_000, f"{tid} PNG unexpectedly small ({len(png)} bytes)"


def test_creative_pink_dwl_triangle_prompt_honors_custom_color() -> None:
    prompt = "Tüketici rantı grafiğini çiz ve dara kaybını pembe üçgenle göster"
    tid = econ_templates.detect_econ_template(prompt)
    assert tid == "welfare_tax"

    params = econ_templates.extract_template_params(tid, prompt)
    assert params["dwl_color"] == "#EC4899"
    assert params["tax"] > 0

    sym = econ_templates.verify_template_with_sympy(tid, params)
    assert sym["DWL"] > 0 and sym["CS"] > 0 and sym["PS"] > 0

    code = econ_templates.build_template_matplotlib_code(tid, params, sym)
    assert "#EC4899" in code
    png = _exec_chart_and_get_png(code)
    assert png.startswith(b"\x89PNG") and len(png) > 15_000


def test_inline_chart_never_stays_at_top_and_distributes_multi_chart_lecture() -> None:
    # Faz 8: Model grafiği en başa koysa bile giriş paragrafının altına taşınır
    top_bad = (
        "[[GRAFIK_1]]\n\n"
        "### Tüketici Rantı ve Dara Kaybı\n\n"
        "Bir mala spesifik vergi konulduğunda piyasa dengesi daralır ve toplumsal refah kaybı oluşur.\n\n"
        "Grafikte pembe üçgenle taralı alan, gerçekleşmeyen işlemlerin oluşturduğu net refah kaybını gösterir."
    )
    fixed = agent_core.ensure_inline_chart_markers(top_bad, 1)
    assert not fixed.startswith("[[GRAFIK_1]]")
    assert fixed.index("### Tüketici Rantı") < fixed.index("[[GRAFIK_1]]") < fixed.index("pembe üçgenle")

    # Faz 9: İki grafikli ders anlatımında [[GRAFIK_1]] ve [[GRAFIK_2]] ayrı başlıkların altına dağılır
    lecture = (
        "## 1. Laffer Eğrisi ve Vergi Geliri\n\n"
        "Vergi oranı sıfırdan yukarı çıktıkça gelir artar ancak optimum eşikten sonra taban daralır.\n\n"
        "Bu nedenle yasaklayıcı bölgede vergi artışı gelir kaybına yol açar.\n\n"
        "## 2. Lorenz Eğrisi ve Gelir Dağılımı\n\n"
        "Lorenz eğrisi nüfusun kümülatif gelir payını mutlak eşitlik doğrusuyla karşılaştırır.\n\n"
        "Eğri 45 derece doğrusundan uzaklaştıkça Gini katsayısı 1'e yaklaşır."
    )
    multi = agent_core.ensure_inline_chart_markers(lecture, 2)
    assert "[[GRAFIK_1]]" in multi and "[[GRAFIK_2]]" in multi
    assert "[[GRAFIK_1]]\n\n[[GRAFIK_2]]" not in multi
    assert multi.index("## 1. Laffer") < multi.index("[[GRAFIK_1]]") < multi.index("## 2. Lorenz") < multi.index("[[GRAFIK_2]]")
