"""Cross-platform content hashing.

The whole point of this module: a baseline file produced by a developer on
Ubuntu and the same file checked on a technician's Windows machine must yield
the *same* SHA256 — even though git / editors silently rewrite line endings
between platforms (LF on Linux, CRLF on Windows).

We solve it in exactly one place, used by both the bundle builder (developer
side) and the health-check engine (technician side), so the two can never
disagree:

  * Text files  -> line endings are normalized to LF before hashing.
                   This is byte-for-byte equivalent to what git's
                   `core.autocrlf` does, so CRLF<->LF differences disappear.
  * Binary files -> hashed raw, byte for byte, with no normalization.

Whether a file is treated as text or binary is an explicit decision recorded
in the manifest (``hash_mode``), never guessed at check time. That keeps the
developer in control and the result deterministic.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

# Hash modes stored in the manifest.
HASH_MODE_TEXT = "text"
HASH_MODE_BINARY = "binary"

# Extensions we default to text (line-ending normalized) when the developer
# adds a file. This is only a default — every entry's hash_mode is editable.
_DEFAULT_TEXT_EXTENSIONS = {
    ".xml", ".json", ".ini", ".txt", ".yaml", ".yml",
    ".cfg", ".conf", ".csv", ".md", ".html", ".htm", ".fcf",
}

_CHUNK = 65536


def default_hash_mode(filename: str) -> str:
    """Best-guess hash mode from a filename. Always overridable by the developer."""
    ext = Path(filename).suffix.lower()
    return HASH_MODE_TEXT if ext in _DEFAULT_TEXT_EXTENSIONS else HASH_MODE_BINARY


def normalize_text_bytes(data: bytes) -> bytes:
    """Normalize line endings to LF. Identical on every OS.

    Only line endings are touched — no trailing-whitespace stripping, no
    encoding changes — so two genuinely different files never collide, but the
    same logical file with CRLF vs LF always matches.
    """
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def hash_bytes(data: bytes, hash_mode: str) -> str:
    """Hash an in-memory buffer using the given mode."""
    if hash_mode == HASH_MODE_TEXT:
        data = normalize_text_bytes(data)
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path, hash_mode: str) -> str:
    """Hash a file on disk.

    Binary mode streams the file in chunks (memory-friendly for large files).
    Text mode reads the whole file because line-ending normalization can span a
    chunk boundary (a lone ``\\r`` at the end of one chunk followed by ``\\n`` at
    the start of the next); config files are small, so reading whole is fine.
    """
    if hash_mode == HASH_MODE_TEXT:
        with open(path, "rb") as f:
            return hash_bytes(f.read(), HASH_MODE_TEXT)

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()
