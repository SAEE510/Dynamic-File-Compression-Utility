"""Create a tar archive on disk and compress it using the streaming API."""
from pathlib import Path
import tarfile
import tempfile
from .core import compress_file, SUFFIX

def compress_folder(folder, dst=None, *, mode="auto", codec=None, workers=1, overwrite=False):
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise ValueError("Source must be a directory")
    selected = codec or "zstd"
    if selected not in SUFFIX:
        raise ValueError("Unknown codec")
    dst = Path(dst).resolve() if dst else folder.parent / (folder.name + ".tar" + SUFFIX[selected])
    if folder == dst or folder in dst.parents:
        raise ValueError("Archive output must be outside the source folder")
    # Keep the temporary tar outside the input tree.
    with tempfile.TemporaryDirectory(dir=folder.parent) as td:
        tarpath = Path(td) / (folder.name + ".tar")
        with tarfile.open(tarpath, "w", dereference=False) as tar:
            tar.add(folder, arcname=folder.name)
        man = compress_file(tarpath, dst, mode, codec=codec or "zstd",
                            workers=workers, overwrite=overwrite)
        man["archive"] = True
        man["source"] = str(folder)
        import json
        manifest = Path(str(dst) + ".dfc.json")
        manifest.write_text(json.dumps(man, indent=2), encoding="utf-8")
        return man
