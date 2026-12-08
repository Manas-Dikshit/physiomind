"""Delimited text reader (CSV/TSV/whitespace). Infers header, time column and sampling rate."""
from __future__ import annotations

import re

import numpy as np

from ...core.schema import Issue
from .types import Channel, CorruptFileError, NotSignalError, ReadResult

_TIME_NAME = re.compile(r"^(time|t|timestamp|sec|secs|seconds|ms|elapsed)([\s_\-\[(].*)?$", re.I)
_FS_COMMENT = re.compile(r"(?:\bfs\b|sampl\w*[\s_]*(?:rate|freq\w*))\s*[=:]\s*([\d.]+)", re.I)
_UNIT = re.compile(r"[\(\[]\s*([^)\]]+?)\s*[\)\]]")


def _is_num(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def _split(line: str, delim: str | None) -> list[str]:
    return [c.strip() for c in (line.split(delim) if delim else line.split())]


def _pick_delim(lines: list[str]) -> str | None:
    sample = lines[:20]
    best, best_score = None, 0
    for d in (",", ";", "\t", "|"):
        counts = [ln.count(d) for ln in sample]
        if min(counts) > 0 and len(set(counts)) == 1:
            if counts[0] > best_score:
                best, best_score = d, counts[0]
    return best


def read_text_signal(path: str) -> ReadResult:
    with open(path, "rb") as f:
        sample = f.read(65536)
    if b"\x00" in sample:
        raise NotSignalError("binary content")
    dec = sample.decode("utf-8", errors="replace")
    if dec.count("\ufffd") > 0.01 * max(len(dec), 1):
        raise NotSignalError("not text")

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        raw_lines = f.read().splitlines()
    comments = [ln for ln in raw_lines if ln.lstrip().startswith("#")]
    lines = [ln.strip() for ln in raw_lines if ln.strip() and not ln.lstrip().startswith("#")]
    if len(lines) < 2:
        raise NotSignalError("too few lines")

    fs_meta = None
    for ln in comments + lines[:3]:
        m = _FS_COMMENT.search(ln)
        if m:
            try:
                fs_meta = float(m.group(1))
            except ValueError:
                pass
            break

    delim = _pick_delim(lines)
    first = _split(lines[0], delim)
    has_header = any(not _is_num(c) for c in first)
    names = first if has_header else [f"ch{i}" for i in range(len(first))]
    body = lines[1:] if has_header else lines
    ncol = len(names)

    rows, bad = [], 0
    for ln in body:
        cells = _split(ln, delim)
        if len(cells) != ncol:
            bad += 1
            continue
        vals, ok = [], True
        for c in cells:
            try:
                vals.append(float(c))
            except ValueError:
                vals.append(float("nan"))
                ok = False
        if not ok:
            bad += 1
        rows.append(vals)
    if len(rows) < 2:
        raise NotSignalError("no numeric rows")
    total = len(body)
    numeric_cols = [j for j in range(ncol) if np.isfinite(np.array([r[j] for r in rows])).mean() > 0.5]
    if not numeric_cols:
        raise NotSignalError("no numeric columns")
    if bad / total > 0.05:
        raise CorruptFileError("malformed_rows", f"{bad} of {total} data rows are malformed or non-numeric")

    arr = np.array(rows, dtype=np.float64)
    issues: list[Issue] = []
    if bad:
        issues.append(Issue(code="malformed_rows", detail=f"{bad} of {total} rows malformed; treated as missing samples", severity="warning"))

    t_idx = next((j for j in numeric_cols if has_header and _TIME_NAME.match(names[j])), None)
    fs = fs_meta
    if t_idx is not None:
        t = arr[:, t_idx] * (1e-3 if re.match(r"^(ms)\b|_ms|\[ms\]|\(ms\)", names[t_idx], re.I) else 1.0)
        dt = np.diff(t[np.isfinite(t)])
        pos = dt[dt > 0]
        if len(pos) >= 1:
            med = float(np.median(pos))
            if np.std(pos) / med < 1e-2 or np.mean(np.abs(pos - med) < 0.01 * med) > 0.95:
                fs = 1.0 / med
                gaps = int(np.sum(dt > 1.5 * med))
                if gaps:
                    issues.append(Issue(code="gap", detail=f"{gaps} timing gap(s) larger than 1.5 sample intervals", severity="warning"))
            else:
                issues.append(Issue(code="irregular_time", detail="time column is not uniformly sampled; rate not assumed", severity="warning"))
    if fs is None:
        issues.append(Issue(code="fs_unknown", detail="no time column or declared sampling rate; rate-dependent parameters are unknown", severity="warning"))

    chans = []
    for j in numeric_cols:
        if j == t_idx:
            continue
        m = _UNIT.search(names[j])
        label = _UNIT.sub("", names[j]).strip() or names[j]
        chans.append(Channel(label=label, fs=fs, unit=m.group(1) if m else None, data=arr[:, j]))
    if not chans:
        raise NotSignalError("only a time column")
    return ReadResult(fmt="text-delimited", channels=chans, issues=issues)
