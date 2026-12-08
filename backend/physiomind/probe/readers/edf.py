"""EDF / EDF+ / BDF reader. Validates the header strictly; reads complete records only."""
from __future__ import annotations

import math
import os

import numpy as np

from ...core.schema import Issue
from .types import Channel, CorruptFileError, ReadResult

_SPEC = [("label", 16), ("transducer", 80), ("dim", 8), ("pmin", 8), ("pmax", 8),
         ("dmin", 8), ("dmax", 8), ("prefilter", 80), ("nsamp", 8), ("reserved", 32)]


def _txt(b: bytes) -> str:
    return b.decode("ascii", errors="replace").strip()


def _num(b: bytes, name: str, cast=float):
    s = _txt(b)
    try:
        return cast(s)
    except ValueError:
        raise CorruptFileError("bad_header_field", f"header field '{name}' is not numeric: {s[:20]!r}")


def read_edf(path: str) -> ReadResult:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(256)
        if len(head) < 256:
            raise CorruptFileError("truncated_header", f"file ends inside the 256-byte header ({len(head)} bytes)")
        is_bdf = head[0] == 0xFF
        bps = 3 if is_bdf else 2
        header_bytes = _num(head[184:192], "header_bytes", int)
        reserved = _txt(head[192:236])
        n_records = _num(head[236:244], "n_records", int)
        rec_dur = _num(head[244:252], "record_duration")
        ns = _num(head[252:256], "n_signals", int)
        if not 1 <= ns <= 1024:
            raise CorruptFileError("bad_header_field", f"implausible signal count {ns}")
        if header_bytes != 256 * (ns + 1):
            raise CorruptFileError("bad_header_length", f"header length {header_bytes} != 256*(ns+1)")
        if not (math.isfinite(rec_dur) and rec_dur > 0):
            raise CorruptFileError("bad_record_duration", f"record duration {rec_dur} is not positive")
        sig = f.read(ns * 256)
        if len(sig) < ns * 256:
            raise CorruptFileError("truncated_header", "file ends inside the signal header")

        cols, off = {}, 0
        for name, w in _SPEC:
            cols[name] = [sig[off + i * w: off + (i + 1) * w] for i in range(ns)]
            off += ns * w
        labels = [_txt(b) for b in cols["label"]]
        dims = [_txt(b) for b in cols["dim"]]
        nsamp = [_num(b, "samples_per_record", int) for b in cols["nsamp"]]
        pmin = [_num(b, "physical_min") for b in cols["pmin"]]
        pmax = [_num(b, "physical_max") for b in cols["pmax"]]
        dmin = [_num(b, "digital_min", int) for b in cols["dmin"]]
        dmax = [_num(b, "digital_max", int) for b in cols["dmax"]]
        is_ann = [l.lower().startswith(("edf annotations", "bdf annotations")) for l in labels]
        for i in range(ns):
            if nsamp[i] <= 0:
                raise CorruptFileError("bad_header_field", f"signal {i} has {nsamp[i]} samples per record")
            if not is_ann[i] and (dmax[i] == dmin[i] or pmax[i] == pmin[i]):
                raise CorruptFileError("bad_header_field", f"signal '{labels[i]}' has a degenerate scale")

        rec_samples = sum(nsamp)
        rec_bytes = rec_samples * bps
        avail = size - header_bytes
        issues: list[Issue] = []
        if n_records < 0:
            n_records = avail // rec_bytes
            issues.append(Issue(code="unknown_record_count", detail="record count not declared; inferred from file size", severity="info"))
        complete = min(n_records, avail // rec_bytes)
        truncated = complete < n_records
        if complete == 0:
            raise CorruptFileError("no_data_records", "no complete data record is present")
        if truncated:
            issues.append(Issue(code="truncated", detail=f"{complete} of {n_records} data records present; the rest is missing", severity="warning"))
        elif avail - complete * rec_bytes > 0:
            issues.append(Issue(code="trailing_bytes", detail=f"{avail - complete * rec_bytes} unused bytes after the last record", severity="info"))

        f.seek(header_bytes)
        raw = f.read(complete * rec_bytes)

    if is_bdf:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= (1 << 23), v - (1 << 24), v)
        arr = v.reshape(complete, rec_samples)
    else:
        arr = np.frombuffer(raw, dtype="<i2").reshape(complete, rec_samples)

    channels, pos = [], 0
    for i in range(ns):
        n = nsamp[i]
        if not is_ann[i]:
            gain = (pmax[i] - pmin[i]) / (dmax[i] - dmin[i])
            phys = arr[:, pos:pos + n].reshape(-1).astype(np.float64) * gain + (pmax[i] - gain * dmax[i])
            channels.append(Channel(label=labels[i], fs=n / rec_dur, unit=dims[i] or None, data=phys))
        pos += n
    if not channels:
        raise CorruptFileError("no_signal_channels", "file contains only annotation channels")
    if reserved.startswith(("EDF+D", "BDF+D")):
        issues.append(Issue(code="discontinuous_recording", detail="EDF+D: records are not contiguous; gap timing is not parsed yet", severity="warning"))
    fmt = ("bdf+" if reserved.startswith("BDF+") else "bdf") if is_bdf else ("edf+" if reserved.startswith("EDF+") else "edf")
    return ReadResult(fmt=fmt, channels=channels, issues=issues, truncated=truncated)
