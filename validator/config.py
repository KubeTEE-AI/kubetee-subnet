"""Validator configuration, loaded once from the environment (fail-fast).

A secret may come from a file instead: `<NAME>_FILE` holds its path.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or malformed."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"missing required environment variable {name}")
    return value


def _optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _secret(name: str) -> str:
    """A secret from `<name>`, or from the file named by `<name>_FILE`.

    Once `<name>_FILE` is set, only a readable, non-empty file will do: an
    optional secret must not become "not configured" because a file is
    missing. Errors name the setting and the path, never a value.
    """
    setting = f"{name}_FILE"
    if setting not in os.environ:
        return _optional(name)
    if _optional(name):
        raise ConfigError(f"{name} and {setting} are both set; keep one")
    path = _require(setting)
    try:
        with open(path, encoding="utf-8") as handle:
            value = handle.read().strip()
    except OSError as exc:
        raise ConfigError(
            f"{setting}: cannot read {path}: {exc.strerror}"
        ) from exc
    except UnicodeDecodeError:
        raise ConfigError(f"{setting}: {path} is not UTF-8 text") from None
    if not value:
        raise ConfigError(f"{setting}: {path} is empty")
    return value


def _require_secret(name: str) -> str:
    value = _secret(name)
    if not value:
        raise ConfigError(f"missing required environment variable {name}")
    return value


def _require_int(name: str) -> int:
    raw = _require(name)
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def _get_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def _get_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean, got {raw!r}")


def load_dry_run() -> bool:
    """DRY_RUN: read everything, write nothing (no set_weights, no Hippius).

    An unknown value is an error: a typo must not start a live validator.
    """
    return _get_bool("DRY_RUN", False)


def _parse_usd_card(raw: str, env_name: str) -> dict[str, float]:
    """Parse a JSON {class: usd} map (card or floors) from an env var."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{env_name} must be JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"{env_name} must be a JSON object")
    card: dict[str, float] = {}
    for key, value in parsed.items():
        try:
            card[str(key).upper()] = float(value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(
                f"{env_name}[{key!r}] must be numeric, got {value!r}"
            ) from exc
    return card


@dataclass(frozen=True)
class Config:
    netuid: int
    network: str
    endpoint: str
    hotkey_seed: str = field(repr=False)
    owner_uid: int
    rancher_url: str = field(repr=False)
    rancher_token: str = field(repr=False)
    rancher_ca_file: str
    cycle_seconds: int
    window_hours: float
    taostats_api_key: str = field(repr=False)
    usd_card_override: dict[str, float]
    usd_floor_override: dict[str, float]
    emission_usd_per_hour: float
    skip_rancher: bool
    hippius_access_key: str = field(repr=False)
    hippius_secret_key: str = field(repr=False)
    metrics_port: int

    @property
    def is_publisher(self) -> bool:
        """The subnet-owner publisher holds Hippius write credentials."""
        return bool(self.hippius_secret_key)

    def emission_usd_per_epoch(
        self, tempo: int = 0, hours: float = 0.0
    ) -> float:
        """USD the epoch allocates: the per-hour budget × per-epoch duration.

        `hours` is the per-epoch duration in hours (tempo × ~12s/3600). When
        unset (older callers), falls back to the static window_hours.
        """
        return self.emission_usd_per_hour * (
            hours if hours > 0 else self.window_hours
        )


def load_config() -> Config:
    """Load and validate configuration; raise ConfigError on any problem."""
    return Config(
        netuid=_require_int("SUBNET_NETUID"),
        network=_optional("BT_NETWORK", "finney") or "finney",
        endpoint=_optional("SUBTENSOR_ENDPOINT"),
        hotkey_seed=_require_secret("VALIDATOR_HOTKEY_SEED"),
        owner_uid=_get_int("KUBETEE_OWNER_UID", 0),
        rancher_url=_require_secret("RANCHER_URL").rstrip("/"),
        rancher_token=_secret("RANCHER_BEARER_TOKEN"),
        rancher_ca_file=_optional("RANCHER_CA_FILE"),
        cycle_seconds=_get_int("KUBETEE_CYCLE_SECONDS", 360),
        window_hours=_get_float("KUBETEE_WINDOW_HOURS", 1.0),
        taostats_api_key=_require_secret("TAOSTATS_API_KEY"),
        usd_card_override=_parse_usd_card(
            _optional("KUBETEE_GPU_USD_PRICES"), "KUBETEE_GPU_USD_PRICES"
        ),
        usd_floor_override=_parse_usd_card(
            _optional("KUBETEE_GPU_USD_FLOOR_PRICES"),
            "KUBETEE_GPU_USD_FLOOR_PRICES",
        ),
        emission_usd_per_hour=_get_float("KUBETEE_EMISSION_USD_PER_HOUR", 0.0),
        skip_rancher=_get_bool("KUBETEE_SKIP_RANCHER", False),
        hippius_access_key=_secret("KUBETEE_HIPPIUS_ACCESS_KEY"),
        hippius_secret_key=_secret("KUBETEE_HIPPIUS_SECRET_KEY"),
        metrics_port=_get_int("KUBETEE_METRICS_PORT", 9100),
    )
