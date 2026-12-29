# Dynamic File Compression Utility

DFC is a cross-platform Python 3.10+ lossless compressor with a CLI and Python API. It samples file content, chooses a codec and level, streams data to disk and writes a SHA-256 manifest alongside the compressed payload.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\dfc --help
```

On macOS or Linux, use `.venv/bin/python` and `.venv/bin/dfc`. You can also run `python -m dfc` after installation.

## CLI

```text
dfc compress report.csv
dfc compress video.mp4 --mode fast --codec gzip
dfc compress events.ndjson --mode ndjson --workers 4 --chunk-size 4194304
dfc compress ./logs --mode archive -o logs.tar.zst
dfc verify report.csv.zst.dfc.json
dfc decompress report.csv.zst -o restored.csv
dfc train-dict --glob "samples/*.log" --size 8192 -o logs.dict
dfc compress report.csv --codec zstd --dictionary logs.dict -o report-with-dict.zst
dfc verify report-with-dict.zst.dfc.json --dictionary logs.dict
dfc decompress report-with-dict.zst --dictionary logs.dict -o restored.csv
```

Output files are never overwritten unless `--overwrite` is supplied. The default output suffix follows the selected codec. Folder compression creates a tar archive, using temporary disk space for the tar. Decompressing an archive produces a tar file. Inspect it before extracting with your archive utility.

## Modes and trade-offs

| Mode | Behavior |
| --- | --- |
| auto | Stores recognized compressed media and formats as a copy. Uses sample entropy, MIME and line statistics to choose among zstd, brotli and bzip2. |
| fast | zstd level 3 for throughput |
| balanced | zstd level 6 |
| max | xz/LZMA level 7 for higher CPU and memory use |
| ndjson | Balanced zstd with independent frames grouped at line boundaries where possible |
| archive | Tar a directory and compress it with zstd by default |

Use `--codec` and `--level` to override selection. Available codecs are `store`, `gzip`, `bz2`, `lzma`, `zstd` and `brotli`. Parallel compression uses independent zstd frames with bounded batches and preserves order. More workers and smaller chunks can reduce compression ratio. Lines exceeding the chunk size may span frames. Dictionary training requires enough representative samples for zstd to train successfully. Keep the dictionary with the compressed data.

## Python API

```python
from dfc import compress_file, decompress_file, verify, compress_folder, train_dict

manifest = compress_file("report.csv", mode="balanced", codec="zstd", workers=4)
assert verify(manifest["output"] + ".dfc.json")
decompress_file(manifest["output"], "restored.csv")
```

`compress_file` accepts `dst`, `mode`, `codec`, `level`, `chunk_size`, `workers`, `dictionary`, `frame_lines` and `overwrite`. Use `compress_folder` for directories. For a custom output extension, pass `codec` to `decompress_file`. Pass the same dictionary to decompression and verification when one was used.

The JSON manifest records codec, level, sizes, source and output paths, SHA-256 of the original bytes and dictionary identity when applicable. Verification streams the decoded output and compares its size and digest. For archives, the digest covers the tar bytes. The manifest records absolute output paths, so update the `output` field if moving the payload.

## Development

```text
python -m pytest -q
python benchmarks/benchmark.py --megabytes 4
```

Benchmarks report compressed/original size and end-to-end MiB/s, including sampling, hashing and manifest creation. Results depend on content and hardware. Test with representative files before choosing a mode.

Keep originals until verification succeeds. Inputs should remain unchanged while compression runs. Decompression does not currently enforce an output-size quota, so use trusted inputs or an external resource limit. Cloud streaming, encryption, deduplication and telemetry are possible future extensions.

## Program Output

![DFC compression, verification and codec benchmarks](screenshots/compression-output.png)
