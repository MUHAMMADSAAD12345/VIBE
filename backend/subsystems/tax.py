```python
"""
Taxation Engine.
Progressive tax brackets with distinction between realized and unrealized gains.
Tax obligations are calculated daily, settled on configurable tax days.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN

from backend.data.schemas import DayState, SimulationConfig
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem


class TaxCalculationSubsystem(BaseSubsystem):
    """Calculates and settles tax obligations."""

    node_id = "tax_calculation"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        state = state.model_copy(deep=True)
        base = self.config.base_currency

        # Calculate total taxable amount year-to-date
        total_taxable = state.taxable_income_ytd + max(
            state.realized_gains_ytd, Decimal("0")
        )

        # Apply progressive brackets
        tax = _calculate_progressive_tax(total_taxable, self.config.tax_config.brackets)

        # Net new obligation (what's owed minus what's already been paid)
        state.tax_owed = max(tax - state.tax_paid_ytd, Decimal("0"))

        # Settle tax on tax days
        if day in self.config.tax_config.tax_days:
            owed = state.tax_owed
            if owed > 0:
                available = state.balances.get(base, Decimal("0"))
                payment = min(owed, max(available, Decimal("0")))

                state.balances[base] = state.balances.get(base, Decimal("0")) - payment
                state.tax_paid_ytd += payment
                state.tax_owed -= payment

        # Year reset on day 365 (or multiples)
        if day > 0 and day % 365 == 0:
            state.taxable_income_ytd = Decimal("0")
            state.realized_gains_ytd = Decimal("0")
            state.tax_paid_ytd = Decimal("0")
            state.realized_gain_records = []

        return state


def _calculate_progressive_tax(
    total_taxable: Decimal,
    brackets: list,
) -> Decimal:
    """Apply progressive tax brackets to a total taxable amount."""
    if not brackets or total_taxable <= 0:
        return Decimal("0")

    tax = Decimal("0")
    remaining = total_taxable

    for bracket in sorted(brackets, key=lambda b: b.lower):
        if remaining <= 0:
            break

        bracket_width = bracket.upper - bracket.lower
        taxable_in_bracket = min(remaining, bracket_width)
        tax += taxable_in_bracket * bracket.rate
        remaining -= taxable_in_bracket

    return tax.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

```