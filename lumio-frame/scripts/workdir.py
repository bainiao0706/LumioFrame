"""Short-lived, exclusive scratch directories for local tools."""

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def scratch_directory(parent=None):
    """Keep the parent's Windows ACL so the Codex workspace token can use the copy."""
    if os.name != "nt":
        with tempfile.TemporaryDirectory(prefix="lumioframe-", dir=parent) as tmp:
            yield Path(tmp)
        return

    # CPython's Windows mkdir(0o700) restricts access to the owner and admins.
    # A restricted token can then lose access even to a directory it just made.
    base = Path(parent or tempfile.gettempdir()).resolve(strict=True)
    path = base / (".lumioframe-" + uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve(strict=True) != path or path.parent != base:
            raise RuntimeError(f"Unexpected scratch directory: {path}")
        shutil.rmtree(path)
