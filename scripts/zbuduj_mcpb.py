"""Buduje paczkę MCPB (Claude Desktop) z koła paczki fikus.

Użycie: python scripts/zbuduj_mcpb.py dist/fikus-X.Y.Z-py3-none-any.whl [katalog_wyjściowy]

Paczka ma manifest z mcpb/ z wersją z koła, punkt wejścia, ikonę, samo koło i pyproject.toml,
który instaluje to koło. Zależności (mcp, pydantic, pyyaml) instaluje uv w Claude Desktop przy
pierwszym uruchomieniu, według uv.lock z paczki. Wymaga uv i npx (CLI @anthropic-ai/mcpb).
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCPB_CLI = "@anthropic-ai/mcpb@2.1.2"


def wheel_metadata(wheel: Path) -> tuple[str, str]:
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        fields = dict(
            line.split(": ", 1) for line in z.read(meta).decode().splitlines() if ": " in line
        )
    return fields["Version"], fields["Requires-Python"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wheel", type=Path)
    ap.add_argument("out", type=Path, nargs="?", default=ROOT / "dist")
    args = ap.parse_args()

    version, requires_python = wheel_metadata(args.wheel)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if version != project["version"]:
        print(f"koło ma wersję {version}, a pyproject.toml {project['version']}", file=sys.stderr)
        return 1

    manifest = json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))
    manifest = {"manifest_version": manifest.pop("manifest_version"), "name": manifest.pop("name"),
                "version": version, **manifest}

    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp) / "fikus"
        shutil.copytree(ROOT / "mcpb/server", build / "server")
        shutil.copy(ROOT / "mcpb/icon.png", build / "icon.png")
        shutil.copy(args.wheel, build / args.wheel.name)
        (build / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (build / "pyproject.toml").write_text(
            f'[project]\nname = "fikus-mcpb"\nversion = "{version}"\n'
            f'requires-python = "{requires_python}"\ndependencies = ["fikus=={version}"]\n\n'
            f'[tool.uv]\npackage = false\n\n'
            f'[tool.uv.sources]\nfikus = {{ path = "{args.wheel.name}" }}\n',
            encoding="utf-8")
        (build / ".mcpbignore").write_text(".venv/\n__pycache__/\n*.pyc\n", encoding="utf-8")
        subprocess.run(["uv", "lock", "--directory", str(build)], check=True)
        args.out.mkdir(parents=True, exist_ok=True)
        target = (args.out / f"fikus-{version}.mcpb").resolve()
        npx = ["npx", "--yes", MCPB_CLI]
        subprocess.run([*npx, "validate", str(build / "manifest.json")], check=True)
        subprocess.run([*npx, "pack", str(build), str(target)], check=True)
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
