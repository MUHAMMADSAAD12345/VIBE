```python
"""
Balance Finalization Subsystem.
Final DAG node: computes net worth, records balance history, detects collapse.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN

from backend.data.schemas import DayState
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem


class BalanceFinalizationSubsystem(BaseSubsystem):
    """Wraps up the daily state — net worth, balance history, collapse detection."""

    node_id = "balance_finalization"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        state = state.model_copy(deep=True)
        base = self.config.base_currency

        # ── Compute & store net worth ──────────────────────────────────
        state.net_worth = state.compute_net_worth(base)

        # ── Collapse detection ─────────────────────────────────────────
        total_balance = state.total_balance(base)
        if total_balance < Decimal("0"):
            if day not in state.collapse_events:
                state.collapse_events.append(day)

        # ── Append balance to history (as Decimal) ─────────────────────
        state.balance_history.append(total_balance)

        return state

```