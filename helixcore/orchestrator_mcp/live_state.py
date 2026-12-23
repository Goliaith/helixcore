#!/usr/bin/env python3
"""Session file: the current focus and recent handoffs for each active task."""

from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Lazy path setup that respects configure(home=...) and HELIXCORE_* env vars.
# This ensures standalone/isolated use writes only
# under the user-specified directory.
def _get_state_dir() -> Path:
    try:
        from . import STATE_DIR as _state
        if _state:
            return Path(_state)
    except Exception:
        pass
    env = (
        os.environ.get("HELIXCORE_HOME")
        or os.environ.get("HELIXCORE_STATE_DIR")
        or os.environ.get("USERPROFILE")
        or os.environ.get("HOME")
    )
    if env:
        return Path(env) / ".grok" / "state"
    return Path.home() / ".grok" / "state"


STATE_DIR = _get_state_dir()
CURRENT_ORCHESTRATION_FILE = STATE_DIR / "current_orchestration.json"
CHECKPOINTS_DIR = STATE_DIR / "checkpoints"

# Runtime cross-module lookup hack for names defined in main __init__.py or siblings (persist_decision, etc.)
def _om():
    import sys
    key = __name__.rsplit(".", 1)[0]
    return sys.modules.get(key) or sys.modules.get("orchestrator_mcp")

def _persist_decision(*a, **k):
    om = _om()
    if om and hasattr(om, "persist_decision"):
        return om.persist_decision(*a, **k)

# ------------------------------------------------------------------
# Live Orchestration State (for ambient visibility) - Multi-Session Version
# ------------------------------------------------------------------
def _load_orchestration_state() -> dict:
    if not CURRENT_ORCHESTRATION_FILE.exists():
        return {"version": 2, "active_sessions": {}}
    try:
        data = json.loads(CURRENT_ORCHESTRATION_FILE.read_text(encoding="utf-8"))
        if "active_sessions" not in data and data.get("active"):
            slug = data.get("task_slug")
            if slug:
                data = {"version": 2, "active_sessions": {slug: {"safety_id": data.get("safety_id"), "started_at": data.get("started_at"), "last_heartbeat": data.get("last_heartbeat"), "current_focus": data.get("current_focus"), "key_decisions": data.get("key_decisions", []), "phase_handoffs": data.get("phase_handoffs", [])}}}
            else:
                data = {"version": 2, "active_sessions": {}}
        if "version" not in data: data["version"] = 2
        if "active_sessions" not in data: data["active_sessions"] = {}
        return data
    except Exception:
        return {"version": 2, "active_sessions": {}}

def _save_orchestration_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    CURRENT_ORCHESTRATION_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")

def _get_most_recent_session_slug(state: dict) -> Optional[str]:
    sessions = state.get("active_sessions", {})
    if not sessions:
        return None
    return max(sessions.keys(), key=lambda s: sessions[s].get("last_heartbeat", ""))

def ensure_lightweight_active_session(task_slug: str, initial_focus: str = "") -> None:
    if not task_slug: return
    state = _load_orchestration_state()
    if task_slug not in state.get("active_sessions", {}):
        now = datetime.now(timezone.utc).isoformat()
        state.setdefault("active_sessions", {})[task_slug] = {"safety_id": f"lightweight-{task_slug[:20]}", "started_at": now, "last_heartbeat": now, "current_focus": initial_focus or "Ad-hoc / dogfooding session (lightweight)", "key_decisions": [], "phase_handoffs": [], "checkpoints": [], "automation_results": {}, "related_sessions": [], "_lightweight": True}
        _save_orchestration_state(state)

def record_phase_handoff(summary: str, next_focus: str = "", task_slug: Optional[str] = None) -> None:
    if task_slug:
        from helixcore.local_semantic_memory import require_task_slug
        task_slug = require_task_slug(task_slug)
    state = _load_orchestration_state()
    slug = task_slug or _get_most_recent_session_slug(state)
    if not slug or slug not in state.get("active_sessions", {}):
        return
    sess = state["active_sessions"][slug]
    timestamp = datetime.now(timezone.utc).isoformat()
    handoff_entry = {"timestamp": timestamp, "summary": summary, "focus_at_handoff": sess.get("current_focus", "")}
    sess.setdefault("phase_handoffs", []).append(handoff_entry)
    sess["phase_handoffs"] = sess["phase_handoffs"][-5:]
    if next_focus: sess["current_focus"] = next_focus
    sess["last_heartbeat"] = timestamp
    _save_orchestration_state(state)
    try:
        _persist_decision(slug, f"[PHASE HANDOFF] {summary}", category="phases")
    except Exception:
        pass

    try:
        om = _om()
        if om and hasattr(om, 'perform_synaptogenesis'):
            om.perform_synaptogenesis(slug, max_new=1)
    except Exception:
        pass


def get_live_orchestration_state(task_slug: Optional[str] = None) -> Dict[str, Any]:
    state = _load_orchestration_state()
    sessions = state.get("active_sessions", {})
    if task_slug and task_slug in sessions:
        sess = dict(sessions[task_slug])
        return sess
    slug = _get_most_recent_session_slug(state)
    if slug:
        sess = dict(sessions[slug])
        return sess
    return {"active": False}

def get_orchestration_state(task_slug: str) -> Dict[str, Any]:
    state = _load_orchestration_state()
    sess = state.get("active_sessions", {}).get(task_slug, {"active": False})
    if isinstance(sess, dict):
        sess = dict(sess)
    return sess

def list_active_orchestrations() -> list:
    state = _load_orchestration_state()
    return list(state.get("active_sessions", {}).keys())

__all__ = [
    "ensure_lightweight_active_session",
    "record_phase_handoff",
    "get_live_orchestration_state",
    "get_orchestration_state",
    "list_active_orchestrations",
]
