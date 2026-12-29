"""Small reproducible local throughput and ratio benchmark."""
import argparse
import json
from pathlib import Path
import tempfile
import time
from dfc import compress_file

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--megabytes", type=int, default=4)
    args = p.parse_args()
    if args.megabytes < 1:
        p.error("megabytes must be positive")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src = root / "events.log"
        line = b'{"event":"request","status":200,"path":"/example"}\n'
        with src.open("wb") as f:
            for _ in range(args.megabytes * 1024 * 1024 // len(line)):
                f.write(line)
        for codec in ["gzip", "bz2", "lzma", "zstd", "brotli"]:
            start = time.perf_counter()
            try:
                man = compress_file(src, root / codec, codec=codec)
            except RuntimeError as exc:
                print(json.dumps({"codec": codec, "error": str(exc)}))
                continue
            seconds = time.perf_counter() - start
            print(json.dumps({"codec": codec, "ratio": man["out_bytes"] / man["orig_bytes"],
                              "MiB_per_second": man["orig_bytes"] / 1048576 / seconds}))

if __name__ == "__main__":
    main()
