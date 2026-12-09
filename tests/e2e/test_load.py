"""Bounded read-only load sample with independent authenticated QA sessions."""
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
import json
import math
import os
from pathlib import Path
from statistics import median
from threading import Barrier
from time import perf_counter
import unittest
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener, HTTPCookieProcessor


class ConcurrentStockLoad(unittest.TestCase):
    def test_four_independent_sessions(self):
        self.assertEqual(os.environ.get("SAT_QA_DISPOSABLE"), "1")
        origin = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        self.assertIn(urlparse(origin).hostname, {"localhost", "127.0.0.1", "::1"})
        fixture = json.loads(Path(os.environ["SAT_QA_FIXTURE"]).read_text())
        password = os.environ["SAT_QA_PASSWORD"]
        query = urlencode({
            "template_id": fixture["template"],
            "warehouse_id": fixture["warehouse"],
            "values": ",".join(str(fixture[key]) for key in ("small", "red", "type")),
        })
        barrier = Barrier(4)

        def operator():
            opener = build_opener(HTTPCookieProcessor(CookieJar()))
            body = json.dumps({"jsonrpc": "2.0", "method": "call", "id": 1,
                               "params": {"db": "saturday", "login": "qa_stock",
                                          "password": password}}).encode()
            request = Request(origin + "/web/session/authenticate", data=body,
                              headers={"Content-Type": "application/json"})
            with opener.open(request, timeout=15) as response:
                self.assertTrue(json.load(response).get("result", {}).get("uid"))
            barrier.wait(timeout=30)
            durations = []
            for _ in range(12):
                start = perf_counter()
                with opener.open(origin + "/sat/api/stock?" + query, timeout=15) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn("no-store", response.headers.get("Cache-Control", ""))
                    result = json.load(response)
                    self.assertEqual(result["count"], 1)
                    row = result["rows"][0]
                    self.assertEqual((row["id"], row["onHand"], row["reserved"], row["available"]),
                                     (fixture["variant"], 100, 25, 75))
                durations.append((perf_counter() - start) * 1000)
            return durations

        with ThreadPoolExecutor(max_workers=4) as pool:
            samples = sorted(value for result in pool.map(lambda _: operator(), range(4))
                             for value in result)
        self.assertEqual(len(samples), 48)
        typical = median(samples)
        p95 = samples[math.ceil(len(samples) * .95) - 1]
        print(f"Concurrent stock load: 4 sessions, 48 reads; median={typical:.1f} ms, "
              f"p95={p95:.1f} ms, max={max(samples):.1f} ms")
        self.assertLess(typical, 300, "Typical latency exceeds target under this defined load")


if __name__ == "__main__":
    unittest.main()
