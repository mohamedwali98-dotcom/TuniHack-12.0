import io
import tarfile
import zipfile

import pytest

from defendet.supply.release import ReleaseTooLarge, read_release, role_of


def _tar(path, members: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_sdist_top_directory_is_stripped(tmp_path):
    p = tmp_path / "pkg-1.0.tar.gz"
    _tar(p, {"pkg-1.0/setup.py": b"x", "pkg-1.0/tests/data/a.bin": b"\x00\x01"})
    assert read_release(p) == {"setup.py": b"x", "tests/data/a.bin": b"\x00\x01"}


def test_wheel_paths_are_kept(tmp_path):
    p = tmp_path / "pkg-1.0-py3-none-any.whl"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("pkg/__init__.py", "x = 1")
        z.writestr("pkg-1.0.dist-info/METADATA", "Name: pkg")
    assert set(read_release(p)) == {"pkg/__init__.py", "pkg-1.0.dist-info/METADATA"}


def test_directory_uses_posix_paths_and_skips_git(tmp_path):
    (tmp_path / "tests" / "data").mkdir(parents=True)
    (tmp_path / "tests" / "data" / "a.txt").write_bytes(b"hi")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_bytes(b"ref")
    assert read_release(tmp_path) == {"tests/data/a.txt": b"hi"}


def test_symlink_and_directory_members_are_skipped(tmp_path):
    p = tmp_path / "pkg-1.0.tar.gz"
    with tarfile.open(p, "w:gz") as tar:
        link = tarfile.TarInfo("pkg-1.0/evil")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tar.addfile(link)
        d = tarfile.TarInfo("pkg-1.0/tests")
        d.type = tarfile.DIRTYPE
        tar.addfile(d)
        info = tarfile.TarInfo("pkg-1.0/setup.py")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    assert read_release(p) == {"setup.py": b"x"}


def test_release_over_the_size_cap_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr("defendet.supply.release.MAX_TOTAL_BYTES", 10)
    p = tmp_path / "pkg-1.0.tar.gz"
    _tar(p, {"pkg-1.0/big.bin": b"0" * 11})
    with pytest.raises(ReleaseTooLarge):
        read_release(p)


@pytest.mark.parametrize(
    ("path", "role"),
    [
        ("tests/data/vocab.bin", "test"),
        ("tests/test_core.py", "test"),
        ("pkg/testdata/sample.json", "test"),
        ("pkg/tests/fixtures/x.gz", "test"),
        ("test_api.py", "test"),
        ("pkg/core_test.py", "test"),
        ("conftest.py", "test"),
        ("setup.py", "install"),
        ("setup.cfg", "install"),
        ("pyproject.toml", "install"),
        ("pkg-hooks.pth", "install"),
        ("pkg/__init__.py", "code"),
        ("pkg/contest.py", "code"),
        ("pkg/data/merges.txt", "other"),
        ("README.md", "other"),
    ],
)
def test_role_of(path, role):
    assert role_of(path) == role
