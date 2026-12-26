import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from build_plugin import build, SCRIPTS


class PluginTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        with ZipFile(build(self.root)) as archive:
            self.assertEqual(len(archive.namelist()), 8)
            self.assertIsNone(archive.testzip())
            archive.extractall(self.root)
        self.data = self.root / "data"
        self.data.mkdir()
        self.catalog = self.root / "skills/collection/data/catalog.json"
        self.set_cards({"A": ["Beta", "Ordinary"], "B": ["Beta", "Elite"]})
        self.current = self.data / "current.csv"
        self.current.write_text("card_name,quantity\nA,2\n")
        self.part = self.data / "part.csv"
        self.part.write_text("card_name,quantity\nA,1\nB,1\n")

    def set_cards(self, pairs):
        cards = {n: dict(name=n, category="Spell", rarity=r,
                         printings=[dict(set=e, finish="Standard")])
                 for n, (e, r) in pairs.items()}
        for name in ("Frog", "Future Token"):
            cards[name] = dict(name=name, category="Token")
        self.catalog.write_text(json.dumps(dict(metadata={"schemaVersion": 1, "catalogVersion": "test"},
            sets={e: {"name": e} for e, r in pairs.values()}, cards=cards)))

    def invoke(self, *args, version="1", identity="test", fail=False):
        result = subprocess.run([sys.executable, SCRIPTS + "library.py", identity, version, *args],
                                cwd=self.root, capture_output=True, text=True)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def test_partial_purchase_and_retry(self):
        self.invoke("begin", "offer")
        self.invoke("capture", self.part, "photo")
        self.invoke("capture", self.part, "photo", fail=True)
        self.part.write_text("card_name,quantity\nUnknown,1\n")
        self.invoke("capture", self.part, "voice")
        self.invoke("plan", fail=True)
        self.part.write_text("card_name,quantity\nA,2\na,1\n")
        self.invoke("capture", self.part, "voice", "--replace")
        row = self.invoke("plan")["result"]["rows"][0]
        self.assertEqual((row["take"], row["surplus"]), (2, 2))
        self.invoke("prepare", version="2", fail=True)
        self.invoke("prepare", "--exclude", "B")
        self.assertEqual(self.current.read_text(), "card_name,quantity\nA,2\n")
        self.invoke("verify", version="2", fail=True)
        proposed = self.data / "proposed.csv"
        content = proposed.read_bytes()
        proposed.unlink()
        self.invoke("resume", version="2", fail=True)
        self.invoke("resume")
        self.assertEqual(proposed.read_bytes(), content)
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.invoke("verify", identity="different", version="2", fail=True)
        self.assertEqual(self.invoke("verify", version="2")["copies"], 4)
        self.invoke("prepare", version="2", fail=True)

    def test_import_and_report(self):
        self.invoke("begin", "import")
        self.invoke("snapshot", self.part)
        self.invoke("prepare")
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 2)
        state = self.data / "session.json"
        receipt = state.read_bytes()
        self.assertEqual(self.invoke("lookup", self.part, version="2"), {"A": 1, "B": 1})
        self.invoke("missing", "--cost", version="2")
        exported = self.invoke("export", version="2")
        self.assertEqual(exported["copies"], 2)
        copy = self.root / exported["file"]
        self.assertEqual(copy.read_bytes(), self.current.read_bytes())
        self.assertEqual(state.read_bytes(), receipt)
        self.invoke("begin", "import", version="2")
        preview = self.invoke("snapshot", copy, version="2")["result"]
        self.assertEqual((preview["added"], preview["removed"]), ({}, {}))

    def test_purchase_records_actual_printings_and_uses_agreed_amount(self):
        header = "card_name,quantity,set,finish,product,printing_id,printed_at,notes\n"
        self.part.write_text(header + "A,4,Beta,Foil,,,,\nA,1,Beta,Standard,,,,\nB,3,,,,,,\n")
        (self.data / "preferences.json").write_text('{"targets":{"B":0}}')
        (self.data / "pricing-session.json").write_text('{"manual":{"A":11}}')
        self.invoke("begin", "offer")
        self.invoke("capture", self.part, "photo")
        plan = self.invoke("plan")["result"]
        self.assertEqual(plan["total_cents"], 22)
        self.part.write_text(header + "A,3,Beta,Foil,,,,\nB,3,,,,,,\n")
        result = self.invoke("prepare", "--keep", self.part,
                             "--agreed-amount", "30.50", "BRL")["result"]
        self.assertEqual(result["added"], {"A": 3, "B": 3})
        self.assertEqual((result["agreed_amount"], result["agreed_currency"]), ("30.50", "BRL"))
        self.assertNotIn("total_cents", result)
        self.assertNotIn(b"30.50", (self.data / "session.json").read_bytes())
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.assertIn("A,3,Beta,Foil", self.current.read_text())
        self.assertNotIn("Standard", self.current.read_text())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 8)

    def test_sealed_and_single_batch(self):
        self.current.write_text("card_name,quantity\n")
        self.part.write_text("card_name,quantity\nA,7\nFoot Soldier,1\nFrog,3\nFuture Token,1\n")
        self.invoke("begin", "sealed")
        self.invoke("begin", "offer", fail=True)
        self.invoke("capture", self.part, "photo")
        row, = self.invoke("plan")["result"]["rows"]
        self.assertEqual((row["binder"], row["boxes"], row["resell"]), (1, 3, 3))
        self.invoke("prepare")
        self.assertEqual((self.data / "proposed.csv").read_text(), "card_name,quantity\nA,4\n")

    def test_catalog_records_all_copies_with_printing_details(self):
        self.part.write_text(
            "card_name,quantity,set,finish,product,printing_id,printed_at,notes\n"
            "A,7,Beta,Foil,Booster,beta-foil,,Binder\nFrog,3,,,,,,\n")
        self.invoke("begin", "catalog")
        self.invoke("capture", self.part, "photo")
        self.assertEqual(self.invoke("plan")["result"]["rows"], [{"name": "A", "take": 7}])
        self.assertEqual(self.invoke("prepare")["result"]["added"], {"A": 7})
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.assertIn("A,7,Beta,Foil,Booster,beta-foil,,Binder", self.current.read_text())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 9)

    def test_sort_uses_personal_target_and_saves_confirmed_printings(self):
        (self.data / "preferences.json").write_text('{"targets":{"A":7}}')
        header = "card_name,quantity,set,finish,product,printing_id,printed_at,notes\n"
        self.part.write_text(header + "A,4,Beta,Foil,,,,\nA,4,Beta,Standard,,,,\n")
        self.invoke("begin", "sealed")
        self.invoke("capture", self.part, "photo")
        row, = self.invoke("plan")["result"]["rows"]
        self.assertEqual((row["take"], row["resell"]), (5, 3))
        self.invoke("prepare", fail=True)
        self.part.write_text(header + "A,5,Beta,Foil,,,,\n")
        self.invoke("prepare", "--keep", self.part, fail=True)
        self.part.write_text(header + "A,4,Beta,Foil,,,,\nA,2,Beta,Standard,,,,\n")
        self.assertEqual(self.invoke("prepare", "--keep", self.part)["result"]["added"], {"A": 6})
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.assertIn("A,4,Beta,Foil", self.current.read_text())
        self.assertIn("A,2,Beta,Standard", self.current.read_text())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 8)

    def test_partial_and_missing(self):
        self.set_cards({
            "A": ["Beta", "Ordinary"], "B": ["Beta", "Elite"], "C, D": ["Gothic", "Elite"]})
        self.part.write_text('\ufeffcard_name,quantity\na,2\n A ,2\n"C, D",1\nB,1\n')
        (self.data / "pricing-session.json").write_text('{"manual":{"A":11}}')
        self.invoke("begin", "offer")
        self.invoke("capture", self.part, "1")
        self.invoke("plan")
        state = self.data / "session.json"
        before = state.read_bytes()
        self.assertNotIn(b"unit_cents", before)
        result = self.invoke("missing", "--set", "Beta", "--rarity", "Ordinary")
        self.assertEqual(result["groups"]["Beta"]["Ordinary"]["copies"], 2)
        self.assertNotIn("subtotal_cents", result)
        self.invoke("prepare", "--exclude", "typo", fail=True)
        self.assertEqual(state.read_bytes(), before)
        selected = self.invoke("prepare", "--exclude", "b", "--exclude", "C, D")
        self.assertEqual(selected["result"]["total_cents"], 22)
        self.assertNotIn(b"total_cents", state.read_bytes())

    def test_missing_uses_same_personal_targets_with_and_without_cost(self):
        (self.data / "preferences.json").write_text(
            '{"targets":{"A":5,"B":0}}')
        (self.data / "pricing-session.json").write_text('{"manual":{"A":11}}')

        def quantities(report):
            return {row["name"]: row["take"]
                    for edition in report["groups"].values()
                    for rarity in edition.values() for row in rarity["rows"]}

        counts = self.invoke("missing", "--set", "Beta")
        priced = self.invoke("missing", "--set", "Beta", "--cost")
        self.assertEqual(quantities(counts), {"A": 3})
        self.assertEqual(quantities(priced), quantities(counts))
        self.assertNotIn("subtotal_cents", counts)
        self.assertEqual(priced["total_cents"], 33)

    def test_manage_saved_preferences_and_verify_readback(self):
        prefs = self.data / "preferences.json"
        proposed = self.data / "proposed-preferences.json"
        self.current.unlink()
        self.assertEqual(self.invoke("preferences")["effective_price_field"], "lowPrice")
        self.invoke("preferences", "--target", "Unknown", "2", fail=True)
        self.invoke("preferences", "--target", "A", "-1", fail=True)
        self.assertFalse(proposed.exists())

        self.assertEqual(self.invoke("preferences", "--target", "a", "0")["proposed"],
                         {"targets": {"A": 0}})
        self.assertFalse(prefs.exists())
        self.invoke("preferences", "--verify", fail=True)
        prefs.write_text('{"targets":{"A":1}}')
        self.invoke("preferences", "--verify", fail=True)
        prefs.write_bytes(proposed.read_bytes())
        self.assertTrue(self.invoke("preferences", "--verify")["verified"])
        self.assertEqual(self.invoke("preferences", "--price", "marketPrice")["proposed"],
                         {"targets": {"A": 0}, "priceField": "marketPrice"})
        prefs.write_bytes(proposed.read_bytes())
        self.assertEqual(self.invoke("preferences", "--reset-target", "A")["proposed"],
                         {"priceField": "marketPrice"})
        self.assertEqual(self.invoke("preferences", "--reset-price")["proposed"],
                         {"targets": {"A": 0}})
        self.assertEqual(self.invoke("preferences", "--reset-all")["proposed"], {})

    def test_session_price_override_is_isolated_and_resettable(self):
        prefs = self.data / "preferences.json"
        prefs.write_text('{"priceField":"marketPrice","targets":{"A":3}}')
        before = prefs.read_bytes()
        session = self.data / "pricing-session.json"
        session.write_text('{"manual":{"A":11}}')
        result = self.invoke("preferences", "--session-price", "midPrice")
        self.assertEqual(result["saved_price_field"], "marketPrice")
        self.assertEqual(result["effective_price_field"], "midPrice")
        self.assertEqual(json.loads(session.read_text()), {"priceField": "midPrice"})
        result = self.invoke("preferences", "--reset-session-price")
        self.assertIsNone(result["session_price_field"])
        self.assertEqual(result["effective_price_field"], "marketPrice")
        self.assertEqual(prefs.read_bytes(), before)
        self.assertFalse((self.data / "proposed-preferences.json").exists())

    def test_session_price_override_isolated_from_preferences(self):
        prefs = self.data / "preferences.json"
        prefs.write_text('{"priceField":"marketPrice"}')
        session = self.data / "pricing-session.json"
        quotes = self.data / "quotes.json"
        quotes.write_text(json.dumps(dict(catalogVersion="test", priceField="marketPrice",
                                          quotes={"A": 25, "B": 100})))
        self.invoke("begin", "offer")
        self.invoke("capture", self.part, "1")
        self.assertEqual(self.invoke("plan")["result"]["total_cents"], 125)
        session.write_text('{"priceField":"lowPrice"}')
        self.assertEqual(self.invoke("plan")["result"]["unpriced"], ["A", "B"])
        session.unlink()
        self.assertEqual(self.invoke("plan")["result"]["total_cents"], 125)
        self.assertEqual(json.loads(prefs.read_text()), {"priceField": "marketPrice"})

    def test_curiosa(self):
        catalog = json.loads(self.catalog.read_text())
        catalog["cards"]["B"]["printings"][0].update(id="b-beta", product="Booster")
        self.catalog.write_text(json.dumps(catalog))
        source = ("\ufeffCard Name,Card Slug,Quantity,Set Name,Printed At,Product,Finish,Notes\n"
                  "B,b,3,Beta,2024-01-01,Booster,Standard,Keep\n"
                  "b,b,2,Gothic,,PreconstructedDeck,Standard,\n"
                  "A,a,4,Beta,,Booster,Foil,\n"
                  "A,a,1,Promo,,DraftKit,Standard,\n"
                  "Foot Soldier,t,2,Beta,,Booster,Standard,\n")
        self.part.write_text(source)
        self.invoke("begin", "curiosa")
        result = self.invoke("snapshot", self.part)["result"]
        self.assertEqual(result["added"], {"A": 3, "B": 5})
        self.assertEqual(len(result["excluded"]), 0)
        self.invoke("prepare")
        self.assertEqual(self.part.read_text(), source)
        proposed = self.data / "proposed.csv"
        self.assertIn("A,4,Beta,Foil,Booster", proposed.read_text())
        self.assertIn("B,3,Beta,Standard,Booster,b-beta,2024-01-01,Keep", proposed.read_text())
        self.assertIn("B,2,Gothic,Standard,PreconstructedDeck", proposed.read_text())
        self.current.write_text("card_name,quantity\nA,5\nB,5\n")
        self.invoke("verify", version="2", fail=True)
        self.current.write_bytes(proposed.read_bytes())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 10)
        export = self.root / self.invoke("export")["file"]
        self.assertEqual(export.read_bytes(), proposed.read_bytes())
        self.assertFalse(self.invoke("preview-import", export)["changed"])

    def test_initial_import_preview_is_read_only(self):
        self.current.unlink()
        result = self.invoke("preview-import", self.part)
        self.assertEqual((result["copies"], result["names"]), (2, 2))
        self.assertEqual(list(self.data.iterdir()), [self.part])
        result = self.invoke("preview-import", self.part, "--stage-new")
        self.assertTrue((self.root / result["file"]).exists())
        self.assertFalse(self.current.exists())
        self.assertFalse((self.data / "session.json").exists())

    def test_unknown_and_stale_import(self):
        self.invoke("begin", "import")
        self.part.write_text("card_name,quantity\nUnknown,1\n")
        self.assertTrue(self.invoke("snapshot", self.part)["result"]["unresolved"])
        self.invoke("prepare", fail=True)
        self.part.write_text("card_name,quantity\nA,1\n")
        self.invoke("snapshot", self.part)
        self.current.write_text("card_name,quantity\nA,4\n")
        self.invoke("prepare", fail=True)

    def test_unpriced_and_exclusion(self):
        self.set_cards({"A": ["Beta", "Exceptional"], "B": ["Beta", "Elite"]})
        self.invoke("begin", "offer")
        self.invoke("capture", self.part, "1")
        self.assertIn("A", self.invoke("plan")["result"]["unpriced"])
        result = self.invoke("prepare", "--exclude", "A")
        self.assertEqual(result["result"]["rows"][0]["name"], "B")
        self.assertEqual(result["result"]["unpriced"], ["B"])
        self.assertIsNone(result["result"]["total_cents"])
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.assertEqual(self.invoke("verify", version="2")["copies"], 3)

    def test_abandon_and_bad_rows(self):
        self.invoke("begin", "sealed")
        for line in ["B,0", "B,-1", "B,1,2", "B,1.5"]:
            self.part.write_text("card_name,quantity\n" + line)
            self.invoke("capture", self.part, "1", fail=True)
        self.invoke("abandon")
        self.invoke("begin", "offer")
        self.assertEqual(self.invoke("inspect")["copies"], 2)

    def test_packaged_catalog_in_fresh_workspace(self):
        with ZipFile(build(self.root)) as archive:
            archive.extract("skills/collection/data/catalog.json", self.root)
        self.current.write_text("card_name,quantity\nFireball,3\nFrog,1\n")
        self.assertEqual(self.invoke("inspect")["copies"], 3)
        self.assertFalse((self.data / "catalog.json").exists())
