```python
"""
Metrics Computation Module.
Computes shock clustering density, recovery slope, RSI, vibe state, and pet state.
Applied as a post-DAG step each day by the SimulationEngine.
"""

from __future__ import annotations

from decimal import Decimal

from backend.data.schemas import DayState, MetricsSnapshot, VibeState, PetState


def compute_metrics(state: DayState, base_currency: str) -> MetricsSnapshot:
    """Compute all behavioural metrics from current state and history."""
    history = [float(b) for b in state.balance_history]

    shock_density = _shock_clustering_density(history)
    recovery_slope = _recovery_slope(history)
    rsi = _resilience_shock_index(history)
    vibe = _vibe_state(shock_density, recovery_slope, history, state.collapse_events, state.day)
    pet = _pet_state(vibe, state.credit_score)

    return MetricsSnapshot(
        shock_density=shock_density,
        recovery_slope=recovery_slope,
        vibe_state=vibe,
        pet_state=pet,
        rsi=rsi,
    )


# ---------------------------------------------------------------------------
# Shock Clustering Density
# ---------------------------------------------------------------------------

def _shock_clustering_density(
    history: list[float],
    window: int = 30,
    k: float = 2.0,
) -> float:
    """
    ShockDensity_t = (1/W) * Σ 1[|ΔB_i| > k·σ_B]  over rolling window.
    """
    if len(history) < 3:
        return 0.0

    deltas = [history[i] - history[i - 1] for i in range(1, len(history))]

    # Use the most recent `window` deltas
    recent = deltas[-window:] if len(deltas) > window else deltas

    if len(recent) < 2:
        return 0.0

    mean_d = sum(recent) / len(recent)
    variance = sum((d - mean_d) ** 2 for d in recent) / len(recent)
    sigma = variance ** 0.5

    if sigma < 1e-12:
        return 0.0

    threshold = k * sigma
    shocks = sum(1 for d in recent if abs(d) > threshold)

    return round(shocks / len(recent), 4)


# ---------------------------------------------------------------------------
# Recovery Slope
# ---------------------------------------------------------------------------

def _recovery_slope(history: list[float]) -> float:
    """
    RecoverySlope = (B_current - B_nadir) / days_since_nadir.
    Measured in base_currency / day.
    """
    if len(history) < 2:
        return 0.0

    # Find most recent local minimum (nadir) — walk back from current
    current = history[-1]
    nadir_val = current
    nadir_idx = len(history) - 1

    for i in range(len(history) - 2, max(len(history) - 61, -1), -1):
        # Look back up to 60 days
        if history[i] < nadir_val:
            nadir_val = history[i]
            nadir_idx = i

    days_since = len(history) - 1 - nadir_idx
    if days_since == 0:
        return 0.0

    slope = (current - nadir_val) / days_since
    return round(slope, 4)


# ---------------------------------------------------------------------------
# RSI (Resilience Shock Index)
# ---------------------------------------------------------------------------

def _resilience_shock_index(
    history: list[float],
    window: int = 30,
    epsilon: float = 1e-8,
) -> float:
    """
    RSI = AvgRecoverySlope_30d / (AvgShockMagnitude_30d + ε).
    Higher = better ability to absorb shocks.
    """
    if len(history) < 3:
        return 1.0

    deltas = [history[i] - history[i - 1] for i in range(1, len(history))]
    recent = deltas[-window:] if len(deltas) > window else deltas

    gains = [d for d in recent if d > 0]
    losses = [abs(d) for d in recent if d < 0]

    avg_recovery = (sum(gains) / len(recent)) if gains else 0.0
    avg_shock = (sum(losses) / len(recent)) if losses else 0.0

    rsi = avg_recovery / (avg_shock + epsilon)
    return round(min(rsi, 10.0), 4)  # cap at 10


# ---------------------------------------------------------------------------
# Vibe & Pet State
# ---------------------------------------------------------------------------

def _vibe_state(
    shock_density: float,
    recovery_slope: float,
    history: list[float],
    collapse_events: list[int],
    current_day: int,
) -> VibeState:
    """
    Map quantitative metrics to qualitative vibe state.
    thriving: ShockDensity < 0.1 AND RecoverySlope > 0 AND balance growing
    stable:   ShockDensity < 0.2 AND no collapse risk
    stressed: ShockDensity 0.2–0.5 OR deficit in last 30 days
    critical: ShockDensity > 0.5 OR active collapse event
    """
    # Check for recent collapse events (within last 7 days)
    recent_collapse = any(
        abs(current_day - e) <= 7 for e in collapse_events
    )

    if shock_density > 0.5 or recent_collapse:
        return VibeState.CRITICAL

    # Check for deficit in last 30 days
    recent_deficit = False
    if len(history) > 1:
        look_back = history[-30:] if len(history) >= 30 else history
        recent_deficit = any(b < 0 for b in look_back)

    if shock_density >= 0.2 or recent_deficit:
        return VibeState.STRESSED

    # Check balance trend (growing)
    balance_growing = False
    if len(history) >= 7:
        recent_avg = sum(history[-7:]) / 7
        prior_avg = sum(history[-14:-7]) / 7 if len(history) >= 14 else recent_avg
        balance_growing = recent_avg > prior_avg

    if shock_density < 0.1 and recovery_slope > 0 and balance_growing:
        return VibeState.THRIVING

    return VibeState.STABLE


def _pet_state(vibe: VibeState, credit_score: Decimal) -> PetState:
    """
    happy:      Vibe is thriving, credit > 750
    content:    Vibe is stable, credit > 650
    worried:    Vibe is stressed
    distressed: Vibe is critical
    """
    if vibe == VibeState.CRITICAL:
        return PetState.DISTRESSED
    if vibe == VibeState.STRESSED:
        return PetState.WORRIED
    if vibe == VibeState.THRIVING and credit_score > Decimal("750"):
        return PetState.HAPPY
    if vibe == VibeState.STABLE and credit_score > Decimal("650"):
        return PetState.CONTENT
    return PetState.CONTENT  # default

```