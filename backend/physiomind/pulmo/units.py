"""Unit normalisation. Unknown units return None: values are then kept in native units, never guessed."""
from __future__ import annotations

import re

_FLOW = {"l/s": 1.0, "ls": 1.0, "l/min": 1 / 60, "lmin": 1 / 60, "l/m": 1 / 60, "ml/s": 1e-3, "mls": 1e-3,
         "ml/min": 1 / 60000, "mlmin": 1 / 60000, "m3/s": 1000.0}
_VOL = {"l": 1.0, "litre": 1.0, "liter": 1.0, "litres": 1.0, "liters": 1.0, "ml": 1e-3, "cc": 1e-3, "m3": 1000.0}
_PRES = {"cmh2o": 1.0, "cmh₂o": 1.0, "hpa": 1.01972, "mbar": 1.01972, "pa": 0.0101972, "kpa": 10.1972,
         "mmhg": 1.35951, "cmh20": 1.0}


def _key(u: str | None) -> str:
    return re.sub(r"[\s\.\^]", "", (u or "").lower())


def factor(kind: str, unit: str | None) -> float | None:
    """Multiplier converting `unit` to L/s (flow), L (volume) or cmH2O (pressure); None if unknown."""
    table = {"flow": _FLOW, "vol": _VOL, "pres": _PRES}[kind]
    return table.get(_key(unit))
