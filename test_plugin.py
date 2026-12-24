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
            self.assertEqual(len(archive.namelist()), 7)
            self.assertIsNone(archive.testzip())
            archive.extractall(self.root)
        self.data = self.root / "data"
        self.data.mkdir()
        (self.data / "tokens.json").write_text("[]")
        (self.data / "catalog.json").write_text('{"A":["Beta","Ordinary"],"B":["Beta","Elite"]}')
        self.current = self.data / "current.csv"
        self.current.write_text("card_name,quantity\nA,3\n")
        self.part = self.data / "part.csv"
        self.part.write_text("card_name,quantity\nA,1\nB,1\n")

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
        self.assertEqual(self.current.read_text(), "card_name,quantity\nA,3\n")
        self.invoke("verify", version="2", fail=True)
        proposed = self.data / "proposed.csv"
        content = proposed.read_bytes()
        proposed.unlink()
        self.invoke("resume", version="2", fail=True)
        self.invoke("resume")
        self.assertEqual(proposed.read_bytes(), content)
        self.current.write_bytes((self.data / "proposed.csv").read_bytes())
        self.invoke("verify", identity="different", version="2", fail=True)
        self.assertEqual(self.invoke("verify", version="2")["copies"], 5)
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
