```python
"""
Multi-Currency Exchange Engine.
Generates daily exchange rates via Geometric Brownian Motion.
All conversions go through the base currency (triangulation) to prevent drift.
Uses Decimal arithmetic for precision.
"""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_EVEN

from backend.data.schemas import (
    DayState,
    RealizedGainRecord,
    SimulationConfig,
)
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem

# Precision context for currency operations
CURRENCY_PRECISION = Decimal("0.00000001")  # 8 decimal places


def _to_decimal(value: float) -> Decimal:
    """Convert float to Decimal safely."""
    return Decimal(str(value))


class FXUpdateSubsystem(BaseSubsystem):
    """Updates exchange rates daily using seeded GBM."""

    node_id = "fx_update"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        stream = rng.stream("fx_update")
        state = state.model_copy(deep=True)

        for pair in self.config.currencies:
            pair_key = f"{pair.base}/{pair.quote}"
            reverse_key = f"{pair.quote}/{pair.base}"

            # Get previous rate or use initial
            prev_rate = state.exchange_rates.get(pair_key, pair.initial_rate)

            if day == 0:
                # Use initial rates on day 0
                new_rate = pair.initial_rate
            else:
                # GBM: S_{t+1} = S_t * exp((mu - sigma^2/2)*dt + sigma*sqrt(dt)*Z)
                mu = float(pair.mu)
                sigma = float(pair.sigma)
                z = stream.normal(0, 1)
                drift = (mu - (sigma ** 2) / 2)
                shock = sigma * z
                multiplier = math.exp(drift + shock)
                new_rate = prev_rate * _to_decimal(multiplier)

            # Quantize to prevent precision blow-up
            new_rate = new_rate.quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)

            state.exchange_rates[pair_key] = new_rate
            # Store reverse rate
            if new_rate > 0:
                state.exchange_rates[reverse_key] = (
                    Decimal("1") / new_rate
                ).quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)

        return state


class CurrencyConversionSubsystem(BaseSubsystem):
    """Handles currency conversions at transaction time.

    In a real simulation, conversions happen as part of income/expense processing.
    This subsystem normalizes multi-currency balances by converting negative
    balances using available positive balances in other currencies.
    """

    node_id = "currency_conversion"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        state = state.model_copy(deep=True)
        base = self.config.base_currency

        # Find currencies with negative balances (deficits)
        deficit_currencies = [
            (cur, bal) for cur, bal in state.balances.items() if bal < 0
        ]

        if not deficit_currencies:
            return state

        # Find currencies with positive balances (surplus) — prefer base currency first
        surplus_currencies = sorted(
            [(cur, bal) for cur, bal in state.balances.items() if bal > 0],
            key=lambda x: (x[0] != base, -float(x[1])),  # base first, then largest
        )

        for deficit_cur, deficit_amount in deficit_currencies:
            needed = abs(deficit_amount)

            for i, (surplus_cur, surplus_bal) in enumerate(surplus_currencies):
                if surplus_bal <= 0 or needed <= 0:
                    continue

                # Convert via base currency (triangulation)
                rate = self._get_rate(state, surplus_cur, deficit_cur)
                if rate is None or rate <= 0:
                    continue

                # How much surplus do we need to cover the deficit?
                surplus_needed = (needed / rate).quantize(
                    CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
                )
                actual_surplus = min(surplus_needed, surplus_bal)
                converted = (actual_surplus * rate).quantize(
                    CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
                )

                # Execute conversion
                state.balances[surplus_cur] -= actual_surplus
                state.balances[deficit_cur] += converted
                surplus_currencies[i] = (surplus_cur, surplus_bal - actual_surplus)
                needed -= converted

                # Record realized gain from the FX conversion itself
                # (simplified: gain = 0 for currency held at face value)

            # Update deficit tracking
            if state.balances[deficit_cur] < 0 and deficit_cur != base:
                # Still in deficit after conversions — this stays as is
                pass

        return state

    def _get_rate(
        self, state: DayState, from_cur: str, to_cur: str
    ) -> Decimal | None:
        """Get exchange rate from_cur → to_cur via triangulation through base."""
        if from_cur == to_cur:
            return Decimal("1")

        base = self.config.base_currency

        if from_cur == base:
            key = f"{base}/{to_cur}"
            return state.exchange_rates.get(key)
        elif to_cur == base:
            key = f"{from_cur}/{base}"
            return state.exchange_rates.get(key)
        else:
            # Triangulate: from_cur → base → to_cur
            rate1 = state.exchange_rates.get(f"{from_cur}/{base}")
            rate2 = state.exchange_rates.get(f"{base}/{to_cur}")
            if rate1 is not None and rate2 is not None:
                return (rate1 * rate2).quantize(
                    CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
                )
            return None


def convert_amount(
    amount: Decimal,
    from_cur: str,
    to_cur: str,
    exchange_rates: dict[str, Decimal],
    base_currency: str,
) -> Decimal:
    """Utility: convert an amount between currencies using current rates."""
    if from_cur == to_cur:
        return amount

    if from_cur == base_currency:
        rate = exchange_rates.get(f"{base_currency}/{to_cur}", Decimal("1"))
        return (amount * rate).quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)
    elif to_cur == base_currency:
        rate = exchange_rates.get(f"{from_cur}/{base_currency}", Decimal("1"))
        return (amount * rate).quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)
    else:
        # Triangulate
        rate1 = exchange_rates.get(f"{from_cur}/{base_currency}", Decimal("1"))
        rate2 = exchange_rates.get(f"{base_currency}/{to_cur}", Decimal("1"))
        return (amount * rate1 * rate2).quantize(
            CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
        )

```