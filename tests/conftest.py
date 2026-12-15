"""Configuration of pytest."""

from __future__ import annotations

__author__ = "Yukihiko Shinoda"
__copyright__ = "Copyright (c) 2026 Yukihiko Shinoda"
__license__ = "MIT"

import hashlib
import io
import shutil
import tarfile
import urllib.error
from email.message import Message
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Self

    from pytest_mock import MockerFixture

collect_ignore = ["setup.py"]


@pytest.fixture
def csklint_command() -> str:
    """Return the absolute path of the ``csklint`` console script, failing the test when it is not on PATH."""
    path = shutil.which("csklint")
    if path is None:
        pytest.fail("csklint console script not found on PATH; run `uv sync` first.")
    return path


@pytest.fixture
def fixture_skills_dir() -> Path:
    """Return the checked-in skills directory used to exercise the bundled suite with the real tools."""
    return Path(__file__).parent / "fixtures" / "skills"


@pytest.fixture
def invalid_fixture_skills_dir() -> Path:
    """Return the checked-in skills directory whose only skill intentionally fails the bundled suite."""
    return Path(__file__).parent / "fixtures" / "invalid-skills"


@pytest.fixture
def write_skill_md(tmp_path: Path) -> Callable[[str, str], Path]:
    """Return a factory writing ``<tmp_path>/<name>/SKILL.md`` with the given text and returning the file path."""

    def _write(name: str, text: str) -> Path:
        skill_dir = tmp_path / name
        skill_dir.mkdir()
        skill_md = skill_dir / "SKILL.md"
        skill_md.write_text(text, encoding="utf-8")
        return skill_md

    return _write


class FakeResponse:
    """Minimal context-manager stand-in for the object returned by ``urllib.request.urlopen``."""

    def __init__(self, payload: bytes, url: str) -> None:
        self._payload = payload
        self._url = url

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload

    def geturl(self) -> str:
        return self._url


class FakeSkillValidatorRelease:
    """Fake GitHub releases serving the same skill-validator tarball and its checksums file for every version."""

    LATEST_VERSION = "9.8.7"

    def __init__(self, binary_content: bytes, digest: str | None = None) -> None:
        """Build the tarball for ``binary_content`` and record ``digest`` (or the real sha256) in the checksums."""
        self.binary_content = binary_content
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            info = tarfile.TarInfo(name="skill-validator")
            info.size = len(binary_content)
            archive.addfile(info, io.BytesIO(binary_content))
        self.tarball_bytes = buffer.getvalue()
        self.requested_urls: list[str] = []
        self.digest = digest if digest is not None else hashlib.sha256(self.tarball_bytes).hexdigest()

    def urlopen(self, url: str) -> FakeResponse:
        """Redirect ``releases/latest`` to the latest tag, and serve the tarball and then its checksums file."""
        self.requested_urls.append(url)
        if url.endswith("/latest"):
            return FakeResponse(b"", url.replace("/latest", f"/tag/v{self.LATEST_VERSION}"))
        if url.endswith(".tar.gz"):
            return FakeResponse(self.tarball_bytes, url)
        tarball_name = self.requested_urls[-2].rsplit("/", 1)[-1]
        return FakeResponse(f"{self.digest}  {tarball_name}\n".encode(), url)


@pytest.fixture
def fake_release(mocker: MockerFixture) -> FakeSkillValidatorRelease:
    """Patch ``urlopen`` in the installation module to serve a fake release with a valid checksum."""
    release = FakeSkillValidatorRelease(b"fake-skill-validator-binary")
    mocker.patch("csklint.installation.urllib.request.urlopen", side_effect=release.urlopen)
    return release


@pytest.fixture
def fake_release_bad_checksum(mocker: MockerFixture) -> FakeSkillValidatorRelease:
    """Patch ``urlopen`` in the installation module to serve a fake release whose checksum never matches."""
    release = FakeSkillValidatorRelease(b"fake-skill-validator-binary", digest="0" * 64)
    mocker.patch("csklint.installation.urllib.request.urlopen", side_effect=release.urlopen)
    return release


@pytest.fixture
def missing_release(mocker: MockerFixture) -> None:
    """Patch ``urlopen`` in the installation module to respond 404 to every request."""
    error = urllib.error.HTTPError("https://github.com", 404, "Not Found", Message(), None)
    mocker.patch("csklint.installation.urllib.request.urlopen", side_effect=error)


@pytest.fixture
def no_latest_release(mocker: MockerFixture) -> None:
    """Patch ``urlopen`` in the installation module to land on the releases page instead of a release tag."""
    response = FakeResponse(b"", "https://github.com/agent-ecosystem/skill-validator/releases")
    mocker.patch("csklint.installation.urllib.request.urlopen", return_value=response)


@pytest.fixture
def installable_system(mocker: MockerFixture, tmp_path: Path) -> Path:
    """Fake a macOS machine with npm, and return the path that skill-validator is installed to."""
    install_path = tmp_path / "skill-validator"
    mocker.patch("csklint.installation.platform.system", return_value="Darwin")
    mocker.patch("csklint.installation.shutil.which", return_value="/usr/bin/npm")
    mocker.patch("csklint.installation.subprocess.run", return_value=mocker.Mock(returncode=0))
    mocker.patch("csklint.installation._SKILL_VALIDATOR_INSTALL_PATH", install_path)
    return install_path
