"""Train a zstd dictionary from bounded, reproducible corpus samples."""
from pathlib import Path
import glob
import random
from .core import _zstd

def train_dict(pattern="samples/*.log", size=112 * 1024, output="trained.dict"):
    if size < 256:
        raise ValueError("Dictionary size must be at least 256 bytes")
    paths = sorted(p for p in map(Path, glob.glob(str(pattern), recursive=True)) if p.is_file())
    if not paths:
        raise ValueError("No sample files matched")
    rng = random.Random(42)
    samples = []
    for p in paths:
        length = p.stat().st_size
        if not length:
            continue
        with p.open("rb") as f:
            if length <= 4096:
                samples.append(f.read())
            else:
                for _ in range(min(50, max(1, length // 4096))):
                    f.seek(rng.randrange(length - 4096 + 1))
                    samples.append(f.read(4096))
    if not samples:
        raise ValueError("Sample files are empty")
    dictionary = _zstd().train_dictionary(size, samples)
    target = Path(output)
    with target.open("xb") as f:
        f.write(dictionary.as_bytes())
    return target
