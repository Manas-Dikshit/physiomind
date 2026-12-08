"""Per-capability sufficiency checks.

Thresholds are PROVISIONAL engineering gates (duration/rate needed before a parameter
is attempted). They are deliberately conservative and will be replaced by the
calibrated identifiability rules of each domain engine.
"""
from __future__ import annotations

import re

from ..core.schema import CapabilityCheck, Domain
from .modality import limb_leads
from .readers.types import Channel

_FLOW = re.compile(r"flow", re.I)
_VOL = re.compile(r"volume|\bvol\b|fvc", re.I)
_PRES = re.compile(r"pressure|\bpaw\b|\bpao\b|\bpes\b", re.I)


def _chk(name: str, ok: bool, reason: str) -> CapabilityCheck:
    return CapabilityCheck(capability=name, supported=ok, reason=None if ok else reason)


def assess(domain: Domain, channels: list[Channel]) -> list[CapabilityCheck]:
    labels = [c.label for c in channels]
    fss = [c.fs for c in channels if c.fs]
    fs = min(fss) if fss and len(fss) == len(channels) else None
    dur = max((len(c.data) / c.fs for c in channels if c.fs), default=None)

    def need(min_fs: float, min_dur: float) -> str | None:
        if fs is None:
            return "sampling rate unknown"
        if fs < min_fs * (1 - 1e-6):  # tolerate float error in rates inferred from timestamps
            return f"sampling rate {fs:g} Hz is below the {min_fs:g} Hz needed"
        if dur is None or dur < min_dur:
            return f"recording of {dur or 0:.1f} s is shorter than the {min_dur:g} s needed"
        return None

    out: list[CapabilityCheck] = []
    if domain == "cardio":
        for name, mf, md in [("heart_rate", 100, 5), ("rr_distribution", 100, 10),
                             ("short_term_variability", 100, 60), ("qt_interval", 250, 10)]:
            r = need(mf, md)
            out.append(_chk(name, r is None, r or ""))
        out.append(_chk("frontal_axis", len(limb_leads(labels)) >= 2, "needs at least two identifiable limb leads (e.g. I and aVF)"))
        out.append(_chk("source_reconstruction_3d", False, "not identifiable from surface leads without a volume-conductor model"))
    elif domain == "pulmo":
        has_flow = any(_FLOW.search(l) for l in labels)
        has_vol = any(_VOL.search(l) for l in labels)
        has_pres = any(_PRES.search(l) for l in labels)
        r = need(20, 6)
        out.append(_chk("fvc_fev1", r is None and (has_flow or has_vol), r or "needs a flow or volume channel"))
        r = need(10, 20)
        out.append(_chk("tidal_rate", r is None and (has_flow or has_vol), r or "needs a flow or volume channel"))
        out.append(_chk("resistance_compliance", has_pres and (has_flow or has_vol) and need(20, 20) is None,
                        "needs a pressure channel together with flow or volume"))
        out.append(_chk("predicted_value_comparison", False, "no age, sex or height available in the file"))
    else:
        r = need(64, 10)
        out.append(_chk("dominant_frequency", r is None, r or ""))
        r = need(100, 30)
        out.append(_chk("band_power", r is None, r or ""))
        r2 = need(64, 30)
        out.append(_chk("channel_relationships", r2 is None and len(channels) >= 2, r2 or "needs at least two channels"))
        out.append(_chk("source_localisation", False, "no electrode geometry or anatomical information"))
    return out
