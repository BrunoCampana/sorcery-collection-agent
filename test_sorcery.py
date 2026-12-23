import tempfile
import unittest
from pathlib import Path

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


class PolicyTests(unittest.TestCase):
    def test_tokens_avatar(self):
        names = ["Lance", "Skeleton", "Footsoldier", "Hero"]
        cards = s.catalog([dict(name=n, printings=[{"set": {"name": "Beta"}}],
                                engine=dict(type="Avatar" if n == "Hero" else "Minion",
                                            rarity="Ordinary")) for n in names])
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
        self.assertEqual(p.extract(CARDS, groups, [], "test")["low"], {})
        result = p.extract(CARDS, groups, ["A", "B"], "test")
        self.assertEqual(result["low"], {"A": 201})
        self.assertEqual(result["averages"]["Beta"]["Ordinary"], 10)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        import unittest.mock as mock
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        patch = mock.patch.object(s, "DATA", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.inventory = self.root / "collection.csv"
        self.offer = self.root / "offer.csv"
        self.pending = self.root / "pending.json"
        self.cards = dict(CARDS, **{"C, D": ["Gothic", "Elite"]})
        s.save(self.root / "catalog.json", self.cards)

    def command(self, action, **kwargs):
        from argparse import Namespace
        return s.run(Namespace(action=action, **kwargs))

    def test_sealed(self):
        self.command("init")
        with self.assertRaises(FileExistsError):
            self.command("init")
        self.offer.write_text("card_name,quantity\nB,7\nLance,1\nSkeleton,2\n Footsoldier ,3\n")
        row = self.command("plan", offer=self.offer, sealed=True)["rows"][0]
        self.assertEqual((row["binder"], row["boxes"], row["resell"]), (1, 4, 2))
        with self.assertRaises(ValueError):
            self.command("plan", offer=self.offer, sealed=True)
        before = self.inventory.read_bytes()
        self.command("apply", exclude=[])
        self.assertEqual(next(self.root.glob("*.bak")).read_bytes(), before)
        self.assertEqual(s.counts(self.inventory, self.cards), {"B": 5})
        with self.assertRaises(FileNotFoundError):
            self.command("apply", exclude=[])

    def test_partial_and_missing(self):
        self.inventory.write_text("card_name,quantity\nB,3\n")
        self.offer.write_text('\ufeffcard_name,quantity\nb,2\n B ,2\n"C, D",1\nA,1\n')
        s.save(self.root / "prices.json", {"averages": {"Beta": {"Ordinary": 11}}})
        row = self.command("plan", offer=self.offer, sealed=False)["rows"][0]
        self.assertEqual((row["take"], row["surplus"]), (2, 2))
        before = self.pending.read_bytes()
        result = self.command("missing", set="Beta", rarity="Ordinary", cost=False)
        self.assertEqual(result["groups"]["Beta"]["Ordinary"]["copies"], 2)
        self.assertNotIn("subtotal_cents", result)
        self.assertEqual(self.pending.read_bytes(), before)
        self.assertEqual(s.counts(self.inventory, self.cards), {"B": 3})
        registered = self.command("apply", exclude=["a", "C, D"])
        self.assertEqual(registered["total_cents"], 22)
        self.assertEqual(s.counts(self.inventory, self.cards), {"B": 5})

    def test_import(self):
        kwargs = dict(source=self.offer, columns=["Name", "Count"], include=["Finish=Regular"])
        source = "Name,Count,Finish\nB,3,Regular\nA,4,Foil\n"
        self.offer.write_text(source + "Unknown,1,Regular\n")
        result = self.command("import", **kwargs)
        self.assertFalse(result["ready"])
        self.assertFalse(self.pending.exists())
        self.offer.write_text(source)
        for _ in range(2):
            result = self.command("import", **kwargs)
            self.assertEqual(len(result["excluded"]), 1)
            self.command("confirm-import")
            self.assertEqual(s.counts(self.inventory, self.cards), {"B": 3})
            self.assertEqual(self.offer.read_text(), source)
        self.command("import", **kwargs)
        self.inventory.write_text("card_name,quantity\nA,2\n")
        with self.assertRaises(ValueError):
            self.command("confirm-import")

    def test_verification_failure(self):
        from unittest.mock import patch
        self.command("init")
        self.offer.write_text("card_name,quantity\nA,1\n")
        self.command("plan", offer=self.offer, sealed=False)
        with patch.object(s, "counts", side_effect=[{}, {}]):
            with self.assertRaisesRegex(ValueError, "Verification"):
                self.command("apply", exclude=[])
        self.assertTrue(self.pending.exists())
        with self.assertRaisesRegex(ValueError, "changed"):
            self.command("apply", exclude=[])
        self.assertEqual(s.counts(self.inventory, self.cards), {"A": 1})

    def test_cache_preserved(self):
        from unittest.mock import patch
        import io
        with patch.object(s, "urlopen", return_value=io.BytesIO(b"[]")):
            with self.assertRaises(ValueError):
                self.command("sync")
        self.assertEqual(s.read(self.root / "catalog.json"), self.cards)

    def test_unresolved_and_preview(self):
        self.command("init")
        self.offer.write_text("card_name,quantity\nA,4\nB,1\n")
        s.save(self.root / "prices.json", {"flagged": ["A"]})
        self.command("plan", offer=self.offer, sealed=False)
        with self.assertRaises(ValueError):
            self.command("apply", exclude=[])
        preview = self.command("apply", exclude=["A"], preview=True)
        self.assertEqual(s.counts(self.inventory, self.cards), {})
        self.assertEqual(preview, self.command("apply", exclude=["A"]))

    def test_abandon_and_bad_rows(self):
        self.command("init")
        self.offer.write_text("card_name,quantity\nB,2\n")
        self.command("plan", offer=self.offer, sealed=True)
        self.command("abandon")
        for line in ["B,0", "B,-1", "B,1,2", "Bx,1", "B,1.5"]:
            self.offer.write_text("card_name,quantity\n" + line)
            with self.assertRaises(ValueError):
                self.command("plan", offer=self.offer, sealed=True)
            self.assertFalse(self.pending.exists())
        self.assertEqual(s.counts(self.inventory, self.cards), {})

    def test_curiosa(self):
        self.offer.write_text("\ufeff" + ",".join(s.CURIOSA) + "\n"
                              "B,b,3,Beta,,Booster,Standard,\n"
                              "b,b,2,Gothic,,PreconstructedDeck,Standard,\n"
                              "A,a,4,Beta,,Booster,Foil,\n"
                              "A,a,1,Promo,,DraftKit,Standard,\n"
                              "Foot Soldier,t,2,Beta,,Booster,Standard,\n")
        preview = self.command("import", source=self.offer, columns=None,
                               include=[], curiosa=True)
        self.assertEqual(preview["source_copies"], 12)
        self.assertEqual(preview["ignored_tokens"], 2)
        self.assertEqual(preview["added"], {"B": 5})
        self.assertEqual(len(preview["excluded"]), 2)
        self.assertFalse(self.inventory.exists())
        self.command("confirm-import")
        self.assertEqual(s.counts(self.inventory, self.cards), {"B": 5})

    def test_all_official_tokens(self):
        from unittest.mock import patch
        records = [dict(name=f"Card {i}", engine=dict(type="Minion", rarity="Ordinary"),
                        printings=[{"set": {"name": edition}}])
                   for i, edition in enumerate(s.SETS)]
        records.append(dict(records[0], name="Future Token",
                            engine=dict(category="Token", type="Minion", rarity="Elite")))
        with patch.object(s, "TOKENS", s.TOKENS.copy()):
            (self.root / "catalog.json").unlink()
            s.refresh_catalog(self.root / "catalog.json", records)
            self.command("init")
            self.offer.write_text("card_name,quantity\nFuture Token,2\nFrog,3\n"
                                  "Bruin,1\nTawny,1\nFoot Soldier,5\nCard 0,1\n")
            rows = self.command("plan", offer=self.offer, sealed=True)["rows"]
            self.assertEqual([r["name"] for r in rows], ["Card 0"])
            self.command("apply", exclude=[])
            self.assertEqual(s.counts(self.inventory, {"Card 0": []}), {"Card 0": 1})
