"""Fingerprint of an entry folder. Publish the fingerprint first and the folder once both sides have published theirs.

  python seal.py entries/my_trader             print the SHA-256 fingerprint
  python seal.py entries/my_trader FINGERPRINT check a revealed folder against it
"""
import hashlib
import sys
from pathlib import Path


def fingerprint(folder: str) -> str:
    root = Path(folder); h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        b = f.read_bytes(); h.update(f"{f.relative_to(root).as_posix()}\0{len(b)}\0".encode()); h.update(b)
    return h.hexdigest()


if __name__ == "__main__":
    x = fingerprint(sys.argv[1]); print(x)
    if len(sys.argv) > 2: print("match" if x == sys.argv[2] else "DIFFERENT"); sys.exit(x != sys.argv[2])
