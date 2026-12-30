"""Tests for the built distribution."""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_INPUTS = ("pyproject.toml", "README.md", "kardscm")


def _run(*command: str, cwd: Path) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    assert result.returncode == 0, f"{' '.join(command)} failed:\n{result.stderr}"
    return result.stdout


def test_wheel_contains_every_tracked_non_python_file(tmp_path: Path) -> None:
    tracked = _run("git", "ls-files", "-z", "--", *BUILD_INPUTS, cwd=REPO_ROOT)
    files = [name for name in tracked.split("\0") if name]
    data_files = {n for n in files if n.startswith("kardscm/") and not n.endswith(".py")}
    assert data_files, "no tracked data files found under kardscm/"

    # Build from a clean copy: a leftover build/ or *.egg-info in the checkout
    # can put files into the wheel that a fresh install would not get.
    source = tmp_path / "source"
    for name in files:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / name, target)

    dist = tmp_path / "dist"
    _run("uv", "build", "--wheel", "--out-dir", str(dist), cwd=source)
    (wheel,) = dist.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        packaged = set(archive.namelist())

    assert sorted(data_files - packaged) == []
