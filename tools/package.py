"""Build a reproducible installable ZIP from the checked-out mod source."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = ("mod.json", "run.json", "shop.json", "menus.json", "relics.json", "achievements.json", "ART-SOURCES.md")
CODE_SUFFIXES = {".js", ".json", ".lua", ".py", ".svg"}


def package(destination):
    paths = [ROOT / file for file in ROOT_FILES]
    for folder in ("code", "rules", "assets"):
        paths.extend(file for file in (ROOT / folder).rglob("*")
                     if file.is_file() and file.suffix in CODE_SUFFIXES)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(paths):
            member = ZipInfo(path.relative_to(ROOT).as_posix())
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            data = path.read_text(encoding="utf-8-sig").encode("utf-8")
            archive.writestr(member, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def main():
    manifest = json.loads((ROOT / "mod.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(f"Powered-Runs-{manifest['version']}.zip"))
    args = parser.parse_args()
    package(args.out)


if __name__ == "__main__":
    main()
