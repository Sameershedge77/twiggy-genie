"""White-box invariants on a private temporary SQLite file."""

import unittest, tempfile, time
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import os
os_guard = os.environ.get("DATABASE_URL")
if os_guard:
    raise RuntimeError("Unset DATABASE_URL before running local tests")
import commerce as c
from main import fresh


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old = c.db
        self.addCleanup(setattr, c, "db", old)
        c.db = tmp.name + "/test.db"
        source = c.sqlite3.connect(old)
        dest = c.connect()
        for (statement,) in source.execute(
            "SELECT sql FROM sqlite_master WHERE type='table'"
        ):
            dest.execute(statement)
        dest.close()
        source.close()
        fresh(c.Profile())
        c.uid.set(1)
        c.add_to_cart("D0001")

    def test_expiration(self):
        k = c.preview_order().confirmation_id
        with patch("commerce.time.time", return_value=time.time() + 301):
            self.assertFalse(c.place_order(k).ok)

    def test_race(self):
        k = c.preview_order().confirmation_id

        def submit(_):
            c.uid.set(1)
            return c.place_order(k).ok

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(submit, range(4))), 1)

    def test_clock(self):
        start = time.time()
        with patch("commerce.time.time", return_value=start):
            c.place_order(c.preview_order().confirmation_id)
        for i, stage in enumerate(c.stages):
            with patch("commerce.time.time", return_value=start + 20 * i):
                self.assertEqual(c.track_order().status, stage)
        with patch("commerce.time.time", return_value=start + 50):
            self.assertFalse(c.cancel_order("missing").ok)

    def test_injection(self):
        for r in c.restaurants.values():
            if len(r["description"]) > 68:
                with c.state(True) as s:
                    s["profile"]["city"] = r["city"]
                payload = c.get_menu(r["id"]).model_dump_json()
                self.assertNotIn("description", payload)
                self.assertNotIn(r["description"], payload)
                with c.state() as s:
                    self.assertFalse(s["orders"])
                    self.assertEqual(s["profile"]["address"], "City centre")

    def test_budget(self):
        with c.state(True) as s:
            s["profile"]["budget"] = 200
        p = c.preview_order()
        self.assertTrue(p.extra_confirmation_required)
        self.assertFalse(c.place_order(p.confirmation_id).ok)
        self.assertTrue(c.place_order(p.confirmation_id, True).ok)

    def test_filters(self):
        for r in c.search_restaurants(
            max_price=300, min_rating=4, max_eta_minutes=30, allergens=["peanut"]
        ).restaurants:
            self.assertGreaterEqual(r.rating, 4)
            for d in r.dishes:
                self.assertLessEqual(d.price, 300)
                self.assertLessEqual(d.eta_minutes, 30)
                self.assertNotIn("peanut", d.allergens)


if __name__ == "__main__":
    unittest.main()
