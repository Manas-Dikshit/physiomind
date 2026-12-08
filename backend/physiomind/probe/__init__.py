"""Content-based file probing: identify, validate and assess sufficiency of one upload."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..core.schema import DOMAIN_MODALITY, Domain, FileProbe, FileState, Issue
from .modality import infer_modality
from .readers.edf import read_edf
from .readers.text import read_text_signal
from .readers.types import Channel, CorruptFileError, NotSignalError
from .sniff import sniff
from .sufficiency import assess
from .summary import build_summary

SIGNAL_EXTS = {".edf", ".bdf", ".csv", ".txt", ".tsv", ".xml", ".hea"}
EXPECTED_EXT = {"edf": {".edf"}, "edf+": {".edf"}, "bdf": {".bdf"}, "bdf+": {".bdf"},
                "text-delimited": {".csv", ".txt", ".tsv", ".dat"}, "xml": {".xml"},
                "wfdb-header": {".hea"}}


@dataclass
class ProbeOutcome:
    probe: FileProbe
    channels: list[Channel] | None = None


def probe_file(path: str, domain: Domain, upload_id: str, declared_name: str | None = None) -> ProbeOutcome:
    ext = Path(declared_name or path).suffix.lower() or None

    def build(fmt, state, issues, modality="unknown", match="ambiguous", summary=None, suff=None, channels=None):
        mismatch = bool(fmt and ext and fmt in EXPECTED_EXT and ext not in EXPECTED_EXT[fmt])
        return ProbeOutcome(FileProbe(
            upload_id=upload_id, detected_format=fmt, declared_extension=ext, extension_mismatch=mismatch,
            detected_modality=modality, domain_match=match, state=state, summary=summary,
            sufficiency=suff or [], issues=issues), channels)

    def fail(fmt, state, code, detail):
        return build(fmt, state, [Issue(code=code, detail=detail, severity="error")])

    if os.path.getsize(path) == 0:
        return fail(None, FileState.CORRUPTED, "empty_file", "the file contains no data")
    with open(path, "rb") as f:
        sn = sniff(f.read(4096))

    if sn.kind == "image":
        return fail(sn.fmt, FileState.UNSUPPORTED, "image_input",
                    "image-based inputs (scans, screenshots, medical images) are not accepted")
    if sn.kind == "xml":
        if not sn.is_ecg_xml:
            return fail("xml", FileState.UNSUPPORTED, "not_ecg_xml", "XML content does not look like an ECG recording")
        return fail("xml", FileState.UNSUPPORTED, "reader_not_implemented",
                    "ECG XML identified, but its waveform reader is not implemented yet")
    if sn.kind == "wfdb_header":
        return fail("wfdb-header", FileState.INCOMPLETE, "wfdb_signal_file_missing",
                    "this is a WFDB header; the signal samples live in a separate file that was not supplied")
    try:
        res = read_edf(path) if sn.kind == "edf" else read_text_signal(path)
    except CorruptFileError as e:
        return fail(sn.fmt or "text-delimited", FileState.CORRUPTED, e.code, e.detail)
    except NotSignalError:
        if ext in SIGNAL_EXTS:
            return fail(None, FileState.CORRUPTED, "content_unrecognised",
                        f"declared as {ext} but the content matches no supported signal format")
        return fail(None, FileState.UNSUPPORTED, "unrecognised_content", "content matches no supported signal format")

    summary, q_issues = build_summary(res.channels)
    issues = [*res.issues, *q_issues]
    modality = infer_modality(summary.channel_labels)
    expected = DOMAIN_MODALITY[domain]
    if modality == "unknown":
        match = "ambiguous"
        issues.append(Issue(code="modality_unconfirmed", detail="channel labels do not reveal the signal type; analysis uses the selected domain", severity="info"))
    elif modality == expected:
        match = "ok"
    else:
        match = "wrong_domain"
        issues.append(Issue(code="wrong_domain", detail=f"content looks like {modality.upper()}, but {domain} analysis was selected", severity="error"))
    suff = assess(domain, res.channels)

    if match == "wrong_domain":
        state = FileState.UNSUPPORTED
    elif not any(c.supported for c in suff):
        state = FileState.INSUFFICIENT
    elif res.truncated:
        state = FileState.INCOMPLETE
    else:
        state = FileState.VALID
    return build(res.fmt, state, issues, modality, match, summary, suff, res.channels)
