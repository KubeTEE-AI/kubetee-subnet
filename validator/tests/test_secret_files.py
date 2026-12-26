"""Every secret setting can come from a file instead of the environment."""

import traceback

import pytest

from config import ConfigError, load_config

# setting -> the Config field it fills
SECRETS = {
    "VALIDATOR_HOTKEY_SEED": "hotkey_seed",
    "RANCHER_URL": "rancher_url",
    "RANCHER_BEARER_TOKEN": "rancher_token",
    "TAOSTATS_API_KEY": "taostats_api_key",
    "KUBETEE_HIPPIUS_ACCESS_KEY": "hippius_access_key",
    "KUBETEE_HIPPIUS_SECRET_KEY": "hippius_secret_key",
}
MARKER = "do-not-log-this-value"


@pytest.fixture(autouse=True)
def _all_from_environment(monkeypatch):
    monkeypatch.setenv("SUBNET_NETUID", "90")
    for name in SECRETS:
        monkeypatch.setenv(name, f"env-{name}")
        monkeypatch.delenv(f"{name}_FILE", raising=False)


def _use_file(monkeypatch, name, path):
    monkeypatch.delenv(name)
    monkeypatch.setenv(f"{name}_FILE", str(path))


def _error(monkeypatch, name, path) -> str:
    _use_file(monkeypatch, name, path)
    with pytest.raises(ConfigError) as caught:
        load_config()
    # The whole traceback: a chained decode error shows a byte of the value.
    shown = "".join(traceback.format_exception(caught.value))
    assert MARKER not in shown
    assert "0xff" not in shown
    return str(caught.value)


@pytest.mark.parametrize("name", SECRETS)
def test_secret_is_read_from_its_file(monkeypatch, tmp_path, name):
    path = tmp_path / "leaf"
    path.write_text("from-the-file\n", encoding="utf-8")
    _use_file(monkeypatch, name, path)
    cfg = load_config()
    assert getattr(cfg, SECRETS[name]) == "from-the-file"
    # The other five still come from the environment.
    for other, attribute in SECRETS.items():
        if other != name:
            assert getattr(cfg, attribute) == f"env-{other}"


def test_environment_alone_still_works():
    cfg = load_config()
    for name, attribute in SECRETS.items():
        assert getattr(cfg, attribute) == f"env-{name}"


def test_rancher_url_from_a_file_loses_its_trailing_slash(
    monkeypatch, tmp_path
):
    path = tmp_path / "url"
    path.write_text("https://rancher.example.com/\n", encoding="utf-8")
    _use_file(monkeypatch, "RANCHER_URL", path)
    assert load_config().rancher_url == "https://rancher.example.com"


@pytest.mark.parametrize("name", SECRETS)
def test_missing_file_stops_the_start(monkeypatch, tmp_path, name):
    message = _error(monkeypatch, name, tmp_path / "absent")
    assert f"{name}_FILE" in message
    assert "absent" in message


@pytest.mark.parametrize("name", SECRETS)
def test_empty_file_stops_the_start(monkeypatch, tmp_path, name):
    path = tmp_path / "leaf"
    path.write_text(" \n", encoding="utf-8")
    assert f"{name}_FILE" in _error(monkeypatch, name, path)


def test_unreadable_file_stops_the_start(monkeypatch, tmp_path):
    # A directory: unreadable as a file for every user, root included.
    message = _error(monkeypatch, "RANCHER_BEARER_TOKEN", tmp_path)
    assert "RANCHER_BEARER_TOKEN_FILE" in message


def test_file_that_is_not_text_stops_the_start(monkeypatch, tmp_path):
    path = tmp_path / "leaf"
    path.write_bytes(MARKER.encode() + b"\xff\xfe")
    message = _error(monkeypatch, "KUBETEE_HIPPIUS_SECRET_KEY", path)
    assert "KUBETEE_HIPPIUS_SECRET_KEY_FILE" in message


@pytest.mark.parametrize("name", SECRETS)
def test_blank_file_setting_stops_the_start(monkeypatch, name):
    # An optional secret must not turn into "not configured" by a typo.
    assert f"{name}_FILE" in _error(monkeypatch, name, " ")


@pytest.mark.parametrize("name", SECRETS)
def test_value_and_file_together_stop_the_start(monkeypatch, tmp_path, name):
    path = tmp_path / "leaf"
    path.write_text(MARKER, encoding="utf-8")
    monkeypatch.setenv(f"{name}_FILE", str(path))
    with pytest.raises(ConfigError) as caught:
        load_config()
    message = str(caught.value)
    assert f"{name}_FILE" in message
    assert MARKER not in message
    assert f"env-{name}" not in message


def test_printing_the_configuration_shows_no_secret(monkeypatch):
    for name in SECRETS:
        monkeypatch.setenv(name, MARKER)
    assert MARKER not in repr(load_config())
