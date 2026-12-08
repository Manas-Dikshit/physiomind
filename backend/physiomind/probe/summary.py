from __future__ import annotations

import numpy as np

from ..core.schema import Issue, SignalSummary
from .readers.types import Channel


def build_summary(channels: list[Channel]) -> tuple[SignalSummary, list[Issue]]:
    issues: list[Issue] = []
    fs = [c.fs for c in channels]
    n = [int(len(c.data)) for c in channels]
    amin, amax = [], []
    for c in channels:
        finite = c.data[np.isfinite(c.data)]
        amin.append(float(finite.min()) if finite.size else None)
        amax.append(float(finite.max()) if finite.size else None)
        n_nan = int(len(c.data) - finite.size)
        if n_nan:
            issues.append(Issue(code="missing_samples", detail=f"{c.label}: {n_nan} missing or non-finite samples", severity="warning"))
        if finite.size > 1 and float(np.ptp(finite)) == 0.0:
            issues.append(Issue(code="flatline", detail=f"{c.label}: constant signal", severity="warning"))
    known = [f for f in fs if f]
    durations = [n[i] / fs[i] for i in range(len(channels)) if fs[i]]
    common = fs[0] if fs and all(f is not None and abs(f - fs[0]) < 1e-9 for f in fs) else None
    return SignalSummary(
        n_channels=len(channels),
        channel_labels=[c.label for c in channels],
        fs_hz=common,
        fs_hz_by_channel=fs,
        duration_s=max(durations) if durations else None,
        n_samples_per_channel=n,
        units=[c.unit for c in channels],
        amplitude_min=amin,
        amplitude_max=amax,
    ), issues
