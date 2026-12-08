"""Infer signal modality from channel labels (a hint, reported as such, never a guarantee)."""
from __future__ import annotations

import re

from ..core.schema import Modality

_ECG_LIMB = {"i", "ii", "iii", "avr", "avl", "avf"}
_ECG_CHEST = {"v1", "v2", "v3", "v4", "v5", "v6"}
_EEG = {"fp1", "fp2", "fpz", "f3", "f4", "f7", "f8", "fz", "c3", "c4", "cz", "p3", "p4", "pz",
        "o1", "o2", "oz", "t3", "t4", "t5", "t6", "t7", "t8", "p7", "p8", "a1", "a2"}
_RESP = re.compile(r"flow|volume|\bvol\b|pressure|\bpaw\b|\bpao\b|resp|spiro|fvc|thora|abdom|nasal|airway", re.I)


def norm_label(label: str) -> str:
    s = label.lower().strip()
    s = re.sub(r"^(ecg|ekg|eeg)[\s:_\-]*", "", s)
    s = re.sub(r"^lead[\s_\-]*", "", s)
    return re.split(r"[-\s]", s)[0] if s else s


def limb_leads(labels: list[str]) -> set[str]:
    return {norm_label(l) for l in labels} & _ECG_LIMB


def infer_modality(labels: list[str]) -> Modality:
    score = {"ecg": 0, "eeg": 0, "resp": 0}
    for l in labels:
        low = l.lower().strip()
        n = norm_label(l)
        if re.match(r"^(ecg|ekg)\b", low) or n in _ECG_LIMB | _ECG_CHEST:
            score["ecg"] += 1
        if n in _EEG:
            score["eeg"] += 1
        if _RESP.search(l):
            score["resp"] += 1
    best = max(score, key=score.get)
    ties = [k for k, v in score.items() if v == score[best]]
    return best if score[best] > 0 and len(ties) == 1 else "unknown"  # type: ignore[return-value]
