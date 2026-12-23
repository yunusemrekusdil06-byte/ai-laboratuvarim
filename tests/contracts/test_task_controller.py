import concurrent.futures
import unittest

from scripts import task_controller as c
from scripts.gemini_handoff import canonical, digest

NOW = 1800000000
BASE = "b" * 40


def job(model="gpt-6.2-sol"):
    return c.make_job("a" * 32, NOW, NOW + 60, BASE, model)


def snapshot(p=29):
    state = {"status": "measured", "windows": {
        "weekly": {"remaining_percent": p, "resets_at": NOW + 1000},
        "five_hour": {"remaining_percent": 100, "resets_at": NOW + 1000}}}
    return {"version": 3, "observed_at": NOW, "openai": state}


def controller(j=None):
    j = job() if j is None else j
    return c.PilotController(j, c.job_digest(j))


def body(j=None, result=89):
    t = (j or job())["task"]
    return canonical({"version": 1, "nonce": t["nonce"],
                      "task_digest": digest(t), "result": result})


class TestPilotController(unittest.TestCase):
    def test_success_and_no_replay(self):
        p = controller()
        self.assertEqual(p.reserve(snapshot(), now=NOW, actual_base=BASE), job())
        self.assertIsNone(p.reserve(snapshot(), now=NOW, actual_base=BASE))
        self.assertTrue(p.accept(body(), now=NOW + 1))
        self.assertEqual(p.state, "passed")
        self.assertFalse(p.accept(body(), now=NOW + 1))

    def test_wrong_approval(self):
        with self.assertRaises(ValueError):
            c.PilotController(job(), "0" * 64)

    def test_unsafe_scope_even_if_digest_matches(self):
        j = job()
        j["write_paths"] = ["AGENTS.md"]
        with self.assertRaises(ValueError):
            controller(j)

    def test_unknown_model(self):
        with self.assertRaises(ValueError):
            job("unknown")

    def test_base_mismatch(self):
        p = controller()
        self.assertIsNone(p.reserve(snapshot(), now=NOW, actual_base="c"*40))
        self.assertEqual(p.state, "blocked")
        self.assertIsNone(p.reserve(snapshot(), now=NOW, actual_base=BASE))

    def test_quota_reserve(self):
        for remaining in (25, 15, 5, 0):
            with self.subTest(remaining=remaining):
                p = controller()
                self.assertIsNone(p.reserve(snapshot(remaining), now=NOW, actual_base=BASE))
                self.assertEqual(p.state, "blocked")

    def test_unknown_quota(self):
        p = controller(job("gemini-helium-low"))
        self.assertIsNone(p.reserve(snapshot(), now=NOW, actual_base=BASE))

    def test_stale_quota(self):
        s = snapshot()
        s["observed_at"] = NOW - 121
        self.assertIsNone(controller().reserve(s, now=NOW, actual_base=BASE))

    def test_expired_job(self):
        self.assertIsNone(controller().reserve(snapshot(), now=NOW+60, actual_base=BASE))

    def test_future_job(self):
        self.assertIsNone(controller().reserve(snapshot(), now=NOW-1, actual_base=BASE))

    def test_wrong_result_terminal(self):
        p = controller()
        p.reserve(snapshot(), now=NOW, actual_base=BASE)
        self.assertFalse(p.accept(body(result=88), now=NOW))
        self.assertEqual(p.state, "failed")
        self.assertFalse(p.accept(body(), now=NOW))

    def test_rejected_before_reservation(self):
        p = controller()
        self.assertFalse(p.accept(body(), now=NOW))

    def test_late_response(self):
        p = controller()
        p.reserve(snapshot(), now=NOW, actual_base=BASE)
        self.assertFalse(p.accept(body(), now=NOW+60))

    def test_clock_rollback(self):
        p = controller()
        p.reserve(snapshot(), now=NOW+2, actual_base=BASE)
        self.assertFalse(p.accept(body(), now=NOW+1))

    def test_cancel(self):
        for reserved in (False, True):
            p = controller()
            if reserved:
                p.reserve(snapshot(), now=NOW, actual_base=BASE)
            self.assertTrue(p.cancel())
            self.assertFalse(p.cancel())
            self.assertIsNone(p.reserve(snapshot(), now=NOW, actual_base=BASE))
            self.assertFalse(p.accept(body(), now=NOW))

    def test_concurrent_reservation(self):
        p = controller()
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: p.reserve(snapshot(), now=NOW, actual_base=BASE), range(32)))
        self.assertEqual(sum(r is not None for r in results), 1)

    def test_detached_payload(self):
        p = controller()
        reserved = p.reserve(snapshot(), now=NOW, actual_base=BASE)
        reserved["task"]["values"][0] = 0
        self.assertTrue(p.accept(body(), now=NOW))

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            c.make_job("a"*32, NOW, NOW+301, BASE, "gpt-6.2-sol")


if __name__ == "__main__":
    unittest.main()
