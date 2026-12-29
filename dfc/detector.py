"""Bounded file sampling and content detection."""
from collections import Counter
import math
import mimetypes
from pathlib import Path

MAGIC = {
    b"\x1f\x8b": "gzip", b"BZh": "bz2", b"\xfd7zXZ\x00": "xz",
    b"\x28\xb5\x2f\xfd": "zstd", b"\xff\xd8\xff": "jpeg",
    b"\x89PNG\r\n\x1a\n": "png", b"PK\x03\x04": "zip",
    b"%PDF-": "pdf", b"\x1aE\xdf\xa3": "webm",
    b"GIF87a": "gif", b"GIF89a": "gif", b"ID3": "mp3",
}

def detect(path):
    p = Path(path)
    with p.open("rb") as f:
        data = f.read(256 * 1024)
    kind = next((name for magic, name in MAGIC.items() if data.startswith(magic)), None)
    if not kind and data[4:8] == b"ftyp":
        kind = "mp4"
    if not kind and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        kind = "webp"
    mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    n = len(data)
    counts = Counter(data)
    entropy = -sum((v/n)*math.log2(v/n) for v in counts.values()) if n else 0.0
    text_ratio = sum(32 <= b <= 126 or b in (9, 10, 13) or b >= 128 for b in data) / n if n else 1.0
    return {"magic": kind, "mime": mime, "entropy": entropy, "text_ratio": text_ratio,
            "newlines": data.count(b"\n"), "crlf": data.count(b"\r\n"),
            "commas": data.count(b","), "tabs": data.count(b"\t"), "sample_bytes": n}
