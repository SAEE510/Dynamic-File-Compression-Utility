"""Centralized codec and level selection."""
from dataclasses import dataclass
from .detector import detect

@dataclass(frozen=True)
class Plan:
    codec: str
    level: int
    chunk: int = 4 * 1024 * 1024
    threads: int = 1

def choose_strategy(path, mode="auto"):
    if mode not in {"auto", "fast", "balanced", "max", "ndjson"}:
        raise ValueError("Unknown mode")
    s = detect(path)
    if mode == "auto" and s["magic"] in {"gzip", "bz2", "xz", "zstd", "jpeg", "png", "zip", "mp4", "webm", "gif", "webp", "mp3", "pdf"}:
        return Plan("store", 0)
    if mode == "fast":
        return Plan("zstd", 3)
    if mode == "max":
        return Plan("lzma", 7)
    if mode in {"balanced", "ndjson"}:
        return Plan("zstd", 6)
    if s["mime"] in {"application/json", "application/x-ndjson", "text/csv"} or s["newlines"] > 10 and s["text_ratio"] > .9:
        return Plan("zstd", 10)
    if s["mime"] in {"text/html", "text/css", "application/javascript"}:
        return Plan("brotli", 6)
    if s["mime"].startswith("text/") or s["text_ratio"] > .95 and s["entropy"] < 7.7:
        return Plan("zstd", 8)
    if s["entropy"] < 3 and s["sample_bytes"] > 4096:
        return Plan("bz2", 9)
    return Plan("zstd", 6)
