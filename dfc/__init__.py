"""Dynamic File Compression Utility public API."""
from .core import compress_file, decompress_file, verify
from .dictionary import train_dict
from .archive import compress_folder

__all__ = ["compress_file", "decompress_file", "verify", "train_dict", "compress_folder"]
