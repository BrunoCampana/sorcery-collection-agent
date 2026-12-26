import sys
import tempfile
import unittest
from pathlib import Path

from build_plugin import PLUGIN, SCRIPTS

sys.path.insert(0, str(PLUGIN / SCRIPTS))
import sorcery as s

CARDS = {"A": ["Beta", "Exceptional"], "B": ["Beta", "Ordinary"]}


class CollectionTests(unittest.TestCase):
    def test_individual_low_keeps_playset(self):
        for cents, expected in [(200, 3), (201, 3)]:
            result = s.plan(CARDS, {}, {"A": 5}, {"manual": {"A": cents}})
            self.assertEqual(result["total_cents"], cents * expected)

    def test_ordinary_and_limit(self):
        prices = {"manual": {"B": 999}}
        result = s.plan(CARDS, {"B": 3}, {"B": 3}, prices)
        self.assertEqual(result["total_cents"], 999)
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
        result = s.plan(cards, {}, dict.fromkeys(names, 3), {"manual": {"Hero": 50}})
        self.assertEqual(result["total_cents"], 50)
        self.assertEqual(result["rows"][0]["surplus"], 2)

    def test_exceptionals(self):
        prices = {"manual": {"A": 300}}
        self.assertEqual(s.plan(CARDS, {"A": 2}, {"A": 2}, prices)["total_cents"], 300)
        for cents, expected in [(200, 1), (201, 1), (None, 1)]:
            prices["manual"]["A"] = cents
            result = s.plan(CARDS, {"A": 2}, {"A": 1}, prices)
            self.assertEqual(result["rows"][0]["take"], expected)
            if cents is None:
                self.assertEqual(result["unpriced"], ["A"])
                self.assertIsNone(result["total_cents"])

    def test_pricing(self):
        cards = dict(CARDS, C=["Beta", "Elite"])
        result = s.plan(cards, {"C": 1}, {"C": 3, "B": 2}, {"manual": {"C": 125}})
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
        result = p.extract(CARDS, groups, "test", {23336: "Beta"}, {})
        self.assertEqual(result["quotes"], {"A": 201, "B": 10})
        prices[1]["marketPrice"] = 3.50
        result = p.extract(CARDS, groups, "test", {23336: "Beta"}, {}, "marketPrice")
        self.assertEqual(result["quotes"], {"A": 350})

    def test_price_field_precedence(self):
        prefs = {"priceField": "marketPrice"}
        self.assertEqual(s.price_field({}, {}), "lowPrice")
        self.assertEqual(s.price_field(prefs, {}), "marketPrice")
        self.assertEqual(s.price_field(prefs, {"priceField": "midPrice"}), "midPrice")
        self.assertEqual(prefs, {"priceField": "marketPrice"})
        with self.assertRaises(ValueError):
            s.price_field({"priceField": "average"}, {})

    def test_snapshot_verification_failure(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "proposed.csv"
            with patch.object(s, "scan_inventory", return_value=({}, [], [])):
                with self.assertRaisesRegex(ValueError, "Verification"):
                    s.write_inventory(output, {("A",): 1}, CARDS)
            with self.assertRaises(FileExistsError):
                s.write_inventory(output, {("A",): 2}, CARDS)

    def test_catalog_scope(self):
        data = s.load_catalog()
        cards = s.catalog(data)
        self.assertEqual(cards["Fireball"], ["Beta", "Exceptional"])
        self.assertNotIn("Frog", cards)
        self.assertEqual(cards["Avatar of Air"], ["Alpha", "Avatar"])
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

    def test_playsets_and_printed_names(self):
        cards = s.catalog(s.load_catalog())
        self.assertEqual(cards["Erik's Curiosa"], ["Alpha", "Unique"])
        self.assertEqual(cards["Apprentice Wizard"], ["Beta", "Ordinary"])
        courts = ["Court of Equity", "Mobbed Court", "Mock Court", "Overflowing Court"]
        for name in courts:
            self.assertEqual(cards[name], ["Promo", "Elite"])
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.csv"
            source.write_text("card_name,quantity\nApprentice Wizard,3\nApurrentice Wizard,1\n"
                              "Grandmeowster Wizard,1\n")
            owned = s.counts(source, cards)
        self.assertEqual(owned, {"Apprentice Wizard": 4, "Grandmaster Wizard": 1})
        plan = s.plan(cards, owned, dict.fromkeys(courts + ["Apprentice Wizard"], 5), {})
        self.assertEqual([r["take"] for r in plan["rows"]], [2, 2, 2, 2, 0])

    def test_promo_low_requires_matching_product(self):
        import sync_prices as p
        cards = {"Mock Court": ["Promo", "Elite"]}
        products = [dict(name="Mock Court", groupId=23514, categoryId=77, productId=1,
                         extendedData=[dict(name="Rarity", value="Promo")])]
        quotes = [dict(productId=1, subTypeName="Normal", lowPrice=2.75)]
        result = p.extract(cards, {23514: (products, quotes)}, "test",
                           {23514: "Promo"}, {("Promo", "Mock Court"): 1})
        self.assertEqual(result["quotes"]["Mock Court"], 275)
