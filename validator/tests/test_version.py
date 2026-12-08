"""version.py: semver helpers + validator_version() env override."""

from version import parse_semver, validator_version, version_at_least


def test_parse_semver_core():
    assert parse_semver("1.0.0") == (1, 0, 0)
    assert parse_semver("v1.2.3") == (1, 2, 3)
    assert parse_semver("1.0.0-rc1") == (1, 0, 0)
    assert parse_semver("") is None
    assert parse_semver("not-a-version") is None


def test_version_at_least():
    assert version_at_least("1.0.1", "1.0.0") is True
    assert version_at_least("1.0.0", "1.0.1") is False
    assert version_at_least("1.0.1", "1.0.1") is True
    assert version_at_least("", "1.0.0") is False
    assert version_at_least("1.0.0", "") is True  # bad minimum → allow


def test_validator_version_env_override(monkeypatch):
    monkeypatch.delenv("KUBETEE_VALIDATOR_VERSION", raising=False)
    from version import __version__

    assert validator_version() == __version__
    monkeypatch.setenv("KUBETEE_VALIDATOR_VERSION", "v2.3.4")
    assert validator_version() == "2.3.4"


def test_pyproject_version_matches_baked_in_version():
    """pyproject.toml and version.py must name the same release (they drifted to 0.1.0 vs 1.4.6)."""
    import tomllib
    from pathlib import Path

    from version import __version__

    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__


def _repo_root():
    from pathlib import Path

    return Path(__file__).resolve().parents[2]


def test_dockerfile_sdk_pins_match_pyproject():
    """The image installs its own pins: a bump of pyproject.toml alone (as a
    Dependabot uv PR does) must fail here instead of shipping the old SDK."""
    import re
    import tomllib

    root = _repo_root()
    project = tomllib.loads(
        (root / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    wanted = {
        dep.split("==")[0]: dep
        for dep in project["dependencies"]
        if dep.split("==")[0] in ("bittensor", "bittensor-core")
    }
    dockerfile = (root / "validator" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    found = dict(
        (m.group(1), m.group(0))
        for m in re.finditer(
            r"(bittensor(?:-core)?)==[0-9][^\"\s]*", dockerfile
        )
    )
    assert set(wanted) == {"bittensor", "bittensor-core"}
    assert found == wanted


def test_dockerfile_base_image_is_digest_pinned():
    import re

    dockerfile = (_repo_root() / "validator" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    froms = re.findall(r"^FROM\s+(\S+)", dockerfile, re.MULTILINE)
    assert froms, "no FROM line"
    for image in froms:
        assert re.fullmatch(r"[^@\s]+:[^@\s]+@sha256:[0-9a-f]{64}", image)
