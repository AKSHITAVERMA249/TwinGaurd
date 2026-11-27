"""Pytest wrapper for scripts/validate_partmap.py against committed model files."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def test_partmap_matches_registry_and_glb() -> None:
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_partmap.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Part-map validation failed:\n{proc.stdout}\n{proc.stderr}"
