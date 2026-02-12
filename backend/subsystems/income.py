```python
"""
Income Processor — handles salary, freelance, dividends, and other income streams.
Supports variable income with seeded randomness.
"""

from __future__ import annotations

from decimal import Decimal

from backend.data.schemas import DayState, Frequency, SimulationConfig
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem


def _is_payment_day(day: int, frequency: Frequency) -> bool:
    """Check if the given day is a payment day for the given frequency."""
    if frequency == Frequency.DAILY:
        return True
    elif frequency == Frequency.WEEKLY:
        return day % 7 == 0
    elif frequency == Frequency.BIWEEKLY:
        return day % 14 == 0
    elif frequency == Frequency.MONTHLY:
        return day % 30 == 0
    elif frequency == Frequency.QUARTERLY:
        return day % 90 == 0
    elif frequency == Frequency.ANNUALLY:
        return day % 365 == 0
    return False


class IncomeProcessor(BaseSubsystem):
    node_id = "income"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        stream = rng.stream("income")
        state = state.model_copy(deep=True)
        total_income = Decimal("0")

        for inc in self.config.income_streams:
            # Check if stream is active
            if day < inc.start_day:
                continue
            if inc.end_day is not None and day > inc.end_day:
                continue

            # Check if today is a payment day
            adjusted_day = day - inc.start_day
            if not _is_payment_day(adjusted_day, inc.frequency):
                continue

            # Calculate amount with optional variability
            amount = inc.amount
            if inc.variability > 0:
                noise = Decimal(str(stream.normal(0, float(inc.variability))))
                amount = amount * (Decimal("1") + noise)
                amount = max(amount, Decimal("0"))  # income can't go negative

            # Credit to balance in the income's currency
            currency = inc.currency
            if currency not in state.balances:
                state.balances[currency] = Decimal("0")
            state.balances[currency] += amount
            total_income += amount

            # Track taxable income
            state.taxable_income_ytd += amount

        state.daily_income = total_income
        return state

```