"""Content hashing used for raw-data provenance and duplicate detection."""

from __future__ import annotations

import hashlib


def sha256_hex(content: bytes) -> str:
    """Return the SHA-256 hex digest of `content` (always of the *uncompressed* bytes)."""
    return hashlib.sha256(content).hexdigest()
