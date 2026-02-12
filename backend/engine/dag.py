```python
"""
DAG Dependency Resolver.
Financial subsystems are nodes in a directed acyclic graph.
Execution order is determined by topological sort with deterministic tie-breaking.
Supports dynamic addition/removal of nodes during simulation.
"""

from __future__ import annotations

import copy
from graphlib import TopologicalSorter, CycleError


# Default DAG edges: node -> set of predecessors
DEFAULT_DEPENDENCIES: dict[str, set[str]] = {
    "fx_update": set(),
    "income": set(),
    "expenses": set(),
    "currency_conversion": {"fx_update", "income", "expenses"},
    "asset_valuation": {"fx_update"},
    "liquidity_check": {"currency_conversion", "asset_valuation"},
    "auto_liquidation": {"liquidity_check"},
    "credit_score": {"income", "expenses", "auto_liquidation"},
    "tax_calculation": {"currency_conversion", "asset_valuation", "auto_liquidation"},
    "balance_finalization": {"credit_score", "tax_calculation", "liquidity_check"},
}


class DAGResolver:
    """Resolves execution order of financial subsystems via topological sort."""

    def __init__(self, dependencies: dict[str, set[str]] | None = None):
        self._dependencies: dict[str, set[str]] = {}
        source = dependencies if dependencies is not None else DEFAULT_DEPENDENCIES
        for node, preds in source.items():
            self._dependencies[node] = set(preds)

    def resolve(self) -> list[str]:
        """Return a deterministic topological execution order.

        When multiple nodes are ready simultaneously, they are sorted
        alphabetically to guarantee determinism across runs.
        """
        sorter = TopologicalSorter()
        for node, preds in self._dependencies.items():
            sorter.add(node, *preds)

        sorter.prepare()
        order: list[str] = []
        while sorter.is_active():
            ready = sorted(sorter.get_ready())  # sorted() => determinism
            order.extend(ready)
            for node in ready:
                sorter.done(node)
        return order

    def add_node(self, node_id: str, depends_on: set[str] | None = None) -> None:
        """Add a new component to the DAG."""
        deps = depends_on if depends_on is not None else set()
        # Validate that predecessors exist
        for dep in deps:
            if dep not in self._dependencies:
                raise ValueError(f"Dependency '{dep}' not found in DAG")
        self._dependencies[node_id] = deps
        # Validate no cycles
        self._validate()

    def remove_node(self, node_id: str) -> None:
        """Remove a component and all references to it."""
        if node_id not in self._dependencies:
            raise ValueError(f"Node '{node_id}' not found in DAG")
        del self._dependencies[node_id]
        # Remove from all dependency sets
        for preds in self._dependencies.values():
            preds.discard(node_id)
        self._validate()

    def has_node(self, node_id: str) -> bool:
        return node_id in self._dependencies

    @property
    def nodes(self) -> set[str]:
        return set(self._dependencies.keys())

    def _validate(self) -> None:
        """Check for cycles. Raises CycleError if graph has cycles."""
        sorter = TopologicalSorter()
        for node, preds in self._dependencies.items():
            sorter.add(node, *preds)
        try:
            sorter.prepare()
        except CycleError:
            raise

    def clone(self) -> DAGResolver:
        """Create an independent copy of this DAG."""
        return DAGResolver(copy.deepcopy(self._dependencies))

```