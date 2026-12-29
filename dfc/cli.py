"""Command-line interface."""
import argparse
import json
import sys
import time
from pathlib import Path
from . import compress_file, decompress_file, verify, train_dict, compress_folder
from .core import SUFFIX

def main(argv=None):
    parser = argparse.ArgumentParser(prog="dfc", description="Adaptive lossless compression")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("compress")
    c.add_argument("path")
    c.add_argument("-o", "--output")
    c.add_argument("--mode", choices=["auto", "fast", "balanced", "max", "archive", "ndjson"], default="auto")
    c.add_argument("--codec", choices=list(SUFFIX))
    c.add_argument("--level", type=int)
    c.add_argument("--chunk-size", type=int)
    c.add_argument("--workers", type=int, default=1)
    c.add_argument("--dictionary")
    c.add_argument("--overwrite", action="store_true")
    d = sub.add_parser("decompress")
    d.add_argument("path")
    d.add_argument("-o", "--output")
    d.add_argument("--codec", choices=list(SUFFIX))
    d.add_argument("--dictionary")
    d.add_argument("--overwrite", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("manifest")
    v.add_argument("--dictionary")
    t = sub.add_parser("train-dict")
    t.add_argument("--glob", default="samples/*.log")
    t.add_argument("--size", type=int, default=112 * 1024)
    t.add_argument("-o", "--output", default="trained.dict")
    args = parser.parse_args(argv)
    try:
        if args.command == "compress":
            start = time.perf_counter()
            if args.mode == "archive" or Path(args.path).is_dir():
                if args.level is not None or args.chunk_size is not None or args.dictionary:
                    parser.error("Archive mode does not accept level, chunk-size or dictionary")
                man = compress_folder(args.path, args.output, codec=args.codec,
                                      workers=args.workers, overwrite=args.overwrite)
            else:
                mode = "balanced" if args.mode == "ndjson" else args.mode
                man = compress_file(args.path, args.output, mode, codec=args.codec,
                                    level=args.level, chunk_size=args.chunk_size,
                                    workers=args.workers, dictionary=args.dictionary,
                                    overwrite=args.overwrite, frame_lines=args.mode == "ndjson")
            elapsed = time.perf_counter() - start
            print(json.dumps({**man, "seconds": round(elapsed, 4),
                              "ratio": round(man["out_bytes"] / max(1, man["orig_bytes"]), 4)}, indent=2))
        elif args.command == "decompress":
            print(decompress_file(args.path, args.output, codec=args.codec,
                                  dictionary=args.dictionary, overwrite=args.overwrite))
        elif args.command == "verify":
            ok = verify(args.manifest, dictionary=args.dictionary)
            print("OK" if ok else "FAIL")
            return 0 if ok else 1
        else:
            print(train_dict(args.glob, args.size, args.output))
        return 0
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"dfc: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
