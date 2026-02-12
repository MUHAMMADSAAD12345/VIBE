```python
"""
Expense & Liability Processor — handles recurring expenses and debt payments.
"""

from __future__ import annotations

from decimal import Decimal

from backend.data.schemas import DayState, Frequency, SimulationConfig
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem
from backend.subsystems.income import _is_payment_day


class ExpenseProcessor(BaseSubsystem):
    node_id = "expenses"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        stream = rng.stream("expenses")
        state = state.model_copy(deep=True)
        total_expenses = Decimal("0")

        # --- Process recurring expenses ---
        for exp in self.config.expense_streams:
            if day < exp.start_day:
                continue
            if exp.end_day is not None and day > exp.end_day:
                continue

            adjusted_day = day - exp.start_day
            if not _is_payment_day(adjusted_day, exp.frequency):
                continue

            amount = exp.amount
            if exp.variability > 0:
                noise = Decimal(str(stream.normal(0, float(exp.variability))))
                amount = amount * (Decimal("1") + noise)
                amount = max(amount, Decimal("0"))  # expense amount can't be negative

            currency = exp.currency
            if currency not in state.balances:
                state.balances[currency] = Decimal("0")
            state.balances[currency] -= amount
            total_expenses += amount

        # --- Process liability payments (monthly) ---
        if day % 30 == 0:
            for i, lia in enumerate(state.liabilities):
                if lia.principal <= 0:
                    continue

                # Calculate daily interest accrual for the month (simplified to monthly)
                monthly_rate = lia.annual_rate / Decimal("12")
                interest = lia.principal * monthly_rate
                payment = max(lia.min_payment, interest)

                # Check if we can afford the payment
                currency = lia.currency
                if currency not in state.balances:
                    state.balances[currency] = Decimal("0")

                available = state.balances[currency]
                if available >= payment:
                    # Full payment
                    state.balances[currency] -= payment
                    principal_reduction = payment - interest
                    state.liabilities[i].principal = max(
                        Decimal("0"), lia.principal - principal_reduction
                    )
                    state.liabilities[i].total_paid += payment
                    state.liabilities[i].days_overdue = 0
                    total_expenses += payment
                else:
                    # Partial or missed payment
                    actual_payment = max(available, Decimal("0"))
                    state.balances[currency] -= actual_payment
                    if actual_payment > interest:
                        state.liabilities[i].principal -= (actual_payment - interest)
                    state.liabilities[i].total_paid += actual_payment
                    state.liabilities[i].days_overdue += 30
                    total_expenses += actual_payment

        state.daily_expenses = total_expenses
        return state

```