"""Shared administrative file transaction helpers (not a power-loss journal)."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def check_paths(paths):
    paths = list(paths)
    for path in paths:
        if path.is_symlink():
            raise ValueError(f"Refusing symbolic link: {path}")
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("Configuration targets must be distinct files")
    existing = [p for p in paths if p.exists()]
    if len({(p.stat().st_dev, p.stat().st_ino) for p in existing}) != len(existing):
        raise ValueError("Configuration targets must not be hard-linked aliases")


def snapshot(path: Path) -> bytes | None:
    if path.is_symlink():
        raise ValueError(f"Refusing symbolic link: {path}")
    return path.read_bytes() if path.exists() else None


def assert_current(originals):
    check_paths(originals)
    for path, original in originals.items():
        if snapshot(path) != original:
            raise ValueError(f"Configuration changed on disk: {path}; reopen the editor")


def restore(path: Path, original: bytes | None) -> None:
    if original is None:
        path.unlink(missing_ok=True)
        return
    fd, name = tempfile.mkstemp(prefix=".kalico-restore-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def restore_touched(touched, originals):
    """Attempt every restore even if one fails."""
    failures = []
    for path in reversed(touched):
        try:
            restore(path, originals[path])
        except OSError:
            failures.append(path)
    return failures
