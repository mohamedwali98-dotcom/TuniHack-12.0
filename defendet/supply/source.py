"""Check P1, source match: what ships must match the source the bank reviewed (its git tag).

Every release file must exist in the reviewed tag with the same bytes; files the build generates
(PKG-INFO, *.egg-info/, *.dist-info/) are not compared. A wheel's `pkg/...` also matches the tag's
`src/pkg/...`. An empty tag means no reviewed source matches the release.

Known build rewrites are normalised precisely; anything else that differs is still held:
- line endings: a text file (UTF-8, no NUL byte) is compared with CRLF read as LF (an sdist built from a
  Windows checkout). A lone CR is still a difference.
- setup.cfg is compared as setuptools reads it (sections, keys, values), without the [egg_info] section
  (tag_build / tag_date only) that its sdist writes, creating the file if the tag has none.
- pyproject.toml is compared as TOML data (a backend such as pdm re-serialises it), and may differ only in
  [project] version: set to the released version (PKG-INFO), either written out of `dynamic` by the build
  or replacing the tag's own version string. Any other key, dependency or entry point is still compared.
- a .py file may differ from the tag only on lines of a module-level `__version__ = "<version>"` that the
  release pipeline stamped with the released version; the rest must parse to the same code.
- `_version.py` (hatch-vcs / setuptools-scm) is accepted when it differs from the tag or is absent from it
  only if it holds nothing but version assignments (constants, type names under `if TYPE_CHECKING`).
Static only: bytes are compared in memory, Python is parsed, never run.
"""

from __future__ import annotations

import ast
import configparser
import difflib
import re
import tomllib
from email.parser import BytesHeaderParser
from pathlib import PurePosixPath

from defendet.supply.checks import Finding

SOURCE = "PACKAGE_NOT_FROM_SOURCE"
GENERATED_NAMES = {"PKG-INFO"}
GENERATED_DIRS = (".egg-info", ".dist-info")
VERSION_FILE = "_version.py"  # written by hatch-vcs / setuptools-scm; accepted only if it is just assignments
BUILD_KEYS = {"tag_build", "tag_date"}  # what setuptools' sdist writes under [egg_info]
# PEP 440 version (public part, optional local part), as a release pipeline stamps it.
VERSION = re.compile(r"^v?\d+(\.\d+)*((a|b|rc)\d+)?(\.post\d+)?(\.dev\d+)?(\+[a-z0-9]+(\.[a-z0-9]+)*)?$", re.I)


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


def _lf(data: bytes) -> bytes:
    """A text file with CRLF line ends read as LF; binary files (NUL byte, not UTF-8) unchanged."""
    if b"\r\n" not in data or b"\0" in data:
        return data
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return data.replace(b"\r\n", b"\n")


def released_version(release: dict[str, bytes]) -> str | None:
    """The version the release declares (sdist PKG-INFO, or a wheel's top-level *.dist-info/METADATA)."""
    meta = release.get("PKG-INFO")
    if meta is None:
        meta = next((d for p, d in sorted(release.items())
                     if PurePosixPath(p).parent.name.endswith(".dist-info") and p.count("/") == 1
                     and p.endswith("/METADATA")), None)
    if meta is None:
        return None
    version = (BytesHeaderParser().parsebytes(meta).get("Version") or "").strip()
    return version if VERSION.match(version) else None


def _pyproject(data: bytes) -> dict | None:
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None


def _without_version(doc: dict) -> dict:
    project = {k: v for k, v in doc["project"].items() if k not in ("version", "dynamic")}
    dynamic = sorted(set(doc["project"].get("dynamic", [])) - {"version"})
    return {**doc, "project": {**project, **({"dynamic": dynamic} if dynamic else {})}}


def _pyproject_same(released: bytes, tagged: bytes, version: str | None) -> bool:
    """Same TOML data, except [project] version set to the released version by the build."""
    rel, tag = _pyproject(released), _pyproject(tagged)
    if rel is None or tag is None:
        return False
    if rel == tag:
        return True
    rp, tp = rel.get("project"), tag.get("project")
    if version is None or not isinstance(rp, dict) or not isinstance(tp, dict) or rp.get("version") != version:
        return False
    tag_dynamic = tp.get("dynamic", [])
    if not isinstance(tag_dynamic, list) or not isinstance(rp.get("dynamic", []), list):
        return False
    if "version" in tag_dynamic:  # the build wrote the dynamic version out
        if "version" in tp or "version" in rp.get("dynamic", []):
            return False
    elif not (isinstance(tp.get("version"), str) and VERSION.match(tp["version"])):
        return False
    return _without_version(rel) == _without_version(tag)


def _stamps(tree: ast.Module) -> list[ast.Assign]:
    """Module-level `__version__ = "<version>"` assignments (also `__version__ = version = "..."`)."""
    return [s for s in tree.body if isinstance(s, ast.Assign)
            and all(isinstance(t, ast.Name) for t in s.targets) and "__version__" in {t.id for t in s.targets}
            and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str) and VERSION.match(s.value.value)]


def _version_stamped(released: bytes, tagged: bytes, version: str | None) -> bool:
    """The tag's .py file with only its `__version__` string replaced by the released version."""
    if version is None:
        return False
    try:
        rel, tag = ast.parse(released), ast.parse(tagged)
    except (SyntaxError, ValueError):
        return False
    rel_stamps, tag_stamps = _stamps(rel), _stamps(tag)
    if not rel_stamps or len(rel_stamps) != len(tag_stamps) or any(s.value.value != version for s in rel_stamps):
        return False
    stamped = {n for s in rel_stamps for n in range(s.lineno, (s.end_lineno or s.lineno) + 1)}
    tag_stamped = {n for s in tag_stamps for n in range(s.lineno, (s.end_lineno or s.lineno) + 1)}
    rel_lines, tag_lines = released.splitlines(), tagged.splitlines()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, tag_lines, rel_lines, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op != "replace" or i2 - i1 != j2 - j1 or not set(range(i1 + 1, i2 + 1)) <= tag_stamped \
                or not set(range(j1 + 1, j2 + 1)) <= stamped:
            return False
    for s in (*rel_stamps, *tag_stamps):
        s.value = ast.Constant("")
    return ast.dump(rel) == ast.dump(tag)


def _type_expr(node: ast.expr) -> bool:
    if isinstance(node, (ast.Name, ast.Constant)):
        return True
    if isinstance(node, ast.Subscript):
        return _type_expr(node.value) and _type_expr(node.slice)
    if isinstance(node, ast.Tuple):
        return all(_type_expr(e) for e in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _type_expr(node.left) and _type_expr(node.right)
    return False


def _value(node: ast.expr) -> bool:
    try:
        ast.literal_eval(node)
        return True
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return _type_expr(node)


def _version_stmt(s: ast.stmt, type_checking: bool = False) -> bool:
    if isinstance(s, ast.Expr):
        return isinstance(s.value, ast.Constant) and isinstance(s.value.value, str)
    if isinstance(s, ast.Assign):
        return all(isinstance(t, ast.Name) for t in s.targets) and _value(s.value)
    if isinstance(s, ast.AnnAssign):
        return isinstance(s.target, ast.Name) and _type_expr(s.annotation) and (s.value is None or _value(s.value))
    if isinstance(s, ast.ImportFrom):
        return s.level == 0 and (s.module == "__future__" or (type_checking and s.module == "typing"))
    if isinstance(s, ast.If):
        return (isinstance(s.test, ast.Name) and s.test.id == "TYPE_CHECKING"
                and all(_version_stmt(b, True) for b in s.body) and all(_version_stmt(b) for b in s.orelse))
    return False


def version_assignments_only(data: bytes) -> bool:
    """A generated version file: constants and type names only, no call, import or definition."""
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        return False
    return all(_version_stmt(s) for s in tree.body)


def _same(path: str, released: bytes, tagged: bytes, version: str | None) -> bool:
    released, tagged = _lf(released), _lf(tagged)
    if released == tagged:
        return True
    if path == "setup.cfg":
        return _setup_cfg(released) == _setup_cfg(tagged)
    if path == "pyproject.toml":
        return _pyproject_same(released, tagged, version)
    if path.endswith(".py"):
        return _version_stamped(released, tagged, version) or (
            PurePosixPath(path).name == VERSION_FILE and version_assignments_only(released))
    return False


def _generated(path: str) -> bool:
    p = PurePosixPath(path)
    return p.name in GENERATED_NAMES or any(part.endswith(GENERATED_DIRS) for part in p.parts[:-1])


def source_findings(release: dict[str, bytes], tag: dict[str, bytes]) -> list[Finding]:
    if not tag:
        return [Finding(id=SOURCE, hold=True, file="(release)",
                        message="No reviewed source tag matches this release, so nothing in it was reviewed.")]
    version = released_version(release)
    out = []
    for path, data in sorted(release.items()):
        if _generated(path):
            continue
        reviewed = tag.get(path, tag.get(f"src/{path}"))
        if reviewed is None and path == "setup.cfg" and _setup_cfg(_lf(data)) == _setup_cfg(b""):
            continue
        if reviewed is None and PurePosixPath(path).name == VERSION_FILE and version_assignments_only(data):
            continue
        if reviewed is None:
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file is not in the reviewed source tag."))
        elif not _same(path, data, reviewed, version):
            out.append(Finding(id=SOURCE, hold=True, file=path,
                               message="This file differs from the same file in the reviewed source tag."))
    return out
