"""Build the portable plugin directly from the plugin directory."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugin"
SCRIPTS = "skills/collection/scripts/"


def build(directory):
    manifest = json.loads((PLUGIN / "plugin.json").read_text())
    files = ("plugin.json", "assets/cards.svg", "skills/collection/SKILL.md",
             "skills/collection/data/catalog.json", SCRIPTS + "library.py", SCRIPTS + "sorcery.py", SCRIPTS + "sync_prices.py")
    directory.mkdir(exist_ok=True)
    path = directory / f"{manifest['name']}-{manifest['version']}.zip"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(PLUGIN / name, name)
        archive.write(ROOT / "LICENSE", "LICENSE")
    return path


if __name__ == "__main__":
    print(build(ROOT / "dist"))
