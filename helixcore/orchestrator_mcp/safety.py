#!/usr/bin/env python3
"""Status report for the local journal."""

import json


def get_status_report(friendly: bool = True) -> str:
    """Say what this install does and where it writes."""
    from . import get_state_dir
    state = str(get_state_dir())
    if friendly:
        return (
            "HelixCore is running as a local journal. No services are required.\n"
            f"State folder: {state}\n"
            "Daily path: begin, handoff, decide, recall, briefing, milestone, and pulse."
        )
    return json.dumps({"mode": "standalone", "state_dir": state}, indent=2)


__all__ = ["get_status_report"]
