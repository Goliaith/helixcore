"""On-demand symbol index for one source tree.

Writes ``code_intel/index.json`` under the HelixCore state directory.
The daily journal path does not call this.
"""

from __future__ import annotations

import ast
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

INDEXABLE = {".py", ".js", ".ts", ".jsx", ".tsx", ".md", ".json", ".yaml", ".yml"}
SOURCE_EXTENSIONS = {".py", ".gd", ".cs", ".js", ".ts", ".jsx", ".tsx"}
CODE_KINDS = {"function", "async_function", "class", "method", "async_method"}
SKIP_DIRS = {
    "__pycache__", ".git", ".hg", ".svn", "node_modules", "venv", ".venv",
    "build", "dist", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "site-packages", "code_intel", ".grok", "obj",
}
_JS_FUNC = re.compile(
    r"(?:export\s+)?(?:async\s+)?function\s+(\w+)|const\s+(\w+)\s*=\s*(?:async\s+)?\("
)
_JS_CLASS = re.compile(r"class\s+(\w+)")
_KEY = re.compile(r'^\s*"?([\w-]+)"?\s*:')
_GD_CLASS = re.compile(r"^\s*class_name\s+(\w+)|^\s*class\s+(\w+)")
_GD_FUNC = re.compile(r"^\s*(?:static\s+)?func\s+(\w+)")
_CS_MOD = (
    r"(?:public|private|protected|internal|static|partial|abstract|sealed|"
    r"virtual|override|async|new|extern|unsafe|readonly|volatile|file|ref)"
)
_CS_TYPE = re.compile(
    rf"^\s*(?:{_CS_MOD}\s+)*(?:class|struct|interface|enum|record)\s+(\w+)"
)
_CS_MEMBER = re.compile(
    rf"^\s*(?:{_CS_MOD}\s+)+(?:[\w.?]+(?:<[^;\n{{]+>)?(?:\[\])?\s+)+(\w+)\s*(?:\(|=>)"
)


@dataclass
class Symbol:
    name: str
    kind: str
    line: int
    end_line: Optional[int] = None
    col: int = 0
    parent: Optional[str] = None


@dataclass
class FileEntry:
    path: str
    mtime: float
    size: int
    symbols: List[Symbol] = field(default_factory=list)


@dataclass
class LocalCodeIndex:
    root: str
    generated_at: float
    files: Dict[str, FileEntry] = field(default_factory=dict)
    updated: int = 0
    removed: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root": self.root,
            "generated_at": self.generated_at,
            "files": {
                rel: {
                    "path": entry.path,
                    "mtime": entry.mtime,
                    "size": entry.size,
                    "symbols": [asdict(sym) for sym in entry.symbols],
                }
                for rel, entry in self.files.items()
            },
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LocalCodeIndex":
        files: Dict[str, FileEntry] = {}
        for rel, raw in data.get("files", {}).items():
            symbols = [
                Symbol(
                    name=sym["name"],
                    kind=sym["kind"],
                    line=sym["line"],
                    end_line=sym.get("end_line"),
                    col=sym.get("col", 0),
                    parent=sym.get("parent"),
                )
                for sym in raw.get("symbols", [])
            ]
            files[rel] = FileEntry(raw["path"], raw["mtime"], raw["size"], symbols)
        return cls(
            root=data.get("root", ""),
            generated_at=data.get("generated_at", 0.0),
            files=files,
        )


def _state_dir(state_dir: Optional[Path]) -> Path:
    if state_dir is not None:
        return Path(state_dir)
    from .orchestrator_mcp import get_state_dir
    return get_state_dir()


def index_file(state_dir: Optional[Path] = None) -> Path:
    """Path of the index json for this state directory."""
    return _state_dir(state_dir) / "code_intel" / "index.json"


def _default_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _skip_name(name: str, skip_dirs: Set[str]) -> bool:
    return name in skip_dirs or name.endswith(".egg-info")


def _source_files(root: Path, extensions: Set[str], skip_dirs: Set[str]) -> List[Path]:
    found: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if not _skip_name(name, skip_dirs)]
        for name in filenames:
            if Path(name).suffix.lower() in extensions:
                found.append(Path(dirpath) / name)
    return found


def _add_func(symbols: List[Symbol], node: ast.AST, kind: str, parent: Optional[str] = None) -> None:
    symbols.append(Symbol(
        name=node.name,
        kind=kind,
        line=node.lineno,
        end_line=node.end_lineno,
        col=node.col_offset,
        parent=parent,
    ))


def _python_symbols(source: str) -> List[Symbol]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    symbols: List[Symbol] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            _add_func(symbols, node, "function")
        elif isinstance(node, ast.AsyncFunctionDef):
            _add_func(symbols, node, "async_function")
        elif isinstance(node, ast.ClassDef):
            symbols.append(Symbol(
                name=node.name,
                kind="class",
                line=node.lineno,
                end_line=node.end_lineno,
                col=node.col_offset,
            ))
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    _add_func(symbols, item, "method", node.name)
                elif isinstance(item, ast.AsyncFunctionDef):
                    _add_func(symbols, item, "async_method", node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.append(Symbol(target.id, "variable", node.lineno, col=node.col_offset))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.append(Symbol(node.target.id, "variable", node.lineno, col=node.col_offset))
    return symbols


def _gdscript_symbols(source: str) -> List[Symbol]:
    symbols: List[Symbol] = []
    current: Optional[str] = None
    for line_no, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _GD_CLASS.match(line)
        if match:
            current = match.group(1) or match.group(2)
            symbols.append(Symbol(current, "class", line_no))
            continue
        match = _GD_FUNC.match(line)
        if match:
            kind = "method" if current else "function"
            symbols.append(Symbol(match.group(1), kind, line_no, parent=current))
    return symbols


def _csharp_symbols(source: str) -> List[Symbol]:
    symbols: List[Symbol] = []
    current: Optional[str] = None
    for line_no, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        match = _CS_TYPE.match(line)
        if match:
            current = match.group(1)
            symbols.append(Symbol(current, "class", line_no))
            continue
        match = _CS_MEMBER.match(line)
        if match and match.group(1) not in {"if", "for", "foreach", "while", "switch", "catch", "lock"}:
            symbols.append(Symbol(match.group(1), "method", line_no, parent=current))
    return symbols


def _symbols_for(source: str, ext: str) -> List[Symbol]:
    if ext == ".py":
        return _python_symbols(source)
    if ext == ".gd":
        return _gdscript_symbols(source)
    if ext == ".cs":
        return _csharp_symbols(source)
    return _other_symbols(source, ext)


def _other_symbols(source: str, ext: str) -> List[Symbol]:
    symbols: List[Symbol] = []
    for line_no, line in enumerate(source.splitlines(), 1):
        if ext == ".md" and line.startswith("#"):
            name = line.lstrip("#").strip()[:80]
            if name:
                symbols.append(Symbol(name, "heading", line_no))
            continue
        if ext in {".js", ".ts", ".jsx", ".tsx"}:
            for match in _JS_FUNC.finditer(line):
                name = match.group(1) or match.group(2)
                if name:
                    symbols.append(Symbol(name, "function", line_no))
            for match in _JS_CLASS.finditer(line):
                symbols.append(Symbol(match.group(1), "class", line_no))
            continue
        if ext in {".json", ".yaml", ".yml"}:
            match = _KEY.match(line)
            if match:
                symbols.append(Symbol(match.group(1), "key", line_no))
    return symbols


def _stored_index_path(state_dir: Optional[Path], index_path: Optional[Path]) -> Path:
    if index_path is not None:
        return Path(index_path)
    return index_file(state_dir)


def load_index(
    root: Optional[Path] = None,
    state_dir: Optional[Path] = None,
    index_path: Optional[Path] = None,
) -> LocalCodeIndex:
    """Load the index when it was built for this root. Otherwise return an empty one."""
    root = Path(root).resolve() if root is not None else _default_root()
    path = _stored_index_path(state_dir, index_path)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            loaded = LocalCodeIndex.from_dict(data)
            if Path(loaded.root).resolve() == root:
                return loaded
        except (OSError, json.JSONDecodeError, TypeError, KeyError):
            pass
    return LocalCodeIndex(str(root), time.time())


def build_or_update_index(
    root: Optional[Path] = None,
    force_full: bool = False,
    state_dir: Optional[Path] = None,
    index_path: Optional[Path] = None,
    extensions: Optional[Iterable[str]] = None,
    skip_dirs: Optional[Iterable[str]] = None,
) -> LocalCodeIndex:
    """Scan ``root`` and write the symbol index. Unchanged files are kept."""
    root = Path(root).resolve() if root is not None else _default_root()
    if not root.is_dir():
        raise FileNotFoundError(root)
    allowed = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in (extensions or INDEXABLE)}
    skipped = set(SKIP_DIRS)
    if skip_dirs:
        skipped.update(skip_dirs)

    index = load_index(root, state_dir, index_path)
    if force_full:
        index.files.clear()

    current = set()
    updated = 0
    for full in _source_files(root, allowed, skipped):
        rel = str(full.relative_to(root))
        current.add(rel)
        stat = full.stat()
        entry = index.files.get(rel)
        if entry is not None and entry.mtime == stat.st_mtime and entry.size == stat.st_size:
            continue
        source = full.read_text(encoding="utf-8", errors="ignore")
        symbols = _symbols_for(source, full.suffix.lower())
        index.files[rel] = FileEntry(rel, stat.st_mtime, stat.st_size, symbols)
        updated += 1

    removed = 0
    for rel in list(index.files):
        if rel not in current:
            del index.files[rel]
            removed += 1

    index.root = str(root)
    index.generated_at = time.time()
    index.updated = updated
    index.removed = removed
    path = _stored_index_path(state_dir, index_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index.to_dict(), indent=2), encoding="utf-8")
    return index


def default_maps_dir() -> Path:
    """``HELIXCORE_CODE_MAP`` when set, otherwise ``code_intel/maps`` in the state directory."""
    env = os.environ.get("HELIXCORE_CODE_MAP")
    if env:
        return Path(env)
    return _state_dir(None) / "code_intel" / "maps"


def rebuild_maps(maps_dir: Optional[Path] = None, force_full: bool = False) -> List[LocalCodeIndex]:
    """Rebuild every map listed in maps.json."""
    maps_dir = Path(maps_dir) if maps_dir is not None else default_maps_dir()
    catalog = json.loads((maps_dir / "maps.json").read_text(encoding="utf-8"))
    built: List[LocalCodeIndex] = []
    for item in catalog["maps"]:
        built.append(build_or_update_index(
            root=item["root"],
            force_full=force_full,
            index_path=maps_dir / item["file"],
            extensions=item.get("extensions") or SOURCE_EXTENSIONS,
            skip_dirs=item.get("skip_dirs"),
        ))
    return built


def find_symbols(
    name: str,
    maps_dir: Optional[Path] = None,
    limit: int = 40,
) -> List[Dict[str, Any]]:
    """Exact, case-insensitive lookup. Each hit has file, line, kind, and map."""
    maps_dir = Path(maps_dir) if maps_dir is not None else default_maps_dir()
    catalog = json.loads((maps_dir / "maps.json").read_text(encoding="utf-8"))
    wanted = name.casefold()
    hits: List[Dict[str, Any]] = []
    for item in catalog["maps"]:
        path = maps_dir / item["file"]
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        root = data.get("root", "")
        for rel, entry in data.get("files", {}).items():
            for sym in entry.get("symbols", []):
                if sym.get("kind") not in CODE_KINDS:
                    continue
                if str(sym.get("name", "")).casefold() != wanted:
                    continue
                full = str(Path(root) / rel)
                hits.append({
                    "map": item["slug"],
                    "name": sym.get("name"),
                    "kind": sym.get("kind"),
                    "parent": sym.get("parent"),
                    "line": sym.get("line"),
                    "path": rel,
                    "file": full,
                    "root": root,
                })
                if len(hits) >= limit:
                    return hits
    return hits


def _print_hits(name: str, hits: List[Dict[str, Any]]) -> None:
    if not hits:
        print(f"no matches for {name}")
        return
    for hit in hits:
        parent = f"{hit['parent']}." if hit.get("parent") else ""
        print(f"{hit['map']}  {hit['kind']}  {parent}{hit['name']}  {hit['file']}:{hit['line']}")


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Look up a symbol in the local code maps.")
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("find", help="Print file and line for a function, class, or method.")
    find.add_argument("name")
    find.add_argument("--maps", default=None)
    find.add_argument("--limit", type=int, default=40)
    rebuild = sub.add_parser("rebuild", help="Rebuild the maps listed in maps.json.")
    rebuild.add_argument("--maps", default=None)
    rebuild.add_argument("--full", action="store_true")
    args = parser.parse_args(argv)
    maps = Path(args.maps) if args.maps else None
    if args.command == "find":
        _print_hits(args.name, find_symbols(args.name, maps, args.limit))
        return 0
    indexes = rebuild_maps(maps, force_full=args.full)
    for index in indexes:
        symbols = sum(
            1 for entry in index.files.values() for sym in entry.symbols if sym.kind in CODE_KINDS
        )
        print(f"{index.root}  files={len(index.files)} symbols={symbols} updated={index.updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
