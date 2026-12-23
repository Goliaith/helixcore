"""The symbol index writes code_intel/index.json and skips unchanged files."""

import json

from helixcore.local_code_intel import (
    _csharp_symbols,
    _gdscript_symbols,
    build_or_update_index,
    default_maps_dir,
    find_symbols,
    index_file,
)


def _tree(tmp_path):
    (tmp_path / "pkg").mkdir(parents=True)
    (tmp_path / "pkg" / "sample.py").write_text(
        "VALUE = 1\n"
        "def run():\n"
        "    return VALUE\n"
        "class Box:\n"
        "    def open(self):\n"
        "        return 1\n"
        "    async def close(self):\n"
        "        return 0\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.md").write_text("# Title\n\nbody\n", encoding="utf-8")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "skip.py").write_text("def hidden():\n    return 0\n", encoding="utf-8")
    return tmp_path


def test_index_records_symbols_once_and_skips_cache(tmp_path):
    root = _tree(tmp_path / "src")
    state = tmp_path / "state"
    index = build_or_update_index(root, state_dir=state)

    sample = index.files["pkg\\sample.py"] if "pkg\\sample.py" in index.files else index.files["pkg/sample.py"]
    kinds = [(sym.name, sym.kind, sym.parent) for sym in sample.symbols]
    assert ("run", "function", None) in kinds
    assert ("Box", "class", None) in kinds
    assert ("open", "method", "Box") in kinds
    assert ("close", "async_method", "Box") in kinds
    assert ("VALUE", "variable", None) in kinds
    assert [name for name, kind, _parent in kinds if name == "open"] == ["open"]
    assert not any(rel.endswith("skip.py") for rel in index.files)
    assert any(sym.kind == "heading" and sym.name == "Title" for entry in index.files.values() for sym in entry.symbols)

    written = json.loads(index_file(state).read_text(encoding="utf-8"))
    assert written["root"] == str(root)
    assert index.updated == 2


def test_second_build_skips_unchanged_files_and_drops_deleted_ones(tmp_path):
    root = _tree(tmp_path / "src")
    state = tmp_path / "state"
    build_or_update_index(root, state_dir=state)

    again = build_or_update_index(root, state_dir=state)
    assert again.updated == 0
    assert again.removed == 0

    (root / "notes.md").unlink()
    pruned = build_or_update_index(root, state_dir=state)
    assert pruned.removed == 1
    assert all(not rel.endswith("notes.md") for rel in pruned.files)


def test_gdscript_and_csharp_symbols_keep_the_class_as_parent():
    gd = _gdscript_symbols(
        "class_name PlayerPowers\n"
        "const SLOTS := []\n"
        "func open() -> void:\n"
        "    pass\n"
    )
    assert [(sym.name, sym.kind, sym.parent) for sym in gd] == [
        ("PlayerPowers", "class", None),
        ("open", "method", "PlayerPowers"),
    ]

    cs = _csharp_symbols(
        "public partial class GameRunner : MonoBehaviour\n"
        "{\n"
        "    public static GameRunner Instance;\n"
        "    public static bool AutoStartPending => !autoStarted;\n"
        "    static void SetEnemySpeeds()\n"
        "    {\n"
        "    }\n"
        "}\n"
        "static class AutoStartPatch\n"
        "{\n"
        "    static void Postfix() => GameRunner.Instance?.OnMainMenu();\n"
        "}\n"
    )
    assert [(sym.name, sym.kind, sym.parent) for sym in cs] == [
        ("GameRunner", "class", None),
        ("AutoStartPending", "method", "GameRunner"),
        ("SetEnemySpeeds", "method", "GameRunner"),
        ("AutoStartPatch", "class", None),
        ("Postfix", "method", "AutoStartPatch"),
    ]


def test_find_returns_file_and_line_across_maps(tmp_path):
    root = tmp_path / "src"
    (root / "one").mkdir(parents=True)
    (root / "one" / "widget.gd").write_text(
        "class_name Widget\nfunc pulse() -> void:\n    pass\n",
        encoding="utf-8",
    )
    maps = tmp_path / "maps"
    maps.mkdir()
    (maps / "maps.json").write_text(
        json.dumps({
            "maps": [{
                "slug": "demo",
                "root": str(root),
                "file": "demo.json",
                "extensions": [".gd"],
            }]
        }),
        encoding="utf-8",
    )
    build_or_update_index(
        root,
        index_path=maps / "demo.json",
        extensions=[".gd"],
    )
    hits = find_symbols("pulse", maps)
    assert len(hits) == 1
    assert hits[0]["line"] == 2
    assert hits[0]["kind"] == "method"
    assert hits[0]["file"].endswith("widget.gd")
    assert hits[0]["map"] == "demo"
    assert find_symbols("missing", maps) == []


def test_maps_folder_follows_the_environment_then_the_state_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HELIXCORE_CODE_MAP", str(tmp_path))
    assert default_maps_dir() == tmp_path
    monkeypatch.delenv("HELIXCORE_CODE_MAP")
    assert default_maps_dir() == index_file().parent / "maps"
