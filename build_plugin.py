"""Build the portable plugin from an explicit list of public sources."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugin"
SCRIPTS = "skills/collection/scripts/"


def build(directory):
    manifest = json.loads((PLUGIN / "plugin.json").read_text())
    files = {name: PLUGIN / name for name in (
        "plugin.json", "assets/cards.svg", "skills/collection/SKILL.md", SCRIPTS + "library.py")}
    files["LICENSE"] = ROOT / "LICENSE"
    for script in ("sorcery.py", "sync_prices.py"):
        files[SCRIPTS + script] = ROOT / script
    directory.mkdir(exist_ok=True)
    path = directory / f"{manifest['name']}-{manifest['version']}.zip"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        for name, source in files.items():
            archive.write(source, name)
    return path


if __name__ == "__main__":
    print(build(ROOT / "dist"))
