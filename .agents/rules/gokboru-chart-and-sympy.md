---
trigger: glob
globs: "gokboru/app/chart_studio.py, gokboru/app/econ_templates.py, gokboru/app/agent_core.py"
description: "Chart Studio auto-healer, SymPy economics template verification, thinking budget focus, and anti-hallucination rules."
---
# Gökbörü Chart Engine & SymPy Verification Rules

1. **Deterministic Layer-1 First:** Standard economics diagrams (`edgeworth`, `lac_envelope`, `cournot_nash`, `phillips`, `islm`, `adas`, `solow`, `monopoly_monopolistic`, `welfare_tax`, `laffer`, `lorenz`) must extract custom user parameters, prove mathematical properties via SymPy (`verify_template_with_sympy`), and render cleanly with zero geometry issues.
2. **Auto-Healer Before Scoring:** Inside `gokboru/app/chart_studio.py`, `_auto_heal_figure(fig)` must always execute before `_audit_figure_geometry(fig)` so minor `ylim` top clipping and colliding legends are fixed deterministically in ~0.1s without burning extra LLM tokens.
3. **Thinking Budget & Anti-Hallucination:**
   - Chart turns must include the Thinking Budget Focus Rule (`DÜŞÜNME BÜTÇESİ ODAK KURALI`) so the model focuses strictly on the current chart instead of re-solving previous turns.
   - Turns with empty `py_plots` must enforce the No-Chart Anti-Hallucination Lock (`KRİTİK GÖRSEL KİLİDİ`) so the assistant never falsely claims a chart was generated.
4. **Real Execution Test Required:** Every change to `chart_studio.py` or `econ_templates.py` must be tested by actually rendering PNG plots through `_run_scientific_sandbox()` and verifying `ok == True` and `geometry_issues == []`.
