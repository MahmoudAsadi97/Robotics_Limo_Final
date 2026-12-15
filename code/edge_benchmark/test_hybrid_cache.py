import unittest

from lelan_hybrid import time_cache


class CacheTests(unittest.TestCase):
    def test_complete_ordered_cycles_and_warmup_exclusion(self):
        class FakePolicy:
            prompt = None

            def predict(self, rgb, prompt):
                self.prompt = prompt

        import itertools
        ticks = itertools.count(0, 1000000)
        samples = [(None, prompt) for prompt in ("cup", "cup", "bottle", "bottle")]
        result = time_cache(FakePolicy(), samples, 2, 2, lambda: None, lambda: next(ticks))
        self.assertEqual(len(result["raw"]), 8)
        self.assertEqual([x["cycle"] for x in result["raw"]], [0]*4 + [1]*4)
        self.assertEqual([x["cache_hit"] for x in result["raw"]], [False, True]*4)
        self.assertEqual(result["by_cache"]["hit"]["calls"], 4)
        self.assertEqual(result["by_cache"]["miss"]["latency_mean_ms"], 1.0)
