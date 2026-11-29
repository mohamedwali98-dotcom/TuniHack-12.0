"""Check P1, source match: what ships must match the source the bank reviewed (its git tag).

Every release file must exist in the reviewed tag with the same bytes; files the build generates
(PKG-INFO, *.egg-info/, *.dist-info/, _version.py) are not compared. A wheel's `pkg/...` also
matches the tag's `src/pkg/...`. An empty tag means no reviewed source matches the release.
Static only: bytes are compared in memory. Known limit: a build that rewrites a reviewed file
(for example setuptools adding [egg_info] to setup.cfg) is held until the admin reviews it.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from shield.supply.checks import Finding

SOURCE = "PACKAGE_NOT_FROM_SOURCE"
GENERATED_NAMES = {"PKG-INFO", "_version.py"}
GENERATED_DIRS = (".egg-info", ".dist-info")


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
        if reviewed is None:
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file is not in the reviewed source tag."))
        elif reviewed != data:
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file differs from the same file in the reviewed source tag."))
    return out
