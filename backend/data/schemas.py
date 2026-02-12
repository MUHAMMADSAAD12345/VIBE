```python
"""
Future Wallet — Data Schemas
All Pydantic models for configuration, state, and output.
Monetary values use str → Decimal to prevent float contamination.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Frequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUALLY = "annually"


class AssetType(str, Enum):
    CASH = "cash"
    STOCKS = "stocks"
    REAL_ESTATE = "real_estate"
    CRYPTO = "crypto"
    FIXED_DEPOSIT = "fixed_deposit"
    BONDS = "bonds"


class VibeState(str, Enum):
    THRIVING = "thriving"
    STABLE = "stable"
    STRESSED = "stressed"
    CRITICAL = "critical"


class PetState(str, Enum):
    HAPPY = "happy"
    CONTENT = "content"
    WORRIED = "worried"
    DISTRESSED = "distressed"


# ---------------------------------------------------------------------------
# Configuration Models (Input)
# ---------------------------------------------------------------------------

class CurrencyConfig(BaseModel):
    base: str = Field(..., description="Base currency code (e.g. USD)")
    quote: str = Field(..., description="Quote currency code (e.g. EUR)")
    initial_rate: Decimal = Field(..., description="Initial exchange rate (base/quote)")
    mu: Decimal = Field(default=Decimal("0.0001"), description="Daily drift")
    sigma: Decimal = Field(default=Decimal("0.005"), description="Daily volatility")


class IncomeStream(BaseModel):
    source: str = Field(..., description="Income source label")
    amount: Decimal = Field(..., description="Base amount per period")
    currency: str = Field(default="USD")
    frequency: Frequency = Field(default=Frequency.MONTHLY)
    start_day: int = Field(default=0, description="Day this stream begins")
    end_day: Optional[int] = Field(default=None, description="Day this stream ends (None=forever)")
    variability: Decimal = Field(default=Decimal("0"), description="Std dev as fraction of amount (0=fixed)")


class ExpenseStream(BaseModel):
    category: str = Field(..., description="Expense category label")
    amount: Decimal = Field(..., description="Base amount per period")
    currency: str = Field(default="USD")
    frequency: Frequency = Field(default=Frequency.MONTHLY)
    start_day: int = Field(default=0)
    end_day: Optional[int] = Field(default=None)
    variability: Decimal = Field(default=Decimal("0"), description="Std dev as fraction of amount")


class Liability(BaseModel):
    name: str = Field(..., description="Liability label")
    principal: Decimal = Field(..., description="Outstanding principal")
    annual_rate: Decimal = Field(..., description="Annual interest rate (e.g. 0.05 for 5%)")
    min_payment: Decimal = Field(..., description="Minimum monthly payment")
    currency: str = Field(default="USD")


class AssetConfig(BaseModel):
    id: str = Field(..., description="Unique asset identifier")
    asset_type: AssetType = Field(...)
    currency: str = Field(default="USD")
    market_value: Decimal = Field(...)
    cost_basis: Decimal = Field(default=Decimal("0"), description="Original purchase cost")
    volatility: Decimal = Field(default=Decimal("0.01"), description="Daily volatility (σ)")
    drift: Decimal = Field(default=Decimal("0.0002"), description="Daily expected return (μ)")
    yield_rate: Decimal = Field(default=Decimal("0"), description="Annual yield (dividends/rent/staking)")
    yield_frequency: Frequency = Field(default=Frequency.QUARTERLY)
    is_locked: bool = Field(default=False)
    lock_until_day: Optional[int] = Field(default=None, description="Day the lock expires")
    liquidity_score: Decimal = Field(default=Decimal("1.0"), description="0=illiquid, 1=instant")
    sale_penalty: Decimal = Field(default=Decimal("0.0"), description="Fraction lost on sale (0-1)")


class TaxBracket(BaseModel):
    lower: Decimal = Field(...)
    upper: Decimal = Field(...)
    rate: Decimal = Field(..., description="Tax rate for this bracket (e.g. 0.22)")


class TaxConfig(BaseModel):
    brackets: list[TaxBracket] = Field(default_factory=list)
    tax_days: list[int] = Field(default_factory=lambda: [90, 180, 270, 365],
                                description="Days on which tax is settled")


class UserProfile(BaseModel):
    name: str = Field(default="User")
    country: str = Field(default="US")
    risk_tolerance: Decimal = Field(default=Decimal("0.5"), description="0=conservative, 1=aggressive")


class BranchScenario(BaseModel):
    name: str = Field(..., description="Scenario label")
    description: str = Field(default="")
    snapshot_day: int = Field(..., description="Day from which to branch")
    # Overrides (None = keep original)
    income_multiplier: Optional[Decimal] = Field(default=None)
    expense_multiplier: Optional[Decimal] = Field(default=None)
    add_income: Optional[list[IncomeStream]] = Field(default=None)
    remove_income: Optional[list[str]] = Field(default=None, description="Source names to remove")
    add_expense: Optional[list[ExpenseStream]] = Field(default=None)
    remove_expense: Optional[list[str]] = Field(default=None)
    add_assets: Optional[list[AssetConfig]] = Field(default=None)
    remove_assets: Optional[list[str]] = Field(default=None, description="Asset IDs to remove")


class SimulationConfig(BaseModel):
    """Complete simulation configuration — the sole input to the engine."""
    seed: int = Field(default=42, description="Master deterministic seed")
    horizon_days: int = Field(default=365, description="Total days to simulate")
    base_currency: str = Field(default="USD", description="Reporting currency")

    currencies: list[CurrencyConfig] = Field(default_factory=list)
    user: UserProfile = Field(default_factory=UserProfile)
    income_streams: list[IncomeStream] = Field(default_factory=list)
    expense_streams: list[ExpenseStream] = Field(default_factory=list)
    liabilities: list[Liability] = Field(default_factory=list)
    assets: list[AssetConfig] = Field(default_factory=list)
    tax_config: TaxConfig = Field(default_factory=TaxConfig)

    initial_balance: Decimal = Field(default=Decimal("10000"), description="Starting balance in base currency")
    initial_credit_score: Decimal = Field(default=Decimal("700"))

    snapshot_days: list[int] = Field(default_factory=list)
    branch_scenarios: list[BranchScenario] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Runtime State Models
# ---------------------------------------------------------------------------

class AssetState(BaseModel):
    """Runtime state of a single asset."""
    id: str
    asset_type: AssetType
    currency: str
    market_value: Decimal
    cost_basis: Decimal
    volatility: Decimal
    drift: Decimal
    yield_rate: Decimal
    yield_frequency: Frequency
    is_locked: bool
    lock_until_day: Optional[int]
    liquidity_score: Decimal
    sale_penalty: Decimal
    unrealized_gain: Decimal = Decimal("0")

    @classmethod
    def from_config(cls, cfg: AssetConfig) -> AssetState:
        return cls(
            id=cfg.id,
            asset_type=cfg.asset_type,
            currency=cfg.currency,
            market_value=cfg.market_value,
            cost_basis=cfg.cost_basis if cfg.cost_basis else cfg.market_value,
            volatility=cfg.volatility,
            drift=cfg.drift,
            yield_rate=cfg.yield_rate,
            yield_frequency=cfg.yield_frequency,
            is_locked=cfg.is_locked,
            lock_until_day=cfg.lock_until_day,
            liquidity_score=cfg.liquidity_score,
            sale_penalty=cfg.sale_penalty,
            unrealized_gain=Decimal("0"),
        )


class LiabilityState(BaseModel):
    """Runtime state of a liability."""
    name: str
    principal: Decimal
    annual_rate: Decimal
    min_payment: Decimal
    currency: str
    days_overdue: int = 0
    total_paid: Decimal = Decimal("0")


class MetricsSnapshot(BaseModel):
    """Daily metrics snapshot."""
    shock_density: float = 0.0
    recovery_slope: float = 0.0
    vibe_state: VibeState = VibeState.STABLE
    pet_state: PetState = PetState.CONTENT
    rsi: float = 1.0


class RealizedGainRecord(BaseModel):
    """Record of a realized gain/loss event."""
    day: int
    source: str
    amount: Decimal
    currency: str


class DayState(BaseModel):
    """Complete snapshot of the simulation at a specific day."""
    day: int = 0
    balances: dict[str, Decimal] = Field(default_factory=dict)
    exchange_rates: dict[str, Decimal] = Field(default_factory=dict)
    portfolio: list[AssetState] = Field(default_factory=list)
    liabilities: list[LiabilityState] = Field(default_factory=list)
    credit_score: Decimal = Decimal("700")
    tax_owed: Decimal = Decimal("0")
    tax_paid_ytd: Decimal = Decimal("0")
    realized_gains_ytd: Decimal = Decimal("0")
    taxable_income_ytd: Decimal = Decimal("0")
    realized_gain_records: list[RealizedGainRecord] = Field(default_factory=list)
    net_worth: Decimal = Decimal("0")
    metrics: MetricsSnapshot = Field(default_factory=MetricsSnapshot)

    # Rolling history for metrics (kept as part of state for snapshot fidelity)
    balance_history: list[Decimal] = Field(default_factory=list)
    shock_events: list[int] = Field(default_factory=list)
    collapse_events: list[int] = Field(default_factory=list)
    daily_income: Decimal = Decimal("0")
    daily_expenses: Decimal = Decimal("0")

    # RNG state for snapshot restore fidelity
    rng_state: Optional[dict] = Field(default=None)

    def total_balance(self, base_currency: str) -> Decimal:
        """Sum all balances converted to base currency."""
        total = Decimal("0")
        for currency, amount in self.balances.items():
            if currency == base_currency:
                total += amount
            else:
                pair_key = f"{currency}/{base_currency}"
                rate = self.exchange_rates.get(pair_key, Decimal("1"))
                total += amount * rate
        return total

    def total_asset_value(self, base_currency: str) -> Decimal:
        """Sum all asset market values converted to base currency."""
        total = Decimal("0")
        for asset in self.portfolio:
            if asset.currency == base_currency:
                total += asset.market_value
            else:
                pair_key = f"{asset.currency}/{base_currency}"
                rate = self.exchange_rates.get(pair_key, Decimal("1"))
                total += asset.market_value * rate
        return total

    def total_liability(self) -> Decimal:
        """Sum all outstanding principals."""
        return sum((li.principal for li in self.liabilities), Decimal("0"))

    def compute_net_worth(self, base_currency: str) -> Decimal:
        return self.total_balance(base_currency) + self.total_asset_value(base_currency) - self.total_liability()

    def state_hash(self) -> str:
        """Deterministic hash of all financial state (excludes rng_state)."""
        data = self.model_dump_json(exclude={"rng_state"})
        return hashlib.sha256(data.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Output Models
# ---------------------------------------------------------------------------

class BalanceDistribution(BaseModel):
    expected: Decimal = Decimal("0")
    p5: Decimal = Decimal("0")
    p95: Decimal = Decimal("0")


class CollapseRisk(BaseModel):
    probability: float = 0.0
    timing_day: Optional[int] = None
    density_curve: list[float] = Field(default_factory=list)


class ScoreEvolution(BaseModel):
    final_credit_score: Decimal = Decimal("700")
    credit_trajectory: list[float] = Field(default_factory=list)
    final_rsi: float = 1.0
    rsi_trajectory: list[float] = Field(default_factory=list)


class AssetSummary(BaseModel):
    final_nav: Decimal = Decimal("0")
    liquidity_ratio: float = 1.0
    portfolio_composition: dict[str, float] = Field(default_factory=dict)


class OutputPacket(BaseModel):
    """Final simulation output — maps exactly to spec §4."""
    # Finality
    finality: BalanceDistribution = Field(default_factory=BalanceDistribution)
    balance_trajectory: list[float] = Field(default_factory=list)

    # Risk
    risk: CollapseRisk = Field(default_factory=CollapseRisk)

    # Health
    final_vibe_state: VibeState = VibeState.STABLE
    final_pet_state: PetState = PetState.CONTENT
    vibe_trajectory: list[str] = Field(default_factory=list)

    # Scores
    scores: ScoreEvolution = Field(default_factory=ScoreEvolution)

    # Assets
    assets: AssetSummary = Field(default_factory=AssetSummary)

    # Metadata
    simulation_seed: int = 0
    horizon_days: int = 0
    total_snapshots: int = 0
    branches_computed: int = 0
    state_hashes: list[str] = Field(default_factory=list)


class BranchComparison(BaseModel):
    """Result of comparing two branch runs."""
    base_name: str = "baseline"
    scenario_name: str = ""
    base_output: OutputPacket = Field(default_factory=OutputPacket)
    scenario_output: OutputPacket = Field(default_factory=OutputPacket)
    balance_diff: Decimal = Decimal("0")
    risk_diff: float = 0.0
    credit_diff: Decimal = Decimal("0")

```