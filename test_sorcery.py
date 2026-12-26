import sys
import tempfile
import unittest
from pathlib import Path

from build_plugin import PLUGIN, SCRIPTS

sys.path.insert(0, str(PLUGIN / SCRIPTS))
import sorcery as s

CARDS = {"A": ["Beta", "Exceptional"], "B": ["Beta", "Ordinary"]}


class CollectionTests(unittest.TestCase):
    def test_threshold(self):
        for cents, expected in [(200, 4), (201, 3)]:
            result = s.plan(CARDS, {}, {"A": 5}, {"flagged": ["A"], "low": {"A": cents}})
            self.assertEqual(result["total_cents"], cents * expected)

    def test_average_and_limit(self):
        prices = {"low": {"B": 999}, "averages": {"Beta": {"Ordinary": 12}}}
        result = s.plan(CARDS, {"B": 4}, {"B": 3}, prices)
        self.assertEqual(result["total_cents"], 12)
        self.assertEqual(result["rows"][0]["surplus"], 2)

    def test_missing_quote(self):
        self.assertIsNone(s.plan(CARDS, {}, {"A": 1}, {})["total_cents"])

class PolicyTests(unittest.TestCase):
    def test_tokens_avatar(self):
        names = ["Lance", "Skeleton", "Footsoldier", "Hero"]
        cards = s.catalog({"sets": {"002": {"name": "Beta"}}, "cards": {
            n: dict(name=n, category="Avatar" if n == "Hero" else "Token",
                    rarity="Ordinary", printings=[dict(set="002", finish="Standard")])
            for n in names}})
        self.assertEqual(cards, {"Hero": ["Beta", "Avatar"]})
        result = s.plan(cards, {}, dict.fromkeys(names, 3), {"low": {"Hero": 50}})
        self.assertEqual(result["total_cents"], 50)
        self.assertEqual(result["rows"][0]["surplus"], 2)

    def test_exceptionals(self):
        prices = {"averages": {"Beta": {"Exceptional": 400}}, "low": {"A": 300}}
        self.assertEqual(s.plan(CARDS, {"A": 3}, {"A": 2}, prices)["total_cents"], 400)
        prices["flagged"] = ["A"]
        for cents, expected in [(200, 1), (201, 0), (None, None)]:
            prices["low"]["A"] = cents
            result = s.plan(CARDS, {"A": 3}, {"A": 1}, prices)
            self.assertEqual(result["rows"][0]["take"], expected)
            if cents is None:
                self.assertEqual(result["unresolved"], ["A"])
                self.assertIsNone(result["total_cents"])

    def test_pricing(self):
        cards = dict(CARDS, C=["Beta", "Elite"])
        result = s.plan(cards, {"C": 1}, {"C": 3, "B": 2}, {"low": {"C": 125, "B": 12}})
        self.assertEqual(result["rows"][0]["line_usd"], "$1.25")
        self.assertEqual(result["unpriced"], ["B"])
        self.assertEqual(result["subtotal_cents"], 125)
        self.assertIsNone(result["total_cents"])

    def test_bulk(self):
        import sync_prices as p
        products = [dict(productId=i, name=n, categoryId=77, groupId=23336,
                         extendedData=[dict(name="Rarity", value=CARDS[n][1])])
                    for i, n in enumerate(CARDS)]
        prices = [dict(productId=i, subTypeName=finish, lowPrice=value)
                  for i, finish, value in [(0, "Foil", 42), (0, "Normal", 2.01),
                                           (1, "Normal", 0.1)]]
        groups = {23336: (products, prices)}
        self.assertEqual(p.extract(CARDS, groups, [], "test", {23336: "Beta"}, {})["low"], {})
        result = p.extract(CARDS, groups, ["A", "B"], "test", {23336: "Beta"}, {})
        self.assertEqual(result["low"], {"A": 201})
        self.assertEqual(result["averages"]["Beta"]["Ordinary"], 10)


    def test_snapshot_verification_failure(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "proposed.csv"
            with patch.object(s, "counts", return_value={}):
                with self.assertRaisesRegex(ValueError, "Verification"):
                    s.write_snapshot(output, {"A": 1}, CARDS)
            with self.assertRaises(FileExistsError):
                s.write_snapshot(output, {"A": 2}, CARDS)

    def test_catalog_scope(self):
        data = s.load_catalog()
        cards = s.catalog(data)
        self.assertEqual(cards["Fireball"], ["Beta", "Exceptional"])
        self.assertNotIn("Frog", cards)
        self.assertNotIn("Avatar of Air", cards)
        self.assertTrue(any(p["product"] == "Dust" for card in data["cards"].values()
                            for p in card["printings"]))

    def test_catalog_integrity(self):
        data = s.load_catalog()
        ids = set()
        for card in data["cards"].values():
            for printing in card["printings"]:
                self.assertIn(printing["set"], data["sets"])
                self.assertNotIn(printing["id"], ids)
                ids.add(printing["id"])

    def test_ambiguous_product_mapping(self):
        from update_catalog import generate
        record = dict(name="Test", slug="test", engine=dict(type="Site", category="Site",
                      rarity="Elite"), printings=[dict(id=i, set=dict(code="002", name="Beta"),
                      meta=dict(finish="Standard", product="Booster")) for i in ("a", "b")])
        data = generate([record], {("002", "Test", "Standard", None): {10}})
        for printing in data["cards"]["test"]["printings"]:
            self.assertIsNone(printing["tcgplayerProductId"])

    def test_missing_promo_printing_blocks_update(self):
        from copy import deepcopy
        from update_catalog import validate_update
        old = s.load_catalog()
        new = deepcopy(old)
        card = next(c for c in new["cards"].values()
                    if len(c["printings"]) > 1 and any(p["product"] == "Dust" for p in c["printings"]))
        card["printings"] = [p for p in card["printings"] if p["product"] != "Dust"]
        with self.assertRaisesRegex(ValueError, "lost printings"):
            validate_update(old, new)
