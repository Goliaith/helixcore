# HelixCore

**A local journal for agent sessions.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Status](https://img.shields.io/badge/Status-In_use-brightgreen)](https://github.com/Goliaith/helixcore)
[![CI](https://github.com/Goliaith/helixcore/actions/workflows/ci.yml/badge.svg)](https://github.com/Goliaith/helixcore/actions/workflows/ci.yml)

HelixCore records three things on disk and leaves the model calls to you. A separate symbol index finds where code is defined.

1. A task note for the current slug.
2. A keyword log you can search later.
3. Links between slugs whose notes overlap.

It is a small Python package, version 0.5.1, with no required services. Set `HELIXCORE_HOME` before import and every write stays in that folder.

**Status (2026-12-23):** In daily use by the maintainer's coding agents, and small on purpose.

**New in 0.5.1**

- `prune_synapses` works again. Once the link file passes 5 MB, it drops links that are weak or have gone 90 days without use. It only previews unless you pass `dry_run=False`.

**New in 0.5.0**

- Removed the June 2026 records and the leftover stand-ins for features that were already gone: initiative mode, tracing, the external loop registry, and the Cognee, Serena and Context7 hooks.
- `disciplined_recall(slug, query)` returns the matching memories.

**New in 0.4.0**

- `semantic_search` returns only memories that contain a query word. An empty list means no match.
- `semantic_search_all` searches every task and names the one each hit came from.
- One damaged line in a log no longer hides the rest of that task. `count_damaged_lines` reports how many there are.
- A symbol index for Python, GDScript, C#, JavaScript and TypeScript. See [Code index](#code-index).
- [Coding notes](docs/CODING_NOTES.md): lessons from the projects these agents worked on.

## Install

```powershell
git clone https://github.com/Goliaith/helixcore.git
cd helixcore
python -m pip install .
```

```powershell
$env:HELIXCORE_HOME = "C:\tmp\my-project"
python -c "import helixcore; print(helixcore.__version__, helixcore.get_home())"
```

`configure(home=...)` after import moves task files and the keyword log. Set `HELIXCORE_HOME` before import when you also care about the session file path.

Python 3.10 or newer. pytest is optional and only used for `tests/`.

## What a session stores

| Call | File |
|---|---|
| `begin_governed_work` | `tasks/<slug>/current.json` — the opening sentence |
| `persist_decision` | `tasks/<slug>/<category>.json` — latest text in that category |
| `write_semantic_memory` | `semantic/<slug>/memories.jsonl` — append, with exact-text dedup |
| `perform_synaptogenesis` | `synaptic/synapses.jsonl` — one row per ordered pair |

Paths are under `$HELIXCORE_HOME/.grok/state/`.

A slug is a short token: letters, digits, hyphens, underscores, at most 60 characters, starting with a letter or digit. Put the sentence in the note, not the slug.

`semantic_search` scores one slug. Keyword overlap is three quarters of the score and recency is one quarter. Recency reaches zero around 90 days. A memory with no query word in it is never returned. Words of one or two letters are skipped unless the query has nothing longer. `semantic_search_all` runs the same search over every slug.

`perform_synaptogenesis` links two slugs when their keyword sets overlap by at least 0.12. Each pass also adds 0.05 strength, capped at 1.0, to the five newest rows. `persist_decision` runs that pass twice. Modes `strong_standard` and `disciplined` run it once more from the opening turn. `list_synapses` returns at most 50 rows.

`record_phase_handoff` writes the session file only when that file already has an active session. `begin_governed_work` does not create one. `pulse_agent_health` reports health `ok` and zero sessions. `get_status_report` describes this local journal.

## Use

```python
import os
os.environ["HELIXCORE_HOME"] = "/tmp/my-project"

from helixcore import (
    begin_governed_work,
    persist_decision,
    write_semantic_memory,
    semantic_search,
    get_status_report,
)

begin_governed_work(
    "parser-work",
    "Implement the parser and its tests.",
    mode="light",
)
write_semantic_memory(
    "parser-work",
    "Chose recursive descent because the edge cases stayed readable.",
)
persist_decision(
    "parser-work",
    "Chose recursive descent because the edge cases stayed readable.",
    category="implementation",
)
for hit in semantic_search("parser-work", "recursive descent", limit=3):
    print(hit["score"], hit["content"])
print(get_status_report(friendly=True))
```

`examples/simple_claude_dogfood.py` runs the same start, a handoff call, a decision, and a pulse.

`list_golden_paths()` returns one entry: `begin_governed_work`.

## Code index

The index answers "where is this defined?" without reading the whole tree. The daily path never runs it.

**One tree.** `build_or_update_index(root)` writes `code_intel/index.json` under the state directory. By default it reads Python, JavaScript, TypeScript, Markdown headings, and JSON and YAML keys. A second call reads only files whose size or mtime changed. `force_full=True` starts over.

**Several trees.** List them in a `maps.json`:

```json
{
  "maps": [
    {"slug": "my-app", "root": "/path/to/my-app/src", "file": "my-app.json"},
    {"slug": "my-game", "root": "/path/to/my-game", "file": "my-game.json", "skip_dirs": ["addons"]}
  ]
}
```

```powershell
python -m helixcore.local_code_intel rebuild --maps path\to\maps-folder
python -m helixcore.local_code_intel find MyClass --maps path\to\maps-folder
```

Each hit prints the map, kind, name, file and line. Names must match exactly, ignoring case. Maps cover source files only: Python, GDScript, C#, JavaScript and TypeScript. Without `--maps`, the folder is `HELIXCORE_CODE_MAP` when set, otherwise `code_intel/maps` under the state directory.

Python is parsed with `ast`. The other languages are matched line by line with regular expressions, so unusual formatting can be missed.

## Layout

```
helixcore/
├── helixcore/
│   ├── golden_paths.py            # begin_governed_work
│   ├── local_code_intel.py        # on-demand symbol index
│   ├── local_semantic_memory.py   # keyword log and synapses
│   └── orchestrator_mcp/          # decisions, recall, pulse, status
├── docs/                          # guides and coding notes
├── examples/
├── tests/test_memory_regression.py
├── tests/test_code_index.py
├── pyproject.toml
└── LICENSE
```

## Coding notes

[docs/CODING_NOTES.md](docs/CODING_NOTES.md) collects lessons on debugging, testing, game code, Windows tooling and working with coding agents.

## Guides

- [Getting started](docs/GETTING_STARTED.md)
- [HelixCore in 30 minutes](docs/HELIXCORE_IN_30_MINUTES.md)
- [The one golden path](docs/golden_paths_quick_reference.md)

## Authorship

Created and maintained by **MrSilhouette**. The name is locked in LICENSE, `pyproject.toml`, and this file. Commits use a `Signed-off-by: MrSilhouette ...` trailer. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
