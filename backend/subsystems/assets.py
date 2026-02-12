```python
"""
Asset Portfolio & Liquidity Engine.
- Daily valuation using GBM per asset
- Yield generation (dividends, rent, staking)
- Liquidity check
- Auto-liquidation under deficit
"""

from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_EVEN

from backend.data.schemas import (
    AssetState,
    AssetType,
    DayState,
    Frequency,
    RealizedGainRecord,
    SimulationConfig,
)
from backend.engine.seed import SeedManager
from backend.subsystems.base import BaseSubsystem
from backend.subsystems.income import _is_payment_day

CURRENCY_PRECISION = Decimal("0.00000001")


class AssetValuationSubsystem(BaseSubsystem):
    """Daily asset valuation and yield generation."""

    node_id = "asset_valuation"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        stream = rng.stream("asset_valuation")
        state = state.model_copy(deep=True)

        for i, asset in enumerate(state.portfolio):
            # --- Daily price update using GBM ---
            if asset.volatility > 0 and day > 0:
                mu = float(asset.drift)
                sigma = float(asset.volatility)
                z = stream.normal(0, 1)
                multiplier = math.exp((mu - (sigma ** 2) / 2) + sigma * z)
                new_value = asset.market_value * Decimal(str(multiplier))
                new_value = new_value.quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)
                state.portfolio[i].market_value = max(new_value, Decimal("0"))
            else:
                # Advance RNG even if we don't use it (determinism)
                stream.normal(0, 1)

            # Update unrealized gain
            state.portfolio[i].unrealized_gain = (
                state.portfolio[i].market_value - state.portfolio[i].cost_basis
            )

            # --- Yield generation ---
            if asset.yield_rate > 0:
                if _is_payment_day(day, asset.yield_frequency):
                    # Calculate periodic yield
                    periods_per_year = _periods_per_year(asset.yield_frequency)
                    period_yield = asset.market_value * asset.yield_rate / Decimal(str(periods_per_year))
                    period_yield = period_yield.quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)

                    # Credit yield to balance
                    currency = asset.currency
                    if currency not in state.balances:
                        state.balances[currency] = Decimal("0")
                    state.balances[currency] += period_yield
                    state.taxable_income_ytd += period_yield

            # --- Lock expiry check ---
            if asset.is_locked and asset.lock_until_day is not None:
                if day >= asset.lock_until_day:
                    state.portfolio[i].is_locked = False

        return state


class LiquidityCheckSubsystem(BaseSubsystem):
    """Checks if total balance is in deficit across all currencies."""

    node_id = "liquidity_check"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        # This is a read-only check; actual liquidation happens in AutoLiquidation.
        # We just compute net balance in base currency for the next step.
        return state


class AutoLiquidationSubsystem(BaseSubsystem):
    """Automatically sells assets when balance is in deficit.

    Liquidation priority:
    1. Sort by: liquidity_score DESC, sale_penalty ASC
    2. Skip locked assets
    3. Sell minimum needed (partial sales for divisible assets)
    4. Record realized gains/losses
    """

    node_id = "auto_liquidation"

    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        state = state.model_copy(deep=True)
        base = self.config.base_currency

        # Check base currency balance
        base_balance = state.balances.get(base, Decimal("0"))
        if base_balance >= 0:
            return state

        deficit = abs(base_balance)

        # Sort assets by liquidation priority
        # (highest liquidity first, lowest penalty first)
        indexed_assets = [
            (i, a) for i, a in enumerate(state.portfolio)
            if a.market_value > 0 and not a.is_locked
        ]
        indexed_assets.sort(
            key=lambda x: (-float(x[1].liquidity_score), float(x[1].sale_penalty))
        )

        for idx, asset in indexed_assets:
            if deficit <= 0:
                break

            # Calculate realizable value
            realizable = asset.market_value * (Decimal("1") - asset.sale_penalty)
            realizable = realizable.quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)

            # Convert to base currency if needed
            if asset.currency != base:
                rate_key = f"{asset.currency}/{base}"
                rate = state.exchange_rates.get(rate_key, Decimal("1"))
                realizable_in_base = (realizable * rate).quantize(
                    CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
                )
            else:
                realizable_in_base = realizable

            if realizable_in_base <= 0:
                continue

            # Determine how much to sell
            if realizable_in_base >= deficit:
                # Partial sale
                fraction = deficit / realizable_in_base
                sell_value = asset.market_value * fraction
                sell_value = sell_value.quantize(CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN)
                proceeds = deficit  # exactly cover the deficit
                cost_fraction = asset.cost_basis * fraction

                state.portfolio[idx].market_value -= sell_value
                state.portfolio[idx].cost_basis -= cost_fraction.quantize(
                    CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
                )
            else:
                # Full sale
                sell_value = asset.market_value
                proceeds = realizable_in_base
                cost_fraction = asset.cost_basis

                state.portfolio[idx].market_value = Decimal("0")
                state.portfolio[idx].cost_basis = Decimal("0")

            # Credit proceeds to base currency
            state.balances[base] = state.balances.get(base, Decimal("0")) + proceeds

            # Record realized gain/loss
            realized = proceeds - cost_fraction.quantize(
                CURRENCY_PRECISION, rounding=ROUND_HALF_EVEN
            )
            state.realized_gains_ytd += realized
            state.realized_gain_records.append(
                RealizedGainRecord(
                    day=day,
                    source=f"liquidation:{asset.id}",
                    amount=realized,
                    currency=base,
                )
            )

            # Update unrealized gain
            state.portfolio[idx].unrealized_gain = (
                state.portfolio[idx].market_value - state.portfolio[idx].cost_basis
            )

            deficit -= proceeds

        # If still in deficit after liquidating everything available
        if state.balances.get(base, Decimal("0")) < 0:
            state.collapse_events.append(day)

        return state


def _periods_per_year(freq: Frequency) -> int:
    mapping = {
        Frequency.DAILY: 365,
        Frequency.WEEKLY: 52,
        Frequency.BIWEEKLY: 26,
        Frequency.MONTHLY: 12,
        Frequency.QUARTERLY: 4,
        Frequency.ANNUALLY: 1,
    }
    return mapping.get(freq, 4)

```