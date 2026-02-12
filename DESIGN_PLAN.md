````markdown
# Future Wallet — Design Plan

## High-Fidelity Financial Projection & Simulation Engine

> **Author:** Solo Developer | **Event:** DATAFEST'26  
> **Time Budget:** 24–48 hours | **Deliverable:** Code Submission + Report

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Tech Stack & Justification](#3-tech-stack--justification)
4. [Project Structure](#4-project-structure)
5. [Layer-by-Layer Detailed Design](#5-layer-by-layer-detailed-design)
   - 5.1 [Input & Configuration Layer](#51-input--configuration-layer)
   - 5.2 [Synthetic Data Generation](#52-synthetic-data-generation)
   - 5.3 [Core Simulation Engine](#53-core-simulation-engine)
   - 5.4 [DAG Dependency Resolver](#54-dag-dependency-resolver)
   - 5.5 [Financial Subsystems](#55-financial-subsystems)
   - 5.6 [State Management & Branching](#56-state-management--branching)
   - 5.7 [Metrics & Behavioral Layer](#57-metrics--behavioral-layer)
   - 5.8 [Output & Aggregation Layer](#58-output--aggregation-layer)
6. [Data Models](#6-data-models)
7. [Determinism Strategy](#7-determinism-strategy)
8. [Validation & Compliance](#8-validation--compliance)
9. [API Design](#9-api-design)
10. [Frontend Considerations](#10-frontend-considerations)
11. [Build Priority & Sprint Plan](#11-build-priority--sprint-plan)
12. [Risk Mitigation](#12-risk-mitigation)

---

## 1. Executive Summary

Future Wallet is a **deterministic financial simulation engine** that models the day-by-day evolution of a user's economic state across a configurable time horizon. The engine ingests structured financial profiles (income, expenses, liabilities, assets, behavioral attributes), resolves inter-component dependencies via a DAG, and produces high-resolution trajectory data including balance distributions, collapse risk, credit evolution, and qualitative health metrics.

### Key Design Principles

| Principle | Implementation |
|-----------|---------------|
| **Determinism** | Seeded PRNG (`numpy.random.Generator`), `Decimal` arithmetic, stable topological sort |
| **Daily Granularity** | Every computation occurs in a per-day loop — no aggregation shortcuts |
| **DAG-Driven** | All financial subsystems are nodes; execution order is resolved via topological sort |
| **Immutable State** | Each day produces a frozen state snapshot; branching uses deep copies |
| **Separation of Concerns** | Each subsystem is an independent, testable module with a uniform interface |

---

## 2. Architecture Overview

The system is decomposed into **6 layers**, each with a clear responsibility boundary:

```
┌─────────────────────────────────────────────────────────────────┐
│                        📥 INPUT LAYER                          │
│  Config (JSON) │ Synthetic Data Generator │ Seed Manager        │
├─────────────────────────────────────────────────────────────────┤
│                    ⚙️ CORE SIMULATION ENGINE                    │
│  DAG Resolver  │  Daily Step Executor  │  State Machine         │
├─────────────────────────────────────────────────────────────────┤
│                 💰 FINANCIAL SUBSYSTEMS (DAG Nodes)              │
│  Income │ Expenses │ FX Engine │ Assets │ Credit │ Tax          │
├─────────────────────────────────────────────────────────────────┤
│                    💾 STATE MANAGEMENT                           │
│  Immutable State Store │ Snapshot Manager │ Branch/Merge Engine │
├─────────────────────────────────────────────────────────────────┤
│                 📊 METRICS & BEHAVIORAL LAYER                   │
│  Shock Density │ Recovery Slope │ Vibe Score │ Pet State │ RSI  │
├─────────────────────────────────────────────────────────────────┤
│                        📤 OUTPUT LAYER                          │
│  Balance Dist. │ Collapse Risk │ Health │ Scores │ NAV/Liquidity│
└─────────────────────────────────────────────────────────────────┘
```

### Data Flow Summary

```
Config + Seed
      │
      ▼
┌──────────────┐     ┌──────────────────────────┐
│  Initialize  │────▶│  For each day t = 0 → T  │◀─── Loop
│  State       │     │                          │
└──────────────┘     │  1. Update FX rates       │
                     │  2. Topo-sort DAG          │
                     │  3. Execute each node      │
                     │  4. Commit day state       │
                     │  5. Compute metrics        │
                     │  6. Snapshot (if needed)   │
                     │  7. Rebuild DAG (if changed│
                     └─────────────┬──────────────┘
                                   │ Done
                                   ▼
                     ┌──────────────────────────┐
                     │  Aggregate Statistics     │
                     │  Produce Output Packet    │
                     └──────────────────────────┘
```

---

## 3. Tech Stack & Justification

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| **Language** | Python 3.11+ | Rich numerical ecosystem, rapid prototyping, `graphlib` in stdlib |
| **Financial Math** | `Decimal` (stdlib) + `numpy` | `Decimal` for precise currency ops; `numpy` for statistical aggregation |
| **DAG Resolution** | `graphlib.TopologicalSorter` | Python stdlib (3.9+), no external dependency, supports dynamic DAGs |
| **Data Models** | `Pydantic v2` | Validation, serialization, immutability (`frozen=True`), JSON schema generation |
| **RNG** | `numpy.random.Generator(PCG64)` | Reproducible, high-quality, supports independent streams |
| **API** | `FastAPI` | Async-capable, auto-docs, Pydantic-native, minimal boilerplate |
| **Frontend** | `Next.js` (React) | Requested stack; charts via `Recharts` or `Chart.js` |
| **Data Viz** | `Recharts` / `Chart.js` | Lightweight, React-compatible, time-series friendly |
| **Testing** | `pytest` | Fast, fixture-based, parametrize for determinism tests |
| **Serialization** | JSON | Human-readable configs, easy debugging, Pydantic native |

---

## 4. Project Structure

```
future-wallet/
├── backend/
│   ├── main.py                     # FastAPI app entry point
│   ├── config.py                   # Global settings, env vars
│   │
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── core.py                 # SimulationEngine class — orchestrates everything
│   │   ├── dag.py                  # DAG builder, resolver, dynamic mutation
│   │   ├── state.py                # DayState, StateStore, immutable snapshots
│   │   ├── seed.py                 # Deterministic RNG manager
│   │   └── loop.py                 # Daily step executor logic
│   │
│   ├── subsystems/
│   │   ├── __init__.py
│   │   ├── base.py                 # Abstract base class for all subsystems
│   │   ├── income.py               # Income stream processor
│   │   ├── expenses.py             # Expense & liability processor
│   │   ├── currency.py             # Multi-currency exchange engine
│   │   ├── assets.py               # Asset portfolio, valuation, liquidation
│   │   ├── credit.py               # Credit score evolution
│   │   └── tax.py                  # Progressive taxation engine
│   │
│   ├── metrics/
│   │   ├── __init__.py
│   │   ├── shock.py                # Shock clustering density
│   │   ├── recovery.py             # Recovery slope analyzer
│   │   ├── vibe.py                 # Vibe & pet state calculator
│   │   └── aggregator.py           # Statistical aggregation for output
│   │
│   ├── data/
│   │   ├── __init__.py
│   │   ├── schemas.py              # All Pydantic models (config, state, output)
│   │   ├── generator.py            # Synthetic data & scenario generator
│   │   └── samples/                # Pre-built sample configs
│   │       ├── basic_salary.json
│   │       ├── multi_currency.json
│   │       └── volatile_portfolio.json
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py               # API endpoint definitions
│   │   └── websocket.py            # Real-time simulation streaming (stretch)
│   │
│   └── tests/
│       ├── test_determinism.py     # Same seed → same output
│       ├── test_currency.py        # Precision, round-trip consistency
│       ├── test_dag.py             # Cycle detection, dynamic mutation
│       ├── test_snapshot.py        # Branch/restore fidelity
│       ├── test_tax.py             # Realized vs unrealized alignment
│       └── test_subsystems.py      # Unit tests per subsystem
│
├── frontend/
│   ├── package.json
│   ├── next.config.js
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx            # Main dashboard
│   │   │   └── layout.tsx
│   │   ├── components/
│   │   │   ├── SimulationForm.tsx   # Input configuration UI
│   │   │   ├── TrajectoryChart.tsx  # Balance over time
│   │   │   ├── RiskGauge.tsx        # Collapse probability display
│   │   │   ├── CreditEvolution.tsx  # Credit score timeline
│   │   │   ├── AssetBreakdown.tsx   # Portfolio composition
│   │   │   ├── VibeIndicator.tsx    # Vibe & pet state visual
│   │   │   └── BranchComparison.tsx # Side-by-side what-if
│   │   ├── lib/
│   │   │   └── api.ts              # Backend API client
│   │   └── types/
│   │       └── index.ts            # TypeScript types matching Pydantic schemas
│   └── public/
│
├── docs/
│   └── DESIGN_PLAN.md              # This file
│
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## 5. Layer-by-Layer Detailed Design

### 5.1 Input & Configuration Layer

The simulation is configured via a single `SimulationConfig` JSON object. This is the **sole input** to the engine — everything, including randomness, is derived from it.

**Config Schema (key fields):**

```python
class SimulationConfig(BaseModel, frozen=True):
    seed: int                           # Master deterministic seed
    horizon_days: int                   # Total days to simulate (e.g., 365, 1825)
    base_currency: str                  # Reporting currency (e.g., "USD")
    
    currencies: list[CurrencyConfig]    # Supported currencies + initial rates
    user: UserProfile                   # Name, country, risk tolerance
    income_streams: list[IncomeStream]  # Salary, freelance, dividends, etc.
    expense_streams: list[ExpenseStream]# Rent, subscriptions, variable spending
    liabilities: list[Liability]        # Loans, credit card debt
    assets: list[AssetConfig]           # Stocks, real estate, crypto, savings
    tax_config: TaxConfig               # Brackets, realized/unrealized rules
    
    snapshot_days: list[int] = []       # Days on which to auto-snapshot
    branch_scenarios: list[BranchScenario] = []  # What-if configs
```

**Design Decisions:**
- All monetary values in config use `str` → parsed to `Decimal` to avoid float contamination.
- Config is **frozen** (immutable) once loaded — the engine never mutates its input.
- Supports both file-based (JSON) and API-based (POST body) input.

---

... (truncated for brevity in commit) ...
