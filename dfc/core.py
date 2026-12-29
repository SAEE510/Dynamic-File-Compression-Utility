"""Streaming compression, decompression and manifest verification."""
import bz2
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
import gzip
import hashlib
import json
import lzma
import os
from pathlib import Path
import tempfile
from .strategy import choose_strategy

BLOCK = 1024 * 1024
SUFFIX = {"store": ".store", "gzip": ".gz", "bz2": ".bz2", "lzma": ".xz",
          "zstd": ".zst", "brotli": ".br"}

def _zstd():
    try:
        import zstandard
        return zstandard
    except ImportError as exc:
        raise RuntimeError("Install zstandard to use zstd") from exc

def _brotli():
    try:
        import brotli
        return brotli
    except ImportError as exc:
        raise RuntimeError("Install brotli to use brotli") from exc

def _blocks(f, size=BLOCK):
    return iter(lambda: f.read(size), b"")

def _hash_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in _blocks(f):
            h.update(b)
    return h.hexdigest()

def _dictionary(path):
    if not path:
        return None
    return _zstd().ZstdCompressionDict(Path(path).read_bytes())

def _publish(temp, target, overwrite):
    if overwrite:
        os.replace(temp, target)
    elif os.name == "nt":
        # Windows rename fails if the destination already exists.
        os.rename(temp, target)
    else:
        # Linking a completed temporary file provides exclusive publication.
        os.link(temp, target)
        os.unlink(temp)

def _temporary(target):
    fd, name = tempfile.mkstemp(prefix=".dfc-", dir=target.parent)
    os.close(fd)
    return Path(name)

def _same(a, b):
    return Path(a).resolve() == Path(b).resolve() or (
        Path(a).exists() and Path(b).exists() and os.path.samefile(a, b))

def _line_blocks(f, size):
    buf = bytearray()
    while True:
        line = f.readline(size - len(buf))
        if not line:
            if buf:
                yield bytes(buf)
            return
        buf.extend(line)
        if len(buf) == size or line.endswith(b"\n") and len(buf) >= size // 2:
            yield bytes(buf)
            buf.clear()

def _write_stream(src, target, codec, level, chunk, workers, dictionary, frame_lines):
    with open(src, "rb") as fi, open(target, "wb") as fo:
        if codec == "store":
            for b in _blocks(fi, chunk):
                fo.write(b)
        elif codec == "zstd":
            z = _zstd()
            if workers > 1 or frame_lines:
                def encode(b):
                    return z.ZstdCompressor(level=level, dict_data=dictionary).compress(b)
                # Keep at most workers chunks in flight, preserving input order.
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    chunks = _line_blocks(fi, chunk) if frame_lines else _blocks(fi, chunk)
                    while True:
                        batch = list(islice(chunks, workers))
                        if not batch:
                            break
                        for frame in pool.map(encode, batch):
                            fo.write(frame)
                    if fo.tell() == 0:
                        fo.write(encode(b""))
            else:
                with z.ZstdCompressor(level=level, dict_data=dictionary).stream_writer(fo, closefd=False) as out:
                    for b in _blocks(fi, chunk):
                        out.write(b)
        elif codec in {"gzip", "bz2", "lzma"}:
            if codec == "gzip":
                out = gzip.GzipFile(fileobj=fo, mode="wb", compresslevel=level, mtime=0)
            elif codec == "bz2":
                out = bz2.BZ2File(fo, "w", compresslevel=level)
            else:
                out = lzma.LZMAFile(fo, "w", preset=level)
            with out:
                for b in _blocks(fi, chunk):
                    out.write(b)
        elif codec == "brotli":
            enc = _brotli().Compressor(quality=level)
            for b in _blocks(fi, chunk):
                fo.write(enc.process(b))
            fo.write(enc.finish())

def compress_file(src, dst=None, mode="auto", *, codec=None, level=None,
                  chunk_size=None, workers=1, dictionary=None, overwrite=False, frame_lines=False):
    src = Path(src).resolve()
    if not src.is_file():
        raise ValueError("Source must be a regular file")
    plan = choose_strategy(src, mode)
    frame_lines = frame_lines or mode == "ndjson"
    codec = codec or plan.codec
    if codec not in SUFFIX:
        raise ValueError("Unknown codec")
    default_levels = {"store": 0, "gzip": 6, "bz2": 9, "lzma": 6, "zstd": 6, "brotli": 6}
    level = (plan.level if codec == plan.codec else default_levels[codec]) if level is None else level
    bounds = {"store": (0, 0), "gzip": (0, 9), "bz2": (1, 9), "lzma": (0, 9),
              "zstd": (1, 22), "brotli": (0, 11)}
    if not bounds[codec][0] <= level <= bounds[codec][1]:
        raise ValueError("Invalid codec level")
    chunk = chunk_size if chunk_size is not None else plan.chunk
    if chunk < 1 or workers < 1:
        raise ValueError("Chunk size and workers must be positive")
    if workers > 1 and codec != "zstd":
        raise ValueError("Parallel frames require zstd")
    if frame_lines and codec != "zstd":
        raise ValueError("Line framing requires zstd")
    if dictionary and codec != "zstd":
        raise ValueError("Dictionaries require zstd")
    zd = _dictionary(dictionary)
    dst = Path(dst).resolve() if dst else Path(str(src) + SUFFIX[codec])
    manifest = Path(str(dst) + ".dfc.json")
    if _same(src, dst) or _same(src, manifest) or _same(dst, manifest):
        raise ValueError("Source and outputs must be distinct")
    if not overwrite and (dst.exists() or manifest.exists()):
        raise FileExistsError("Output or manifest already exists")
    tmp, mt = _temporary(dst), _temporary(manifest)
    try:
        _write_stream(src, tmp, codec, level, chunk, workers, zd, frame_lines)
        man = {"version": 1, "source": str(src), "output": str(dst), "codec": codec,
               "level": level, "chunk": chunk, "workers": workers, "frame_lines": frame_lines,
               "dict_id": zd.dict_id() if zd else None,
               "dict_sha256": _hash_file(dictionary) if dictionary else None,
               "sha256": _hash_file(src), "orig_bytes": src.stat().st_size,
               "out_bytes": tmp.stat().st_size}
        mt.write_text(json.dumps(man, indent=2), encoding="utf-8")
        _publish(tmp, dst, overwrite)
        _publish(mt, manifest, overwrite)
        return man
    finally:
        tmp.unlink(missing_ok=True)
        mt.unlink(missing_ok=True)

def _decoded(src, codec, dictionary=None):
    if codec in {"gzip", "bz2", "lzma"}:
        opener = {"gzip": gzip.open, "bz2": bz2.open, "lzma": lzma.open}[codec]
        with opener(src, "rb") as f:
            yield from _blocks(f)
    elif codec == "store":
        with open(src, "rb") as f:
            yield from _blocks(f)
    elif codec == "zstd":
        z = _zstd()
        with open(src, "rb") as f:
            with z.ZstdDecompressor(dict_data=_dictionary(dictionary)).stream_reader(f, read_across_frames=True) as r:
                yield from _blocks(r)
    elif codec == "brotli":
        dec = _brotli().Decompressor()
        with open(src, "rb") as f:
            for b in _blocks(f, 65536):
                yield dec.process(b)
        if not dec.is_finished():
            raise ValueError("Truncated brotli stream")
    else:
        raise ValueError("Unknown codec")

def _infer(src):
    for codec, suffix in SUFFIX.items():
        if str(src).endswith(suffix):
            return codec, str(src)[:-len(suffix)]
    raise ValueError("Specify codec for an unknown extension")

def decompress_file(src, dst=None, *, codec=None, dictionary=None, overwrite=False):
    src = Path(src).resolve()
    inferred, default = _infer(src) if codec is None or dst is None else (codec, "")
    codec = codec or inferred
    dst = Path(dst).resolve() if dst else Path(default).resolve()
    if _same(src, dst):
        raise ValueError("Source and destination must differ")
    if dst.exists() and not overwrite:
        raise FileExistsError(dst)
    tmp = _temporary(dst)
    try:
        with tmp.open("wb") as f:
            for b in _decoded(src, codec, dictionary):
                f.write(b)
        _publish(tmp, dst, overwrite)
    finally:
        tmp.unlink(missing_ok=True)
    return dst

def verify(manifest_path, *, dictionary=None):
    path = Path(manifest_path)
    man = json.loads(path.read_text(encoding="utf-8"))
    if man.get("version") != 1:
        raise ValueError("Unsupported manifest version")
    if man.get("dict_sha256") and (not dictionary or _hash_file(dictionary) != man["dict_sha256"]):
        raise ValueError("Matching dictionary required")
    h = hashlib.sha256()
    size = 0
    for b in _decoded(man["output"], man["codec"], dictionary):
        h.update(b)
        size += len(b)
    return size == man["orig_bytes"] and h.hexdigest() == man["sha256"]
