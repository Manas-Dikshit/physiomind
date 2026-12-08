from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ...core.schema import Issue


class CorruptFileError(Exception):
    """Content matches a known format but is structurally invalid."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code, self.detail = code, detail


class NotSignalError(Exception):
    """Content is not recognisable as a numeric signal file."""


@dataclass
class Channel:
    label: str
    fs: float | None
    unit: str | None
    data: np.ndarray  # float64, physical units


@dataclass
class ReadResult:
    fmt: str
    channels: list[Channel]
    issues: list[Issue] = field(default_factory=list)
    truncated: bool = False
