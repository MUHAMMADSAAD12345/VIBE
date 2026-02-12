```python
"""
Credit Scoring System.
Gradual scoring model dependent on debt ratio, payment punctuality, and restructuring.
Discrete daily approximation of the integral from the spec.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN

from backend.data.schemas import DayState, SimulationConfig
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem

# Credit score bounds (FICO-like range)
CS_MIN = Decimal("300")
CS_MAX = Decimal("850")

# Tunable weights
ALPHA = Decimal("0.3")   # debt ratio weight
BETA = Decimal("0.5")    # punctuality weight
GAMMA = Decimal("0.2")   # restructuring weight

# Target debt ratio
TARGET_DEBT_RATIO = Decimal("0.3")


class CreditScoreSubsystem(BaseSubsystem):
    """Updates credit score daily based on financial behavior."""

    node_id = "credit_score"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        state = state.model_copy(deep=True)

        if day == 0:
            # Initialize from config on day 0
            state.credit_score = self.config.initial_credit_score
            return state

        cs = state.credit_score

        # --- Debt Ratio Component ---
        total_debt = state.total_liability()
        total_balance = state.total_balance(self.config.base_currency)
        total_assets = state.total_asset_value(self.config.base_currency)
        total_worth = total_balance + total_assets

        if total_worth > 0:
            debt_ratio = total_debt / total_worth
        else:
            debt_ratio = Decimal("1") if total_debt > 0 else Decimal("0")

        # Score toward target debt ratio: positive if below target, negative if above
        delta_debt = _clamp(TARGET_DEBT_RATIO - debt_ratio, Decimal("-1"), Decimal("1"))

        # --- Punctuality Component ---
        overdue_count = sum(
            1 for lia in state.liabilities if lia.days_overdue > 0 and lia.principal > 0
        )
        on_time_count = sum(
            1 for lia in state.liabilities if lia.days_overdue == 0 and lia.principal > 0
        )

        if overdue_count == 0 and on_time_count > 0:
            delta_punct = Decimal("1")
        elif overdue_count > 0:
            delta_punct = Decimal("-2") * Decimal(str(overdue_count))
        else:
            delta_punct = Decimal("0")

        # --- Restructuring Component ---
        # Restructuring is treated as a major negative event
        # Detected via large principal changes (>50% reduction in a single period)
        delta_restr = Decimal("0")
        # (For now, no restructuring detection — it would need state comparison
        # between periods, which we track via collapse events)
        if state.collapse_events and day in state.collapse_events:
            delta_restr = Decimal("-5")

        # --- Composite update ---
        daily_change = (
            ALPHA * delta_debt
            + BETA * delta_punct
            + GAMMA * delta_restr
        )

        # Scale down for daily granularity (these coefficients are designed for monthly)
        daily_change = daily_change / Decimal("30")

        cs = cs + daily_change
        cs = _clamp(cs, CS_MIN, CS_MAX)
        cs = cs.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

        state.credit_score = cs
        return state


def _clamp(value: Decimal, lo: Decimal, hi: Decimal) -> Decimal:
    return max(lo, min(hi, value))

```