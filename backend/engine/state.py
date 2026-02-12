```python
"""
State Management — Immutable state store with snapshot and branching support.
"""

from __future__ import annotations

import copy
import uuid
from decimal import Decimal

from backend.data.schemas import DayState


class StateStore:
    """Manages the full timeline of day states with snapshot/branch support."""

    def __init__(self) -> None:
        self._history: list[DayState] = []
        self._snapshots: dict[str, DayState] = {}
        self._snapshot_rng_states: dict[str, dict] = {}

    # ----- History -----

    def commit(self, state: DayState) -> None:
        """Append a finalized day state to the history."""
        self._history.append(state.model_copy(deep=True))

    @property
    def history(self) -> list[DayState]:
        return self._history

    def get_day(self, day: int) -> DayState | None:
        """Retrieve state for a specific day."""
        if 0 <= day < len(self._history):
            return self._history[day]
        return None

    @property
    def latest(self) -> DayState | None:
        return self._history[-1] if self._history else None

    @property
    def length(self) -> int:
        return len(self._history)

    # ----- Snapshots -----

    def snapshot(self, state: DayState, rng_state: dict | None = None) -> str:
        """Create an immutable snapshot. Returns a unique snapshot ID."""
        snap_id = f"snap_{state.day}_{uuid.uuid4().hex[:8]}"
        self._snapshots[snap_id] = state.model_copy(deep=True)
        if rng_state is not None:
            self._snapshot_rng_states[snap_id] = copy.deepcopy(rng_state)
        return snap_id

    def restore(self, snapshot_id: str) -> DayState:
        """Restore a snapshot (returns a deep copy to prevent mutation)."""
        if snapshot_id not in self._snapshots:
            raise KeyError(f"Snapshot '{snapshot_id}' not found")
        return self._snapshots[snapshot_id].model_copy(deep=True)

    def get_rng_state(self, snapshot_id: str) -> dict | None:
        """Get the RNG state associated with a snapshot."""
        return copy.deepcopy(self._snapshot_rng_states.get(snapshot_id))

    @property
    def snapshot_ids(self) -> list[str]:
        return list(self._snapshots.keys())

    @property
    def snapshot_count(self) -> int:
        return len(self._snapshots)

    # ----- Trajectory extraction -----

    def balance_trajectory(self, base_currency: str) -> list[Decimal]:
        """Extract daily total balance across all currencies."""
        return [s.total_balance(base_currency) for s in self._history]

    def credit_trajectory(self) -> list[Decimal]:
        return [s.credit_score for s in self._history]

    def vibe_trajectory(self) -> list[str]:
        return [s.metrics.vibe_state.value for s in self._history]

    def rsi_trajectory(self) -> list[float]:
        return [s.metrics.rsi for s in self._history]

    def net_worth_trajectory(self, base_currency: str) -> list[Decimal]:
        return [s.compute_net_worth(base_currency) for s in self._history]

    def collapse_days(self) -> list[int]:
        """Days where total balance went negative (collapse events)."""
        days: list[int] = []
        for s in self._history:
            if s.collapse_events and s.day in s.collapse_events:
                days.append(s.day)
        return days

```