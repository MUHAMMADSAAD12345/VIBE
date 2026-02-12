```python
"""
Deterministic RNG Manager.
Each subsystem gets its own independent stream derived from the master seed.
This ensures adding/removing subsystems doesn't change other subsystems' random sequences.
"""

from __future__ import annotations

import numpy as np


class SeedManager:
    """Manages deterministic random number generation for the simulation."""

    def __init__(self, master_seed: int):
        self._master_seed = master_seed
        self._master = np.random.Generator(np.random.PCG64(master_seed))
        self._streams: dict[str, np.random.Generator] = {}
        self._stream_seeds: dict[str, int] = {}

    @property
    def master_seed(self) -> int:
        return self._master_seed

    def stream(self, namespace: str) -> np.random.Generator:
        """Get or create a deterministic sub-stream for a specific subsystem.

        The sub-seed is derived from the master RNG, but once created the
        stream is independent — it won't be affected by other streams.
        """
        if namespace not in self._streams:
            sub_seed = int(self._master.integers(0, 2**63))
            self._stream_seeds[namespace] = sub_seed
            self._streams[namespace] = np.random.Generator(
                np.random.PCG64(sub_seed)
            )
        return self._streams[namespace]

    def get_state(self) -> dict:
        """Capture full RNG state for snapshot fidelity."""
        state: dict = {
            "master_seed": self._master_seed,
            "master_state": self._master.bit_generator.state,
            "streams": {},
        }
        for ns, rng in self._streams.items():
            state["streams"][ns] = {
                "sub_seed": self._stream_seeds[ns],
                "bit_generator_state": rng.bit_generator.state,
            }
        return state

    def restore_state(self, state: dict) -> None:
        """Restore full RNG state from a snapshot."""
        self._master_seed = state["master_seed"]
        self._master.bit_generator.state = state["master_state"]
        self._streams.clear()
        self._stream_seeds.clear()
        for ns, stream_state in state["streams"].items():
            sub_seed = stream_state["sub_seed"]
            self._stream_seeds[ns] = sub_seed
            rng = np.random.Generator(np.random.PCG64(sub_seed))
            rng.bit_generator.state = stream_state["bit_generator_state"]
            self._streams[ns] = rng

    def clone(self) -> SeedManager:
        """Create an independent clone with identical RNG state."""
        new_mgr = SeedManager.__new__(SeedManager)
        new_mgr._master_seed = self._master_seed
        new_mgr._master = np.random.Generator(np.random.PCG64(self._master_seed))
        new_mgr._master.bit_generator.state = self._master.bit_generator.state
        new_mgr._streams = {}
        new_mgr._stream_seeds = dict(self._stream_seeds)
        for ns, rng in self._streams.items():
            new_rng = np.random.Generator(np.random.PCG64(self._stream_seeds[ns]))
            new_rng.bit_generator.state = rng.bit_generator.state
            new_mgr._streams[ns] = new_rng
        return new_mgr

```