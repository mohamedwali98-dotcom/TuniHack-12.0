"""Read a release (sdist, wheel or directory) into memory, and give each file a role.

Static only: nothing is extracted to disk, installed, imported or run.
"""

from __future__ import annotations

import stat
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Literal

Role = Literal["test", "install", "code", "other"]

MAX_TOTAL_BYTES = 200 * 1024 * 1024
TEST_DIRS = {"tests", "test", "testing", "testdata", "test_data", "fixtures"}
INSTALL_NAMES = {"setup.py", "setup.cfg", "pyproject.toml"}


class ReleaseTooLarge(ValueError):
    pass


def read_release(path: Path | str) -> dict[str, bytes]:
    """Return {posix path: bytes}. An sdist's single top-level folder (name-version/) is stripped."""
    path = Path(path)
    if path.is_dir():
        return _read_dir(path)
    if zipfile.is_zipfile(path):
        return _strip_top_dir(_read_zip(path))
    return _strip_top_dir(_read_tar(path))


def role_of(path: str) -> Role:
    p = PurePosixPath(path)
    name = p.name
    if (
        any(part.lower() in TEST_DIRS for part in p.parts[:-1])
        or name == "conftest.py"
        or (name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")))
    ):
        return "test"
    if name in INSTALL_NAMES or name.endswith(".pth"):
        return "install"
    if name.endswith(".py"):
        return "code"
    return "other"


def _check_total(total: int) -> None:
    if total > MAX_TOTAL_BYTES:
        raise ReleaseTooLarge(f"release is larger than {MAX_TOTAL_BYTES} bytes")


def _read_dir(root: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    total = 0
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if ".git" in rel.parts or p.is_symlink() or not p.is_file():
            continue
        total += p.stat().st_size
        _check_total(total)
        out[rel.as_posix()] = p.read_bytes()
    return out


def _read_tar(path: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    total = 0
    with tarfile.open(path, "r:*") as tar:
        for member in tar:
            if not member.isfile():  # skips symlinks, hard links, directories, devices
                continue
            total += member.size
            _check_total(total)
            f = tar.extractfile(member)
            if f is not None:
                out[PurePosixPath(member.name).as_posix()] = f.read()
    return out


def _read_zip(path: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16):
                continue
            total += info.file_size
            _check_total(total)
            out[PurePosixPath(info.filename).as_posix()] = z.read(info)
    return out


def _strip_top_dir(files: dict[str, bytes]) -> dict[str, bytes]:
    tops = {PurePosixPath(name).parts[0] for name in files}
    if len(tops) != 1 or any(len(PurePosixPath(name).parts) < 2 for name in files):
        return files
    return {PurePosixPath(*PurePosixPath(name).parts[1:]).as_posix(): data for name, data in files.items()}
