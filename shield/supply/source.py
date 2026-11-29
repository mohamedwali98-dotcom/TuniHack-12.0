"""Check P1, source match: what ships must match the source the bank reviewed (its git tag).

Every release file must exist in the reviewed tag with the same bytes; files the build generates
(PKG-INFO, *.egg-info/, *.dist-info/, _version.py) are not compared. A wheel's `pkg/...` also
matches the tag's `src/pkg/...`. An empty tag means no reviewed source matches the release.
setup.cfg is compared as setuptools reads it (sections, keys, values), without the [egg_info] section
(tag_build / tag_date only) that its sdist writes, creating the file if the tag has none: the build
re-serialises the file, and any other change to a section, key or value is still held.
Static only: bytes are compared in memory.
"""

from __future__ import annotations

import configparser
from pathlib import PurePosixPath

from shield.supply.checks import Finding

SOURCE = "PACKAGE_NOT_FROM_SOURCE"
GENERATED_NAMES = {"PKG-INFO", "_version.py"}
GENERATED_DIRS = (".egg-info", ".dist-info")
BUILD_KEYS = {"tag_build", "tag_date"}  # what setuptools' sdist writes under [egg_info]


def _setup_cfg(data: bytes) -> object:
    """setup.cfg as setuptools reads it (it re-serialises the file when it builds the sdist), without the
    [egg_info] section the build adds. Unparsable: the raw bytes, so it is compared byte for byte."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(data.decode("utf-8"))
    except (UnicodeDecodeError, configparser.Error):
        return data
    sections = {name: {k: [line.strip() for line in v.strip().splitlines()] for k, v in parser[name].items()}
                for name in parser.sections()}
    if set(sections.get("egg_info", {})) <= BUILD_KEYS:
        sections.pop("egg_info", None)
    return sections


def _generated(path: str) -> bool:
    p = PurePosixPath(path)
    return p.name in GENERATED_NAMES or any(part.endswith(GENERATED_DIRS) for part in p.parts[:-1])


def source_findings(release: dict[str, bytes], tag: dict[str, bytes]) -> list[Finding]:
    if not tag:
        return [Finding(id=SOURCE, hold=True, file="(release)",
                        message="No reviewed source tag matches this release, so nothing in it was reviewed.")]
    out = []
    for path, data in sorted(release.items()):
        if _generated(path):
            continue
        reviewed = tag.get(path, tag.get(f"src/{path}"))
        if path == "setup.cfg" and _setup_cfg(data) == _setup_cfg(reviewed or b""):
            continue
        if reviewed is None:
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file is not in the reviewed source tag."))
        elif reviewed != data:
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file differs from the same file in the reviewed source tag."))
    return out
