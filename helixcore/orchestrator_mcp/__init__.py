#!/usr/bin/env python3
"""Task files, decisions, recall, pulse and status for the local journal."""

from __future__ import annotations
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Make sibling resolution robust for installed package
_pkg_dir = Path(__file__).parent.resolve()
if str(_pkg_dir.parent) not in sys.path:
    sys.path.insert(0, str(_pkg_dir.parent))

# ------------------------------------------------------------------
# Submodules
# ------------------------------------------------------------------
from .safety import (
    get_status_report,
)
from .live_state import (
    ensure_lightweight_active_session,
    record_phase_handoff,
    get_live_orchestration_state,
    get_orchestration_state,
    list_active_orchestrations,
    _load_orchestration_state,
    _save_orchestration_state,
    _get_most_recent_session_slug,
)
from .governance import (
    disciplined_recall,
    synthesize_project_context_briefing,
    persist_decision,
    capture_milestone,
    transition_phase,
)
# Synapse functions, also importable from here
try:
    from ..local_semantic_memory import (
        perform_synaptogenesis,
        reinforce_synapse,
        list_synapses,
        write_synapse,
        prune_synapses,
        find_potential_synapses,
    )
    SYNAPTOGENESIS_AVAILABLE = True
except Exception:
    SYNAPTOGENESIS_AVAILABLE = False
    perform_synaptogenesis = None
    reinforce_synapse = None
    list_synapses = None
    write_synapse = None
    prune_synapses = None
    find_potential_synapses = None

# ------------------------------------------------------------------
# Paths / configure
# ------------------------------------------------------------------
def _resolve_home() -> Path:
    env_home = os.environ.get("HELIXCORE_HOME") or os.environ.get("USERPROFILE") or os.environ.get("HOME")
    if env_home:
        return Path(env_home)
    return Path.home()

HOME = _resolve_home()
SAFETY_DIR = HOME / ".grok" / "safety"
STATE_DIR = HOME / ".grok" / "state"
CURRENT_ORCHESTRATION_FILE = STATE_DIR / "current_orchestration.json"
CHECKPOINTS_DIR = STATE_DIR / "checkpoints"

ORCHESTRATION_MODES = ("light", "standard", "strong_standard", "disciplined")
DEFAULT_ORCHESTRATION_MODE = "strong_standard"


def configure(
    home: Optional[Path | str] = None,
    state_dir: Optional[Path | str] = None,
    safety_dir: Optional[Path | str] = None,
) -> None:
    global HOME, STATE_DIR, SAFETY_DIR, CURRENT_ORCHESTRATION_FILE, CHECKPOINTS_DIR
    if home:
        HOME = Path(home)
    if not home:
        HOME = _resolve_home()
    if state_dir:
        STATE_DIR = Path(state_dir)
    else:
        STATE_DIR = HOME / ".grok" / "state"
    if safety_dir:
        SAFETY_DIR = Path(safety_dir)
    else:
        SAFETY_DIR = HOME / ".grok" / "safety"
    CURRENT_ORCHESTRATION_FILE = STATE_DIR / "current_orchestration.json"
    CHECKPOINTS_DIR = STATE_DIR / "checkpoints"

if os.environ.get("HELIXCORE_HOME") or os.environ.get("HELIXCORE_STATE_DIR") or os.environ.get("HELIXCORE_SAFETY_DIR"):
    _auto_home = os.environ.get("HELIXCORE_HOME")
    _auto_state = os.environ.get("HELIXCORE_STATE_DIR")
    _auto_safety = os.environ.get("HELIXCORE_SAFETY_DIR")
    configure(home=_auto_home, state_dir=_auto_state, safety_dir=_auto_safety)

# ------------------------------------------------------------------
# Public path getters for consistent isolation across all submodules
# These always reflect the latest configure() or HELIXCORE_* env.
# Submodules should prefer these (or _get_state_dir local lazy) over
# their own module-level HOME/STATE_DIR.
# ------------------------------------------------------------------
def get_home() -> Path:
    return HOME

def get_state_dir() -> Path:
    return STATE_DIR

def get_safety_dir() -> Path:
    return SAFETY_DIR

# ------------------------------------------------------------------
# The key export required by golden_paths.py (and begin_governed_work)
# ------------------------------------------------------------------
def disciplined_orchestration_turn(
    task_slug: str,
    current_focus: str,
    has_code_work: bool = False,
    libraries_mentioned: Optional[List[str]] = None,
    mode: str = DEFAULT_ORCHESTRATION_MODE,
) -> Dict[str, Any]:
    """
    Start of a turn: save the focus, build a briefing, and in the strong modes
    run one synapse pass.
    """
    if mode not in ORCHESTRATION_MODES:
        mode = DEFAULT_ORCHESTRATION_MODE

    briefing = ""
    try:
        briefing = synthesize_project_context_briefing(task_slug)
    except Exception:
        briefing = f"## Focus\n{current_focus}\n"

    # Persist a lightweight decision so the turn is visible in recall
    try:
        persist_decision(
            task_slug,
            decision=f"Began governed orchestration turn (mode={mode}): {current_focus}",
            category="current",
        )
    except Exception:
        pass

    recs = []
    if mode in ("strong_standard", "disciplined"):
        recs.append("Use record_phase_handoff() and persist_decision() for long-running work.")

    if mode in ("strong_standard", "disciplined") and SYNAPTOGENESIS_AVAILABLE and perform_synaptogenesis is not None:
        try:
            syn_res = perform_synaptogenesis(task_slug, max_new=1)
            if syn_res.get("new_synapses", 0) > 0:
                recs.append(f"Synaptogenesis auto: formed {syn_res['new_synapses']} new connection(s) this turn for memory graph growth.")
        except Exception:
            pass

    result: Dict[str, Any] = {
        "task_slug": task_slug,
        "current_focus": current_focus,
        "mode": mode,
        "project_context_briefing": briefing,
        "recommendations": recs,
        "status": "ok",
        "standalone": True,
    }
    return result

def pulse_agent_health(include_registry: bool = True) -> Dict[str, Any]:
    return {
        "active_session_count": len(list_active_orchestrations()),
        "health": "ok",
        "governance": {},
        "standalone": True,
    }

def is_standalone_mode() -> bool:
    return True

# Task files
def _tasks_root() -> Path:
    """Task files follow the latest configure() call, not the path captured at import."""
    return get_state_dir() / "tasks"

def _local_memory_path(task_slug: str, category: str) -> Path:
    safe_slug = re.sub(r'[^a-zA-Z0-9_-]', '_', task_slug)
    cat = category
    if "/" in cat:
        cat = cat.split("/")[-1]
    safe_cat = re.sub(r'[^a-zA-Z0-9_-]', '_', cat)
    return _tasks_root() / safe_slug / f"{safe_cat}.json"

def write_local_memory(task_slug: str, category: str, content: str) -> bool:
    """Write project memory locally (primary)."""
    try:
        from helixcore.local_semantic_memory import require_task_slug
        task_slug = require_task_slug(task_slug)
        p = _local_memory_path(task_slug, category)
        p.parent.mkdir(parents=True, exist_ok=True)
        data = {"content": content, "ts": time.time(), "category": category}
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

        # Each write also grows the synapse graph.
        if SYNAPTOGENESIS_AVAILABLE and perform_synaptogenesis is not None:
            try:
                perform_synaptogenesis(task_slug, max_new=1)
            except Exception:
                pass

        return True
    except ValueError:
        raise
    except Exception:
        return False

def read_local_memory(task_slug: str, category: str) -> Optional[str]:
    """Read project memory from local store (fast, no external dependency)."""
    try:
        p = _local_memory_path(task_slug, category)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            return data.get("content")
    except Exception:
        pass
    return None

def list_local_memories(task_slug: str) -> List[str]:
    """List available memory categories for a task."""
    try:
        d = _tasks_root() / re.sub(r'[^a-zA-Z0-9_-]', '_', task_slug)
        if d.exists():
            return [f.stem for f in d.glob("*.json")]
    except Exception:
        pass
    return []

__all__ = [
    "disciplined_orchestration_turn",
    "persist_decision",
    "record_phase_handoff",
    "capture_milestone",
    "synthesize_project_context_briefing",
    "disciplined_recall",
    "pulse_agent_health",
    "get_status_report",
    "configure",
    "is_standalone_mode",
    "write_local_memory",
    "read_local_memory",
    "list_local_memories",
    "get_orchestration_state",
    "perform_synaptogenesis",
    "reinforce_synapse",
    "list_synapses",
    "write_synapse",
    "prune_synapses",
    "find_potential_synapses",
]
