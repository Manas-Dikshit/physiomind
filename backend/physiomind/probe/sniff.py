"""Content-based format identification. The filename is never consulted here."""
from __future__ import annotations

import re
from dataclasses import dataclass

_IMAGES = [
    (b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"),
    (b"II*\x00", "tiff"), (b"MM\x00*", "tiff"), (b"%PDF", "pdf"),
]
_WFDB_L1 = re.compile(r"^[\w.\-]+(/\d+)?\s+\d+(\s+[\d./()]+)*$")
_WFDB_L2 = re.compile(r"^[\w.\-]+\.\w+\s+\d+")


@dataclass(frozen=True)
class Sniff:
    kind: str              # image | edf | xml | wfdb_header | other
    fmt: str | None = None
    is_ecg_xml: bool = False


def sniff(head: bytes) -> Sniff:
    for magic, name in _IMAGES:
        if head.startswith(magic):
            return Sniff("image", f"image/{name}")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return Sniff("image", "image/webp")
    if len(head) >= 132 and head[128:132] == b"DICM":
        return Sniff("image", "image/dicom")
    if head[:8] == b"0       " or (head[:1] == b"\xff" and head[1:8] == b"BIOSEMI"):
        return Sniff("edf", "bdf" if head[:1] == b"\xff" else "edf")
    stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if stripped.startswith(b"<?xml") or re.match(rb"<[A-Za-z]", stripped):
        low = head.lower()
        return Sniff("xml", "xml", is_ecg_xml=b"ecg" in low or b"electrocardio" in low)
    try:
        text = head.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        text = head[:-3].decode("utf-8", errors="replace")
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    if len(lines) >= 2 and _WFDB_L1.match(lines[0]) and _WFDB_L2.match(lines[1]):
        return Sniff("wfdb_header", "wfdb-header")
    return Sniff("other")
