```python
"""
Abstract base class for all financial subsystems.
Every subsystem is a DAG node with a uniform interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from backend.data.schemas import DayState, SimulationConfig
from backend.engine.seed import SeedManager


class BaseSubsystem(ABC):
    """Interface that every financial subsystem must implement."""

    node_id: str  # unique DAG node identifier

    def __init__(self, config: SimulationConfig):
        self.config = config

    @abstractmethod
    def process(self, state: DayState, day: int, rng: SeedManager) -> DayState:
        """Process this component's logic for a single day.

        Args:
            state: Current day state (to be read; return a modified copy).
            day: Current simulation day (0-indexed).
            rng: Seeded RNG manager.

        Returns:
            New DayState with this subsystem's updates applied.
        """
        ...

```