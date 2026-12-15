"""Console scripts for csklint."""

__author__ = "Yukihiko Shinoda"
__copyright__ = "Copyright (c) 2026 Yukihiko Shinoda"
__license__ = "MIT"

import sys
from importlib import resources
from pathlib import Path

import click
import pytest

from csklint.installation import LATEST_VERSION
from csklint.installation import Installer

DEFAULT_SKILLS_DIR = Path.home() / ".claude" / "skills"


@click.group()
def csklint() -> None:
    """Lint Claude Code skills and install the tools the linter depends on."""


@csklint.command()
@click.argument(
    "skills_dir",
    required=False,
    default=str(DEFAULT_SKILLS_DIR),
    type=click.Path(),
)
def run(skills_dir: str) -> None:
    """Run the bundled skills-validation tests against SKILLS_DIR (defaults to ~/.claude/skills)."""
    with resources.as_file(resources.files("csklint") / "_tests") as tests_dir:
        sys.exit(int(pytest.main([str(tests_dir), f"--skills-dir={skills_dir}"])))


@csklint.command()
@click.option(
    "--skill-validator-version",
    default=LATEST_VERSION,
    show_default=True,
    help="skill-validator release version to install, e.g. 1.5.6.",
)
def install(skill_validator_version: str) -> None:
    """Install skill-validator (Go binary) and markdownlint-cli2 (npm)."""
    sys.exit(Installer(skill_validator_version=skill_validator_version).install())


if __name__ == "__main__":
    sys.exit(csklint())  # pragma: no cover
