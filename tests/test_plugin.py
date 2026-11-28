"""Plugin Claude Code (plugin/) i marketplace (.claude-plugin/): spójność z serwerem i zasadami projektu."""

import json
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def _skills():
    for path in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
        assert m, f"{path}: brak frontmattera"
        yield path, yaml.safe_load(m.group(1)), m.group(2)


def test_plugin_version_and_server_pin_follow_the_package():
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "fikus" and manifest["version"] == version
    mcp = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["fikus"] == {"command": "uvx", "args": [f"fikus@{version}"]}


def test_marketplace_points_at_the_plugin():
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    (entry,) = market["plugins"]
    assert entry["name"] == "fikus" and (ROOT / entry["source"] / ".claude-plugin/plugin.json").is_file()
    assert "version" not in entry       # wersja jest tylko w plugin.json


def test_skills_have_valid_frontmatter():
    skills = list(_skills())
    assert skills
    for path, meta, body in skills:
        assert set(meta) == {"name", "description"}, path
        assert meta["name"] == path.parent.name and re.fullmatch(r"[a-z0-9-]{1,64}", meta["name"])
        assert 50 <= len(meta["description"]) <= 1024
        assert len(body.split()) < 5000


def test_skills_name_only_existing_tools():
    from fikus import server as srv
    tools = {t.name for t in srv.mcp._tool_manager.list_tools()}
    for path, _, body in _skills():
        named = set(re.findall(r"`([a-z_]+)`", body))
        calls = {n for n in named if n in tools or n.startswith(("get_", "list_"))}
        assert calls <= tools, (path, calls - tools)
        assert {"list_parameters", "get_parameter", "deadlines"} <= calls, path


def test_skills_have_no_numbers_or_formulas():
    # Zasady projektu: bez przykładów liczbowych i formuł; wartości podaje tylko serwer.
    for path, meta, body in _skills():
        text = meta["description"] + re.sub(r"(?m)^\d+\. ", "", body)     # numery kroków listy
        assert not re.search(r"\d", text), path
        assert not re.search(r"[=×÷]", text), path     # bez formuł; gwiazdki to markdown


def test_skills_name_only_existing_fields():
    # Nazwy pól w skillu muszą istnieć w modelach wyników albo argumentach narzędzi.
    import inspect
    from pydantic import BaseModel
    from fikus import server as srv
    fields = {f for _, m in inspect.getmembers(srv, inspect.isclass) if issubclass(m, BaseModel)
              for f in m.model_fields}
    tools = srv.mcp._tool_manager.list_tools()
    args = {a for t in tools for a in t.parameters.get("properties", {})}
    names = {t.name for t in tools}
    for path, _, body in _skills():
        for name in set(re.findall(r"`([a-z_.]+)`", body)) - names:
            if name in {"rule", "uses", "text"}:    # wartość pola kind; pola kroku zasady w wartości
                continue
            head, *rest = name.split(".")
            assert head in fields | args, (path, name)
