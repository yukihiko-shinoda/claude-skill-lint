"""Tests for csklint.cli."""

from __future__ import annotations

__author__ = "Yukihiko Shinoda"
__copyright__ = "Copyright (c) 2026 Yukihiko Shinoda"
__license__ = "MIT"

import subprocess  # nosec B404 # subprocess intentionally runs the csklint console script end-to-end
from typing import TYPE_CHECKING

import pytest
from click.testing import CliRunner

from csklint.cli import csklint

if TYPE_CHECKING:
    from pathlib import Path

    from tests.conftest import FakeSkillValidatorRelease


class TestRun:
    """Test ``csklint run`` end-to-end with the real skill-validator and markdownlint-cli2 binaries."""

    @pytest.mark.slow
    def test_bundled_suite_passes_against_fixture_skills(
        self,
        csklint_command: str,
        fixture_skills_dir: Path,
    ) -> None:
        """Assert ``csklint run`` exits 0 for the fixture skills directory using the real tools.

        Requires skill-validator and markdownlint-cli2 on PATH, installed by running ``csklint install`` manually for
        local development; CI installs them via the reusable test workflow's post-sync-command-linux hook before the
        test step runs.
        """
        # Reason: The executable path is resolved via shutil.which in the csklint_command fixture and the
        # arguments are a hardcoded literal plus a repository-controlled path; shell=False prevents injection.
        result = subprocess.run(  # noqa: S603  # nosec B603
            [csklint_command, "run", str(fixture_skills_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, (
            f"csklint run failed (exit {result.returncode}):\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )

    @pytest.mark.slow
    def test_bundled_suite_failure_exits_nonzero_against_invalid_fixture_skills(
        self,
        csklint_command: str,
        invalid_fixture_skills_dir: Path,
    ) -> None:
        """Assert ``csklint run`` exits 1 (pytest tests-failed) for a skills directory failing validation.

        Guards against Click's standalone mode discarding the ``run`` callback's return value: the command must
        propagate pytest's exit code via ``sys.exit`` so CI steps relying on the exit code detect failures. The fixture
        skill fails the frontmatter schema check (``effort: extreme`` is not a valid enum value) and the skill-
        validator structure check (missing ``name`` and ``description``) while passing markdownlint.
        """
        # Reason: The executable path is resolved via shutil.which in the csklint_command fixture and the
        # arguments are a hardcoded literal plus a repository-controlled path; shell=False prevents injection.
        result = subprocess.run(  # noqa: S603  # nosec B603
            [csklint_command, "run", str(invalid_fixture_skills_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 1, (
            f"expected exit 1 (tests failed), got {result.returncode}:\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


class TestInstall:
    """Test ``csklint install`` (network, package managers, and install path faked)."""

    @pytest.mark.parametrize(
        ("options", "expected_version"),
        [([], "9.8.7"), (["--skill-validator-version", "1.5.6"], "1.5.6")],
    )
    def test_skill_validator_version(
        self,
        options: list[str],
        expected_version: str,
        fake_release: FakeSkillValidatorRelease,
        installable_system: Path,
    ) -> None:
        """Install the latest skill-validator by default, and the specified version when the option is given."""
        result = CliRunner().invoke(csklint, ["install", *options])
        assert result.exit_code == 0, result.output
        assert f"Installing skill-validator {expected_version} " in result.output
        assert f"/download/v{expected_version}/" in fake_release.requested_urls[-1]
        assert installable_system.read_bytes() == fake_release.binary_content
