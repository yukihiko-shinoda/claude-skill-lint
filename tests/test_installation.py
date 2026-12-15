"""Tests for `csklint.installation` module."""

from __future__ import annotations

__author__ = "Yukihiko Shinoda"
__copyright__ = "Copyright (c) 2026 Yukihiko Shinoda"
__license__ = "MIT"

from typing import TYPE_CHECKING

import click
import pytest

from csklint.installation import Installer
from csklint.installation import NodeInstaller
from csklint.installation import SkillValidatorInstaller

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture

    from tests.conftest import FakeSkillValidatorRelease


class TestInstaller:
    """Tests for the Installer class."""

    def test_check_os_supported_macos(self, mocker: MockerFixture) -> None:
        mocker.patch("csklint.installation.platform.system", return_value="Darwin")
        assert Installer().check_os_supported() is True

    def test_check_os_supported_debian(self, tmp_path: Path) -> None:
        os_release = tmp_path / "os-release"
        os_release.write_text('ID=debian\nVERSION_ID="12"\n')
        assert Installer(os_release).check_os_supported() is True

    def test_check_os_supported_ubuntu(self, tmp_path: Path) -> None:
        os_release = tmp_path / "os-release"
        os_release.write_text('ID=ubuntu\nVERSION_ID="24.04"\n')
        assert Installer(os_release).check_os_supported() is True

    def test_check_os_supported_unsupported_linux(self, tmp_path: Path) -> None:
        os_release = tmp_path / "os-release"
        os_release.write_text("ID=arch\n")
        assert Installer(os_release).check_os_supported() is False

    def test_check_os_supported_missing_os_release(self, tmp_path: Path) -> None:
        assert Installer(tmp_path / "nonexistent").check_os_supported() is False

    def test_check_os_supported_unsupported_system(self, mocker: MockerFixture, tmp_path: Path) -> None:
        mocker.patch("csklint.installation.platform.system", return_value="Windows")
        assert Installer(tmp_path / "nonexistent").check_os_supported() is False


class TestNodeInstaller:
    """Tests for the NodeInstaller class."""

    def test_ensure_npm_present_does_nothing(self, mocker: MockerFixture) -> None:
        """Do not attempt any install when npm is already on PATH."""
        mocker.patch("csklint.installation.shutil.which", return_value="/usr/bin/npm")
        run_mock = mocker.patch("csklint.installation.subprocess.run")
        NodeInstaller().ensure_npm()
        run_mock.assert_not_called()

    def test_ensure_npm_installs_nodejs_on_debian(self, mocker: MockerFixture) -> None:
        """Run `apt-get update` then `apt-get install -y nodejs npm` when npm is missing on a non-Darwin OS."""
        mocker.patch("csklint.installation.shutil.which", return_value=None)
        mocker.patch("csklint.installation.platform.system", return_value="Linux")
        run_mock = mocker.patch(
            "csklint.installation.subprocess.run",
            return_value=mocker.Mock(returncode=0),
        )
        NodeInstaller().ensure_npm()
        assert run_mock.call_args_list == [
            mocker.call(["apt-get", "update"], check=False),
            mocker.call(["apt-get", "install", "-y", "nodejs", "npm"], check=False),
        ]

    def test_ensure_npm_installs_nodejs_on_macos(self, mocker: MockerFixture) -> None:
        """Run `brew install node` when npm is missing and brew is on PATH on macOS."""
        mocker.patch(
            "csklint.installation.shutil.which",
            side_effect=lambda name: None if name == "npm" else "/opt/homebrew/bin/brew",
        )
        mocker.patch("csklint.installation.platform.system", return_value="Darwin")
        run_mock = mocker.patch(
            "csklint.installation.subprocess.run",
            return_value=mocker.Mock(returncode=0),
        )
        NodeInstaller().ensure_npm()
        run_mock.assert_called_once_with(["brew", "install", "node"], check=False)

    def test_ensure_npm_macos_without_brew_raises(self, mocker: MockerFixture) -> None:
        """Raise ClickException guiding the user to install Homebrew when brew is absent on macOS."""
        mocker.patch("csklint.installation.shutil.which", return_value=None)
        mocker.patch("csklint.installation.platform.system", return_value="Darwin")
        with pytest.raises(click.ClickException, match="Homebrew"):
            NodeInstaller().ensure_npm()

    def test_ensure_npm_debian_install_failure_raises(self, mocker: MockerFixture) -> None:
        """Raise ClickException when `apt-get install` returns a non-zero exit code after a successful update."""
        mocker.patch("csklint.installation.shutil.which", return_value=None)
        mocker.patch("csklint.installation.platform.system", return_value="Linux")
        mocker.patch(
            "csklint.installation.subprocess.run",
            side_effect=[mocker.Mock(returncode=0), mocker.Mock(returncode=1)],
        )
        with pytest.raises(click.ClickException, match="apt-get install"):
            NodeInstaller().ensure_npm()

    def test_ensure_npm_debian_update_failure_still_installs(
        self,
        mocker: MockerFixture,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Warn but still run `apt-get install` when `apt-get update` returns a non-zero exit code."""
        mocker.patch("csklint.installation.shutil.which", return_value=None)
        mocker.patch("csklint.installation.platform.system", return_value="Linux")
        run_mock = mocker.patch(
            "csklint.installation.subprocess.run",
            side_effect=[mocker.Mock(returncode=1), mocker.Mock(returncode=0)],
        )
        NodeInstaller().ensure_npm()
        assert run_mock.call_args_list == [
            mocker.call(["apt-get", "update"], check=False),
            mocker.call(["apt-get", "install", "-y", "nodejs", "npm"], check=False),
        ]
        assert "warning: `apt-get update` failed" in capsys.readouterr().out

    def test_ensure_npm_macos_install_failure_raises(self, mocker: MockerFixture) -> None:
        """Raise ClickException when `brew install node` returns a non-zero exit code."""
        mocker.patch(
            "csklint.installation.shutil.which",
            side_effect=lambda name: None if name == "npm" else "/opt/homebrew/bin/brew",
        )
        mocker.patch("csklint.installation.platform.system", return_value="Darwin")
        mocker.patch(
            "csklint.installation.subprocess.run",
            return_value=mocker.Mock(returncode=1),
        )
        with pytest.raises(click.ClickException, match="brew install node"):
            NodeInstaller().ensure_npm()


class TestSkillValidatorInstaller:
    """Tests for the SkillValidatorInstaller class (network mocked)."""

    def test_install(self, fake_release: FakeSkillValidatorRelease, tmp_path: Path) -> None:
        """Verify binary content and 0o755 permissions after a successful install."""
        install_path = tmp_path / "skill-validator"
        expected_mode = 0o755
        SkillValidatorInstaller(install_path=install_path).install()
        assert install_path.read_bytes() == fake_release.binary_content
        assert (install_path.stat().st_mode & 0o777) == expected_mode

    @pytest.mark.usefixtures("fake_release_bad_checksum")
    def test_install_checksum_mismatch(self, tmp_path: Path) -> None:
        """Raise ClickException when the downloaded tarball does not match the expected checksum."""
        with pytest.raises(click.ClickException, match="checksum verification failed"):
            SkillValidatorInstaller(install_path=tmp_path / "skill-validator").install()

    @pytest.mark.usefixtures("fake_release")
    def test_install_permission_error(self, mocker: MockerFixture, tmp_path: Path) -> None:
        """Raise ClickException with 'Permission denied' when the install path is not writable."""
        mocker.patch("csklint.installation.shutil.copy2", side_effect=PermissionError)
        with pytest.raises(click.ClickException, match="Permission denied"):
            SkillValidatorInstaller(install_path=tmp_path / "skill-validator").install()

    def test_version_defaults_to_latest(self, fake_release: FakeSkillValidatorRelease) -> None:
        assert SkillValidatorInstaller().version == fake_release.LATEST_VERSION

    @pytest.mark.parametrize("version", ["1.5.6", "v1.5.6"])
    def test_version_specified(self, version: str, fake_release: FakeSkillValidatorRelease) -> None:
        """Use the specified version, ignoring a leading ``v``, without looking up the latest one."""
        installer = SkillValidatorInstaller(version)
        assert installer.version == "1.5.6"
        assert installer.base_url.endswith("/releases/download/v1.5.6")
        assert not fake_release.requested_urls

    @pytest.mark.usefixtures("no_latest_release")
    def test_latest_version_not_found(self) -> None:
        with pytest.raises(click.ClickException, match="Could not determine the latest skill-validator version"):
            SkillValidatorInstaller()

    @pytest.mark.usefixtures("missing_release")
    def test_install_missing_version(self, tmp_path: Path) -> None:
        with pytest.raises(click.ClickException, match=r"Failed to fetch .*/v0\.0\.0/.*404"):
            SkillValidatorInstaller("0.0.0", tmp_path / "skill-validator").install()
