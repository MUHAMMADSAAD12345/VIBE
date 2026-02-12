```python
"""
Output Aggregation Layer.
Builds the final OutputPacket from simulation trajectory.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN
from typing import Optional

from backend.data.schemas import (
    AssetSummary,
    BalanceDistribution,
    CollapseRisk,
    DayState,
    OutputPacket,
    ScoreEvolution,
    SimulationConfig,
)


def aggregate_single_run(
    config: SimulationConfig,
    trajectory: list[DayState],
) -> OutputPacket:
    """Build an OutputPacket from a single simulation run's trajectory."""
    if not trajectory:
        return OutputPacket(simulation_seed=config.seed, horizon_days=config.horizon_days)

    base = config.base_currency
    final_state = trajectory[-1]

    # ── Balance trajectory ─────────────────────────────────────────────
    balance_traj = [float(s.total_balance(base)) for s in trajectory]

    # ── Finality (single run: expected = final, no percentiles) ───────
    final_balance = Decimal(str(balance_traj[-1])) if balance_traj else Decimal("0")
    finality = BalanceDistribution(
        expected=final_balance,
        p5=final_balance,
        p95=final_balance,
    )

    # ── Collapse Risk ──────────────────────────────────────────────────
    collapse_days = []
    for s in trajectory:
        collapse_days.append(1.0 if s.total_balance(base) < Decimal("0") else 0.0)

    first_collapse: Optional[int] = None
    for s in trajectory:
        if s.total_balance(base) < Decimal("0"):
            first_collapse = s.day
            break

    total_days = len(trajectory)
    collapse_prob = sum(collapse_days) / total_days if total_days > 0 else 0.0

    risk = CollapseRisk(
        probability=round(collapse_prob, 4),
        timing_day=first_collapse,
        density_curve=collapse_days,
    )

    # ── Credit & RSI trajectories ─────────────────────────────────────
    credit_traj = [float(s.credit_score) for s in trajectory]
    rsi_traj = [s.metrics.rsi for s in trajectory]

    scores = ScoreEvolution(
        final_credit_score=final_state.credit_score,
        credit_trajectory=credit_traj,
        final_rsi=final_state.metrics.rsi,
        rsi_trajectory=rsi_traj,
    )

    # ── Assets ─────────────────────────────────────────────────────────
    total_nav = final_state.total_asset_value(base)
    liquid_val = Decimal("0")
    composition: dict[str, float] = {}

    for asset in final_state.portfolio:
        atype = asset.asset_type.value
        val_in_base = asset.market_value
        if asset.currency != base:
            pair = f"{asset.currency}/{base}"
            rate = final_state.exchange_rates.get(pair, Decimal("1"))
            val_in_base = asset.market_value * rate

        composition[atype] = composition.get(atype, 0.0) + float(val_in_base)
        if asset.liquidity_score >= Decimal("0.5") and not asset.is_locked:
            liquid_val += val_in_base

    liquidity_ratio = float(liquid_val / total_nav) if total_nav > 0 else 1.0

    assets = AssetSummary(
        final_nav=total_nav,
        liquidity_ratio=round(liquidity_ratio, 4),
        portfolio_composition=composition,
    )

    # ── Vibe trajectory ────────────────────────────────────────────────
    vibe_traj = [s.metrics.vibe_state.value for s in trajectory]

    # ── State hashes ───────────────────────────────────────────────────
    state_hashes = [s.state_hash() for s in trajectory]

    return OutputPacket(
        finality=finality,
        balance_trajectory=balance_traj,
        risk=risk,
        final_vibe_state=final_state.metrics.vibe_state,
        final_pet_state=final_state.metrics.pet_state,
        vibe_trajectory=vibe_traj,
        scores=scores,
        assets=assets,
        simulation_seed=config.seed,
        horizon_days=config.horizon_days,
        total_snapshots=0,
        branches_computed=0,
        state_hashes=state_hashes,
    )


def aggregate_ensemble(
    config: SimulationConfig,
    outputs: list[OutputPacket],
) -> OutputPacket:
    """
    Combine multiple OutputPackets to compute percentile distributions.
    The base output structure comes from the first run; percentiles computed across all runs.
    """
    if not outputs:
        return OutputPacket(simulation_seed=config.seed, horizon_days=config.horizon_days)

    if len(outputs) == 1:
        return outputs[0]

    # Collect final balances for percentile computation
    final_balances = sorted(float(o.finality.expected) for o in outputs)
    n = len(final_balances)

    p5_idx = max(0, int(n * 0.05))
    p95_idx = min(n - 1, int(n * 0.95))

    expected = sum(final_balances) / n

    finality = BalanceDistribution(
        expected=Decimal(str(round(expected, 2))),
        p5=Decimal(str(round(final_balances[p5_idx], 2))),
        p95=Decimal(str(round(final_balances[p95_idx], 2))),
    )

    # Average collapse probability
    avg_collapse_prob = sum(o.risk.probability for o in outputs) / n

    # Use median trajectory for display
    median_output = outputs[n // 2]

    return OutputPacket(
        finality=finality,
        balance_trajectory=median_output.balance_trajectory,
        risk=CollapseRisk(
            probability=round(avg_collapse_prob, 4),
            timing_day=median_output.risk.timing_day,
            density_curve=median_output.risk.density_curve,
        ),
        final_vibe_state=median_output.final_vibe_state,
        final_pet_state=median_output.final_pet_state,
        vibe_trajectory=median_output.vibe_trajectory,
        scores=median_output.scores,
        assets=median_output.assets,
        simulation_seed=config.seed,
        horizon_days=config.horizon_days,
        total_snapshots=0,
        branches_computed=0,
        state_hashes=median_output.state_hashes,
    )

```