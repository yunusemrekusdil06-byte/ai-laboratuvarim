"""Isolated acceptance for the restored, authorized routing pools.
No DB, real keys, or provider network calls.
Run: python -m unittest discover -s tests/contracts -p test_recovery_routing.py
"""
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from contextlib import ExitStack

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gokboru"))
P = importlib.import_module("app.providers")
POOLS = {
    "yalin": {("groq", "qwen/qwen3.8-27b"), ("gemini", "gemini-3.5-flash-lite")},
    "alaz": {("gemini", "gemini-3-flash-preview"), ("groq", "openai/gpt-oss-120b"),
             ("cloudflare", "@cf/meta/llama-3.3-70b-instruct-fp8-fast")},
    "kun": {("nvidia", "nvidia/nemotron-3-ultra-550b-a55b"),
            ("openrouter", "nvidia/nemotron-3.5-super-vl:free")},
}
MESSAGES = [{"role":"user", "content":"synthetic"}]


class RecoveryRouting(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(P, "load_all_env_keys", side_effect=AssertionError("real keys forbidden")))
        self.stack.enter_context(patch.object(P, "open_pooled_stream", side_effect=AssertionError("network forbidden")))
        self.stack.enter_context(patch.object(P.urllib.request, "urlopen", side_effect=AssertionError("network forbidden")))
        self.stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("network forbidden")))
        self.router = P.ModelRouter({
            **{p + "_API_KEY": "synthetic" for p in ("GROQ","GEMINI","NVIDIA","OPENROUTER","MISTRAL","CEREBRAS")},
            "CLOUDFLARE_ACCOUNT_ID":"synthetic", "CLOUDFLARE_API_TOKEN":"synthetic",
            "GROQ_MODEL":"unapproved", "OPENROUTER_MODEL":"openrouter/free",
        })

    def test_tasks(self):
        for tier, models in POOLS.items():
            for task in ("general","code","econ","vision","pdf"):
                with self.subTest(tier=tier, task=task):
                    atts = {"pdf":[P.AttachmentPart("application/pdf",b"x")],
                            "vision":[P.AttachmentPart("image/png",b"x")]}.get(task)
                    chain = self.router.plan_candidate_chain(MESSAGES, tier=tier, task_type=task, attachments=atts)
                    self.assertLessEqual(set(chain), models)
                    self.assertEqual(bool(chain), (tier,task)!=("kun","pdf"))
                    if task in ("vision","pdf"):
                        self.assertTrue(all(getattr(self.router.providers[p], "supports_"+task) for p,_ in chain))

    def test_inventory(self):
        for tier, models in POOLS.items():
            with self.subTest(tier=tier):
                actual = {(pid,m) for pid, provider in self.router.providers.items()
                          for m in provider.get_models_for_tier(tier)}
                self.assertEqual(actual,models)

    def test_overrides(self):
        for tier, selection in [("kun","groq/openai/gpt-oss-120b"),("yalin","gemini/gemini-3-flash-preview"),
                                ("kun","openrouter/openrouter/free"),("alaz","unknown")]:
            with self.subTest(tier=tier, selection=selection):
                with self.assertRaises(ValueError):
                    self.router.plan_candidate_chain(MESSAGES, tier=tier, model_override=selection)
        pair=("cloudflare","@cf/meta/llama-3.3-70b-instruct-fp8-fast")
        chain=self.router.plan_candidate_chain(MESSAGES,tier="alaz",model_override="/".join(pair))
        self.assertEqual(chain[0],pair)

    def test_invalid_tier_and_empty_kun(self):
        with self.assertRaises(ValueError):
            self.router.plan_candidate_chain(MESSAGES,tier="typo")
        self.router.providers={"groq":self.router.groq,"gemini":self.router.gemini}
        self.assertEqual(self.router.plan_candidate_chain(MESSAGES,tier="kun"),[])

    def test_config_failure(self):
        for failure in ("missing","broken","overlap","outside_pool","missing_task"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"models.json"
                cfg=json.loads(json.dumps(self.router.config))
                if failure=="broken":
                    path.write_text("{")
                elif failure!="missing":
                    if failure=="overlap":
                        cfg["tiers"]["kun"].setdefault("model_pool",[]).append(["groq","qwen/qwen3.8-27b"])
                    elif failure=="outside_pool":
                        cfg["tiers"]["kun"]["task_chains"]["general"].append(["groq","qwen/qwen3.8-27b"])
                    elif failure=="missing_task":
                        del cfg["tiers"]["kun"]["task_chains"]["pdf"]
                    path.write_text(json.dumps(cfg))
                with patch.object(P,"_CONFIG_PATH",path), self.assertRaises(ValueError):
                    P.load_models_config()

    def test_quota_blocks_auto_and_manual_dispatch(self):
        for selection in (None,"nvidia/nvidia/nemotron-3-ultra-550b-a55b"):
            with self.subTest(selection=selection), patch.object(P,"rank_candidates_by_welfare",return_value=([],["blocked"])):
                calls=[]
                for pid,provider in self.router.providers.items():
                    provider.stream_chat=Mock(side_effect=lambda **k: calls.append(k) or iter([("token","synthetic")]))
                with self.assertRaises(P.ProviderError):
                    list(self.router.stream_smart(MESSAGES,tier="kun",model_override=selection))
                self.assertEqual(calls,[])

    def test_actual_stream_dispatch_stays_in_kun(self):
        from types import SimpleNamespace
        primary = ("openrouter", "nvidia/nemotron-3.5-super-vl:free")
        secondary = ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
        ranked = [SimpleNamespace(provider=p, model=m, q_det=0.9, shadow_price=0.0,
                                  p_fail=0.0, welfare_u=0.8, effective_tier="kun")
                  for p,m in (primary,secondary)]
        calls = []
        def rejected(**kwargs):
            calls.append(("openrouter",kwargs["model"]))
            raise P.ProviderError("synthetic",429)
        def accepted(**kwargs):
            calls.append(("nvidia",kwargs["model"]))
            yield "token","synthetic"
        for provider in self.router.providers.values():
            provider.stream_chat=Mock(side_effect=AssertionError("foreign provider"))
        self.router.openrouter.stream_chat=rejected
        self.router.nvidia.stream_chat=accepted
        with patch.object(P,"rank_candidates_by_welfare",return_value=(ranked,[])):
            events=list(self.router.stream_smart(MESSAGES,tier="kun"))
        self.assertEqual(calls,[primary,secondary])
        self.assertIn(("token","synthetic"), events)

    def test_ranker_cannot_add_a_foreign_tier(self):
        from types import SimpleNamespace
        ranked=[SimpleNamespace(provider="groq",model="openai/gpt-oss-120b")]
        for provider in self.router.providers.values():
            provider.stream_chat=Mock(side_effect=AssertionError("foreign provider"))
        with patch.object(P,"rank_candidates_by_welfare",return_value=(ranked,[])), self.assertRaises(P.ProviderError):
            list(self.router.stream_smart(MESSAGES,tier="kun"))
        self.assertTrue(all(not p.stream_chat.called for p in self.router.providers.values()))

    def test_code_helper_cannot_fallback_to_yalin(self):
        calls=[]
        for pid,provider in self.router.providers.items():
            provider.complete_chat=lambda *,model,pid=pid,**kwargs: calls.append((pid,model)) or ""
        self.assertEqual(self.router.complete_code_expert(MESSAGES),"")
        self.assertTrue(calls)
        self.assertLessEqual(set(calls), POOLS["alaz"])


if __name__=="__main__":
    unittest.main()
