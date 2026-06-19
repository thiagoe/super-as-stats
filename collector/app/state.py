from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass
class CollectorState:
    last_generation_seen: int = 0
    last_generation_updated_at: str | None = None
    last_reload_completed_at: str | None = None
    last_db_contact_at: str | None = None


def load_state(path: str) -> CollectorState:
    state_path = Path(path)
    if not state_path.exists():
        return CollectorState()
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    return CollectorState(**payload)


def persist_state(path: str, state: CollectorState) -> None:
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(asdict(state), indent=2), encoding="utf-8")


def mark_contact(state: CollectorState) -> CollectorState:
    state.last_db_contact_at = datetime.now(UTC).isoformat()
    return state


def mark_reload(state: CollectorState, generation: int) -> CollectorState:
    now = datetime.now(UTC).isoformat()
    state.last_generation_seen = generation
    state.last_generation_updated_at = now
    state.last_reload_completed_at = now
    return state
