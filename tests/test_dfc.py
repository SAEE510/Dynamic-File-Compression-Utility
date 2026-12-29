import json
import os
import pytest
from dfc import compress_file, decompress_file, verify, compress_folder
from dfc.detector import detect

@pytest.mark.parametrize("codec", ["store", "gzip", "bz2", "lzma", "zstd", "brotli"])
@pytest.mark.parametrize("data", [b"", b"hello world\n" * 2000, bytes(range(256)) * 100])
def test_roundtrip(tmp_path, codec, data):
    if codec == "zstd":
        pytest.importorskip("zstandard")
    if codec == "brotli":
        pytest.importorskip("brotli")
    src = tmp_path / "input"
    src.write_bytes(data)
    out = tmp_path / "compressed"
    man = compress_file(src, out, codec=codec, chunk_size=1024)
    assert verify(str(out) + ".dfc.json")
    restored = tmp_path / "restored"
    decompress_file(out, restored, codec=codec)
    assert restored.read_bytes() == data
    assert man["orig_bytes"] == len(data)

def test_auto_store_and_no_clobber(tmp_path):
    src = tmp_path / "image.png"
    src.write_bytes(b"\x89PNG\r\n\x1a\n" + os.urandom(100))
    assert detect(src)["magic"] == "png"
    man = compress_file(src)
    assert man["codec"] == "store"
    assert verify(man["output"] + ".dfc.json")
    with pytest.raises(FileExistsError):
        compress_file(src)
    with pytest.raises(ValueError):
        compress_file(src, src, overwrite=True)

def test_verify_detects_changed_payload(tmp_path):
    src = tmp_path / "input"
    src.write_bytes(b"abc")
    man = compress_file(src, codec="store")
    from pathlib import Path
    Path(man["output"]).write_bytes(b"abd")
    assert not verify(man["output"] + ".dfc.json")

def test_parallel_and_lines(tmp_path):
    pytest.importorskip("zstandard")
    src = tmp_path / "input.ndjson"
    src.write_bytes(b'{"x": 1}\n' * 10000)
    man = compress_file(src, codec="zstd", workers=3, chunk_size=512, frame_lines=True)
    assert verify(man["output"] + ".dfc.json")
    dst = tmp_path / "restored"
    decompress_file(man["output"], dst)
    assert dst.read_bytes() == src.read_bytes()

def test_archive(tmp_path):
    pytest.importorskip("zstandard")
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "one.txt").write_text("one")
    man = compress_folder(folder)
    assert man["archive"]
    assert verify(man["output"] + ".dfc.json")

def test_dictionary_roundtrip(tmp_path):
    pytest.importorskip("zstandard")
    import random
    from dfc import train_dict
    rng = random.Random(7)
    samples = tmp_path / "samples"
    samples.mkdir()
    for i in range(120):
        (samples / f"{i}.log").write_text(
            "".join(f'{{"event":"request","id":{rng.randrange(1000000)},"status":200}}\n'
                    for _ in range(100)), encoding="utf-8")
    dictionary = train_dict(str(samples / "*.log"), 2048, tmp_path / "trained.dict")
    src = samples / "0.log"
    man = compress_file(src, tmp_path / "out.zst", codec="zstd", dictionary=dictionary)
    with pytest.raises(ValueError, match="dictionary"):
        verify(man["output"] + ".dfc.json")
    assert verify(man["output"] + ".dfc.json", dictionary=dictionary)
    dst = tmp_path / "restored"
    decompress_file(man["output"], dst, dictionary=dictionary)
    assert dst.read_bytes() == src.read_bytes()

def test_cli(tmp_path, capsys):
    from dfc.cli import main
    src = tmp_path / "input"
    src.write_bytes(b"hello")
    assert main(["compress", str(src), "--codec", "gzip"]) == 0
    assert main(["verify", str(src) + ".gz.dfc.json"]) == 0
    assert main(["compress", str(src), "--codec", "gzip"]) == 1
    assert "OK" in capsys.readouterr().out
