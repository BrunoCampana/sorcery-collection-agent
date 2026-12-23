import tempfile
import unittest
from pathlib import Path

import sorcery as s

CARDS = {"A": ["Beta", "Exceptional"], "B": ["Beta", "Ordinary"]}


class CollectionTests(unittest.TestCase):
    def test_threshold(self):
        for cents, expected in [(200, 4), (201, 3)]:
            result = s.plan(CARDS, {}, {"A": 5}, {"low": {"A": cents}})
            self.assertEqual(result["total_cents"], cents * expected)

    def test_average_and_limit(self):
        prices = {"low": {"B": 999}, "averages": {"Beta": {"Ordinary": 12}}}
        result = s.plan(CARDS, {"B": 4}, {"B": 3}, prices)
        self.assertEqual(result["total_cents"], 12)
        self.assertEqual(result["rows"][0]["surplus"], 2)

    def test_missing_quote(self):
        self.assertIsNone(s.plan(CARDS, {}, {"A": 1}, {})["total_cents"])

    def test_partial_and_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            inventory = Path(folder) / "collection.csv"
            pending = Path(folder) / "pending.json"
            inventory.write_text("card_name,quantity\na,1\nA,1\n")
            owned = s.counts(inventory, CARDS)
            self.assertEqual(owned["A"], 2)
            batch = dict(before=s.digest(inventory), owned=owned,
                         **s.plan(CARDS, owned, {"A": 4, "B": 3}, {}))
            s.save(pending, batch)
            with self.assertRaises(ValueError):
                s.apply(inventory, pending, {"typo"})
            s.apply(inventory, pending, {"B"})
            self.assertEqual(s.counts(inventory, CARDS), {"A": 4})
            s.save(pending, batch)
            with self.assertRaises(ValueError):
                s.apply(inventory, pending, set())
