"""Verify that Unity plugin defaults are safe to distribute."""
import json
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "Assets/Plugins/GamePush/"
JS = PLUGIN + "JS/_dataFields.jspre"
CS = PLUGIN + "Data/ProjectData.cs"
SAVE = PLUGIN + "Data/EditorSaves.json"


def check(path, data, source):
    text = data.decode("utf-8-sig")
    if path == SAVE:
        settings = json.loads(text)
        valid = str(settings.get("id")) == "0" and settings.get("token") == ""
    else:
        defaults = (("dataProjectId", "0"), ("dataPublicToken", "")) if path == JS else (
            ("ID", "0"), ("TOKEN", ""))
        valid = all(
            re.findall(rf"\b{name}\s*=\s*['\"]([^'\"]*)['\"]\s*;", text) == [value]
            for name, value in defaults
        )
    if not valid:
        raise ValueError(f"{source}: reset project ID and token in {path} before release")


def main():
    required = {JS, CS, SAVE}
    for path in required:
        check(path, (ROOT / "Demo" / path).read_bytes(), "Demo")
    for package in (ROOT / "Releases/GamePush").glob("*.unitypackage"):
        found = set()
        with tarfile.open(package) as archive:
            for member in archive:
                if not member.name.endswith("/pathname"):
                    continue
                path = archive.extractfile(member).read().decode("utf-8").strip()
                if path in required:
                    asset = member.name.removesuffix("pathname") + "asset"
                    check(path, archive.extractfile(asset).read(), package.name)
                    found.add(path)
        if (found or package.name.startswith(("GamePush ", "PluginOnly "))) and found != required:
            raise ValueError(f"{package.name}: missing settings files {required - found}")
        print(f"Checked {package.name}")


if __name__ == "__main__":
    main()
