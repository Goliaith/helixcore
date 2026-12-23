#!/usr/bin/env python3
"""Recall, briefings, decisions, milestones and phase transitions.

Re-exported by the package __init__.py.
"""

from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Lazy / configured paths (honor configure() + HELIXCORE_* env for isolation)
import os as _os_for_paths

def _get_state_dir() -> Path:
    try:
        from . import STATE_DIR as _state
        if _state:
            return Path(_state)
    except Exception:
        pass
    env = (
        _os_for_paths.environ.get("HELIXCORE_HOME")
        or _os_for_paths.environ.get("HELIXCORE_STATE_DIR")
        or _os_for_paths.environ.get("USERPROFILE")
        or _os_for_paths.environ.get("HOME")
    )
    if env:
        return Path(env) / ".grok" / "state"
    return Path.home() / ".grok" / "state"


STATE_DIR = _get_state_dir()

def _om():
    import sys
    key = __name__.rsplit(".", 1)[0]
    return sys.modules.get(key) or sys.modules.get("orchestrator_mcp")

def _persist_decision(*a, **k):
    om = _om()
    if om and hasattr(om, "persist_decision"): return om.persist_decision(*a, **k)

def _get_live_orchestration_state(*a, **k):
    om = _om()
    if om and hasattr(om, "get_live_orchestration_state"): return om.get_live_orchestration_state(*a, **k)

def _write_local_memory(*a, **k):
    om = _om()
    if om and hasattr(om, "write_local_memory"): return om.write_local_memory(*a, **k)

def _read_local_memory(*a, **k):
    om = _om()
    if om and hasattr(om, "read_local_memory"): return om.read_local_memory(*a, **k)

def disciplined_recall(
    task_slug: str,
    query: Optional[str] = None,
    limit: int = 5,
    *,
    cognee_query: Optional[str] = None,
) -> Dict[str, Any]:
    """Read a task's saved notes, recent handoffs and, with a query, matching memories.

    cognee_query is the old name for query, kept for existing callers.
    """
    query = query or cognee_query
    result: Dict[str, Any] = {"local_memories": {}, "memories": [], "summary": ""}
    if query:
        from helixcore.local_semantic_memory import semantic_search
        result["memories"] = semantic_search(task_slug, query, limit=limit)

    for cat in ("current", "decisions", "phases"):
        local_content = _read_local_memory(task_slug, cat)
        if local_content:
            result["local_memories"][f"tasks/{task_slug}/{cat}"] = local_content

    try:
        live = _get_live_orchestration_state()
        if live.get("active") and live.get("task_slug") == task_slug:
            handoffs = live.get("phase_handoffs", [])
            if handoffs:
                result["live_phase_handoffs"] = handoffs[-3:]
                result["summary"] = f"Disciplined recall for '{task_slug}' including {len(handoffs)} recent phase handoffs from live state."
    except Exception:
        pass

    if not result["summary"]:
        result["summary"] = f"Disciplined recall executed for task '{task_slug}'."
    return result


def synthesize_project_context_briefing(task_slug: str, max_bullets: int = 10, style: str = "friendly") -> str:
    """Synthesize briefing for a specific session (multi-session aware).

    When style="friendly" (the default), output is rendered in full composer-ux style
    for consistency everywhere: ## Focus, ## Recent Progress, ## Key Insights, ## Momentum.
    This is the single default presentation layer for all user-facing context, status,
    plans, and responses (see workflows/SKILL.md).

    style="technical" returns the classic detailed internal form.
    """
    if style == "technical":
        briefing_lines = [f"## Project Context Briefing — {task_slug}"]

        live = _get_live_orchestration_state(task_slug)
        if live.get("current_focus"):
            briefing_lines.append(f"- Current Focus: {live['current_focus']}")

        handoffs = live.get("phase_handoffs", [])
        if handoffs:
            briefing_lines.append("- Recent Phase Handoffs:")
            for h in handoffs[-3:]:
                briefing_lines.append(f"  • {h['timestamp'][:16]}: {h['summary'][:120]}")

            decisions = live.get("key_decisions", [])
            if decisions:
                briefing_lines.append("- Key Recent Decisions:")
                for d in decisions[-3:]:
                    briefing_lines.append(f"  • {d['decision'][:100]}")

        # Deeper Synaptogenesis wiring in briefing: surface recent strong synapses (explicit memory connections)
        # and reinforce them on use (surfacing/reading = learning = stronger connections for peak efficiency).
        # This makes the briefing itself a mechanism for growing and strengthening the agent's synapse graph.
        try:
            om = _om()
            if om and hasattr(om, 'list_synapses'):
                recent_syn = om.list_synapses(limit=3, min_strength=0.5)
                if recent_syn:
                    briefing_lines.append("- Recent Synapses (explicit memory connections from Synaptogenesis):")
                    for s in recent_syn:
                        briefing_lines.append(f"  • {s.get('from','?')} <-> {s.get('to','?')} (strength={s.get('strength',0):.2f}, type={s.get('type','')})")
                    # Reinforce on surface/use
                    if om and hasattr(om, 'reinforce_synapse'):
                        for s in recent_syn:
                            try:
                                om.reinforce_synapse(s.get('from'), s.get('to'), delta=0.02)
                            except:
                                pass
                    briefing_lines.append("  (Synapses reinforced on use for ongoing learning.)")
        except Exception:
            pass

        try:
            recall = disciplined_recall(task_slug)
            if recall.get("live_phase_handoffs"):
                briefing_lines.append("- Live State Handoffs integrated into recall.")
            briefing_lines.append(f"- Recall Summary: {recall.get('summary', 'Multi-tier recall performed.')}")
        except Exception:
            briefing_lines.append("- Recall attempted.")

        try:
            handoffs = live.get("phase_handoffs", []) or []
            decisions = live.get("key_decisions", []) or []
            conflicts = []
            for h in handoffs[-4:]:
                s = h.get("summary", "").lower()
                if any(w in s for w in ["but ", "however", "contradict", "oppos", "drift", "incoher", "fray", "conflict"]):
                    conflicts.append(h.get("summary","")[:80])
            for d in decisions[-4:]:
                s = d.get("decision", "").lower()
                if any(w in s for w in ["but ", "however", "reconsider", "oppos", "instead"]):
                    conflicts.append(d.get("decision","")[:80])
            tapestry = None
            if conflicts:
                threads = [f"{h.get('timestamp','')[:16]}: {h.get('summary','')[:60]}" for h in handoffs[-3:]] + \
                          [f"{d.get('timestamp','')[:16]}: {d.get('decision','')[:60]}" for d in decisions[-3:]]
                tapestry = "RE-WOVEN TAPESTRY (DreamWeaver): " + " | ".join(threads[:5])
                tapestry += f" | RESOLVED CONTRADICTIONS: {'; '.join(conflicts[:2])} (diversity preserved, coherence emergent via narrative)."
                briefing_lines.append("- Coherent Tapestry (re-woven via DreamWeaver): " + tapestry[:200])
                try:
                    _persist_decision(task_slug, f"[REWEAVE] {tapestry[:300]}", category="phases")
                except Exception:
                    pass
                briefing_lines.append("  Inspect-weave guidance: Review tensions above; provide user direction to refine next weave (e.g. via record_phase_handoff or persist_decision).")
            if tapestry:
                briefing_lines.append("- DreamWeaver active (grounded adaptation): contradictions woven into narrative; see phases for persisted tapestries.")
            # Synaptogenesis surface
            try:
                om = _om()
                if om and hasattr(om, 'perform_synaptogenesis'):
                    syn = om.perform_synaptogenesis(task_slug, max_new=2)
                    if syn.get('new_synapses', 0) > 0:
                        ex = syn.get('created_examples', [{}])[0] or {}
                        msg = '- Synaptogenesis: {} new explicit synapses formed (e.g. {} <-> {}). Total: {}. Complements re-weave.'.format(
                            syn.get('new_synapses', 0),
                            ex.get('from', '?'),
                            ex.get('to', '?'),
                            syn.get('total_synapses', '?')
                        )
                        briefing_lines.append(msg)
            except Exception:
                pass
        except Exception:
            pass

        while len(briefing_lines) > max_bullets + 1:
            briefing_lines.pop()

        return "\n".join(briefing_lines)

    # === Friendly / Narrative style (default) ===
    live = _get_live_orchestration_state(task_slug)
    focus = live.get("current_focus", "our ongoing work")
    handoffs = live.get("phase_handoffs", []) or []
    decisions = live.get("key_decisions", []) or []

    try:
        task_dir = str(_get_state_dir() / "tasks" / task_slug)
        dec_file = os.path.join(task_dir, "decisions.json")
        file_decisions = []
        if os.path.exists(dec_file):
            with open(dec_file, "r", encoding="utf-8") as f:
                dec_data = json.load(f)
            if isinstance(dec_data, dict) and "content" in dec_data:
                file_decisions = [{"decision": dec_data["content"]}]
    except Exception:
        file_decisions = []

    lines = [
        f"## Focus\n{focus}\n",
    ]

    if handoffs:
        lines.append("## Recent Progress")
        for h in handoffs[-3:]:
            lines.append(f"- {h.get('timestamp','')[:16]}: {h.get('summary','')}")
        lines.append("")

    if decisions or file_decisions:
        lines.append("## Key Insights & Decisions")
        for d in (decisions[-3:] + file_decisions[-2:]):
            txt = d.get("decision", str(d)) if isinstance(d, dict) else str(d)
            lines.append(f"- {txt[:120]}")
        lines.append("")

    lines.append("## Momentum / Next Steps")
    if live.get("current_focus"):
        lines.append(f"1. Continue: {live['current_focus']}")
    else:
        lines.append("1. Maintain momentum on current priorities.")
    if handoffs:
        lines.append("2. Review latest phase handoff for context.")

    return "\n".join(lines).strip()


def persist_decision(
    task_slug: str,
    decision: str,
    category: str = "decisions",
) -> str:
    """Save the latest text for a category, then run a synapse pass."""
    from helixcore.local_semantic_memory import require_task_slug
    task_slug = require_task_slug(task_slug)
    messages = []

    if _write_local_memory(task_slug, category, decision):
        messages.append(f"Local memory written: tasks/{task_slug}/{category}")

    try:
        om = _om()
        if om and hasattr(om, 'perform_synaptogenesis'):
            syn_res = om.perform_synaptogenesis(task_slug, max_new=1)
            if syn_res.get('new_synapses', 0) > 0:
                messages.append(f"Synaptogenesis: {syn_res['new_synapses']} new synapse(s) formed from this decision")
            elif syn_res.get('reinforced', 0) > 0:
                messages.append(f"Synaptogenesis: reinforced {syn_res['reinforced']} connection(s)")
    except Exception:
        pass

    return " | ".join(messages)


def capture_milestone(
    task_slug: str,
    summary: str,
    decisions: list[str] | None = None,
    next_focus: str = "",
    write_to_memory: bool = True,
) -> dict:
    """Record a handoff and any decisions for a finished piece of work."""
    decisions = decisions or []

    if summary or next_focus:
        _record_phase_handoff = getattr(_om(), "record_phase_handoff", None)
        if _record_phase_handoff:
            _record_phase_handoff(summary=summary, next_focus=next_focus, task_slug=task_slug)

    for decision in decisions:
        if write_to_memory:
            _persist_decision(task_slug=task_slug, decision=decision)

    return {
        "milestone": summary,
        "decisions_recorded": len(decisions),
        "phase_handoff": bool(summary or next_focus),
    }


def transition_phase(
    task_slug: str,
    summary: str,
    next_focus: str,
    decisions: list[str] | None = None,
) -> dict:
    """Record a handoff, then any decisions, when moving to the next phase."""
    if summary or next_focus:
        _record_phase_handoff = getattr(_om(), "record_phase_handoff", None)
        if _record_phase_handoff:
            _record_phase_handoff(summary=summary, next_focus=next_focus, task_slug=task_slug)

    decisions = decisions or []
    for decision in decisions:
        _persist_decision(task_slug=task_slug, decision=decision)

    return {
        "transition": summary,
        "next_focus": next_focus,
        "decisions_recorded": len(decisions),
    }


__all__ = [
    "disciplined_recall",
    "synthesize_project_context_briefing",
    "persist_decision",
    "capture_milestone",
    "transition_phase",
]
