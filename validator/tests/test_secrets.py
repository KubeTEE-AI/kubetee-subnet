"""The six secret settings: never printed, never a pointer that stayed sealed."""

import pytest

from config import load_config
from validator import load_validated_config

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
POINTER = f"sealed.header.{MARKER}.signature"


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setenv("SUBNET_NETUID", "90")
    for name in SECRETS:
        monkeypatch.setenv(name, f"env-{name}")


def test_released_secrets_are_used_as_they_are():
    cfg = load_config()
    for name, attribute in SECRETS.items():
        assert getattr(cfg, attribute) == f"env-{name}"


@pytest.mark.parametrize("name", SECRETS)
@pytest.mark.parametrize("value", [POINTER, f" {POINTER}\n", "sealed."])
def test_a_secret_that_is_still_sealed_stops_the_start(
    monkeypatch, capsys, name, value
):
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit) as stopped:
        load_validated_config()
    assert stopped.value.code == 2
    shown = "".join(capsys.readouterr())
    assert name in shown
    assert MARKER not in shown
    assert not [other for other in SECRETS if other != name and other in shown]


def test_every_secret_that_is_still_sealed_is_named(monkeypatch, capsys):
    for name in SECRETS:
        monkeypatch.setenv(name, POINTER)
    with pytest.raises(SystemExit):
        load_validated_config()
    shown = "".join(capsys.readouterr())
    for name in SECRETS:
        assert name in shown


def test_only_the_prefix_means_sealed(monkeypatch):
    monkeypatch.setenv("RANCHER_BEARER_TOKEN", "token-unsealed.x")
    assert load_validated_config().rancher_token == "token-unsealed.x"


def test_an_optional_secret_may_still_be_absent(monkeypatch):
    monkeypatch.delenv("RANCHER_BEARER_TOKEN")
    assert load_validated_config().rancher_token == ""


def test_printing_the_configuration_shows_no_secret(monkeypatch):
    for name in SECRETS:
        monkeypatch.setenv(name, MARKER)
    assert MARKER not in repr(load_config())
