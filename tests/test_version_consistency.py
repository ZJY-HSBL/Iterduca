import tomllib
from pathlib import Path

from iterduca import __version__
from iterduca.constants import APP_VERSION


def test_application_version_matches_project_metadata():
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as handle:
        version = tomllib.load(handle)["project"]["version"]
    assert APP_VERSION == __version__ == version
