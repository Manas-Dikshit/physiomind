from __future__ import annotations

from .schema import Provenance


class Ledger:
    """Issues sequential evidence ids so every parameter and finding is traceable."""

    def __init__(self, engine_version: str):
        self._n = 0
        self._v = engine_version

    def add(self, algorithm: str, inputs=(), segment=None, n_observations=None,
            assumptions=(), version: str = "1") -> Provenance:
        self._n += 1
        return Provenance(
            evidence_id=f"ev_{self._n:04d}", algorithm=algorithm, algorithm_version=version,
            inputs=list(inputs), segment=segment, n_observations=n_observations,
            assumptions=list(assumptions), code_ref=f"physiomind=={self._v}",
        )
