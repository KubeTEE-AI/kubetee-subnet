"""Validator configuration, loaded once from the environment (fail-fast)."""

from __future__ import annotations

import json
import math
import os
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

# Hotkeys paid USD per day from the miner pool. The list ships in the image,
# so a release carries the same list to every validator that runs it.
SUPPLIERS_FILE = Path(__file__).with_name("suppliers.toml")
SUPPLIERS_ENV = "KUBETEE_SUPPLIER_USD_PER_DAY"


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or malformed."""


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"missing required environment variable {name}")
    return value


def _optional(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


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


def _parse_supplier_usd_per_day(raw: str, source: str) -> dict[str, float]:
    """Parse "<hotkey>=<usd per day>,..." into {hotkey: usd per day}."""
    if not raw:
        return {}
    entries = []
    for entry in raw.split(","):
        hotkey, sep, amount = (part.strip() for part in entry.partition("="))
        if not sep or not hotkey:
            raise ConfigError(
                f"{source} entries must be hotkey=usd, got {entry!r}"
            )
        try:
            entries.append((hotkey, float(amount)))
        except ValueError as exc:
            raise ConfigError(
                f"{source}[{hotkey}] must be numeric, got {amount!r}"
            ) from exc
    return _checked_suppliers(entries, source)


def _read_supplier_list(path: Path) -> dict[str, float]:
    """The supplier list shipped with this release: {hotkey: usd per day}.

    A missing file is an error, not an empty list: it means a broken image.
    """
    try:
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read {path.name}: {exc}") from exc
    except ValueError as exc:  # bad TOML (a repeated hotkey too) or not UTF-8
        raise ConfigError(f"{path.name} is not valid TOML: {exc}") from exc
    table = parsed.pop("usd_per_day", None)
    if not isinstance(table, dict) or parsed:
        raise ConfigError(
            f"{path.name} must hold one table, [usd_per_day], and nothing else"
        )
    for hotkey, usd in table.items():
        if isinstance(usd, bool) or not isinstance(usd, (int, float)):
            raise ConfigError(
                f"{path.name}[{hotkey}] must be numeric, got {usd!r}"
            )
    return _checked_suppliers(table.items(), path.name)


def _checked_suppliers(
    entries: Iterable[tuple[str, float]], source: str
) -> dict[str, float]:
    """Check every entry, wherever the list comes from.

    Any malformed entry stops the start: a typo in a hotkey would otherwise
    pay nobody, and a typo in an amount would pay the wrong sum.
    """
    suppliers: dict[str, float] = {}
    for hotkey, usd in entries:
        # Imported here so that an empty list needs nothing from the SDK.
        from bittensor.sp_core import decode_ss58, encode_ss58

        try:
            canonical = encode_ss58(decode_ss58(hotkey))
        except ValueError as exc:
            raise ConfigError(
                f"{source}: {hotkey!r} is not an SS58 hotkey: {exc}"
            ) from exc
        if canonical != hotkey:
            # The metagraph uses prefix 42; another prefix never matches it.
            raise ConfigError(
                f"{source}: {hotkey!r} is not in Bittensor's SS58 format, "
                f"use {canonical}"
            )
        if not math.isfinite(usd):
            raise ConfigError(f"{source}[{hotkey}] must be finite, got {usd}")
        if usd < 0:
            raise ConfigError(
                f"{source}[{hotkey}] must not be negative, got {usd}"
            )
        if hotkey in suppliers:
            raise ConfigError(f"{source} lists {hotkey} twice")
        suppliers[hotkey] = float(usd)
    return suppliers


def _load_suppliers() -> tuple[dict[str, float], str]:
    """The suppliers and where they come from.

    The environment variable, when set, replaces the shipped list as a whole;
    set to an empty value it means no suppliers.
    """
    raw = os.environ.get(SUPPLIERS_ENV)
    if raw is not None:
        return (
            _parse_supplier_usd_per_day(raw.strip(), SUPPLIERS_ENV),
            SUPPLIERS_ENV,
        )
    return _read_supplier_list(SUPPLIERS_FILE), SUPPLIERS_FILE.name


@dataclass(frozen=True)
class Config:
    netuid: int
    network: str
    endpoint: str
    hotkey_seed: str
    owner_uid: int
    rancher_url: str
    rancher_token: str
    rancher_ca_file: str
    cycle_seconds: int
    window_hours: float
    taostats_api_key: str
    usd_card_override: dict[str, float]
    usd_floor_override: dict[str, float]
    emission_usd_per_hour: float
    skip_rancher: bool
    hippius_access_key: str
    hippius_secret_key: str
    metrics_port: int
    # Supplier hotkey (SS58) -> USD per day, paid from the miner pool.
    supplier_usd_per_day: dict[str, float] = field(default_factory=dict)
    # Where that list was read: the shipped file or the variable's name.
    supplier_source: str = SUPPLIERS_FILE.name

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
    supplier_usd_per_day, supplier_source = _load_suppliers()
    return Config(
        netuid=_require_int("SUBNET_NETUID"),
        network=_optional("BT_NETWORK", "finney") or "finney",
        endpoint=_optional("SUBTENSOR_ENDPOINT"),
        hotkey_seed=_require("VALIDATOR_HOTKEY_SEED"),
        owner_uid=_get_int("KUBETEE_OWNER_UID", 0),
        rancher_url=_require("RANCHER_URL").rstrip("/"),
        rancher_token=_optional("RANCHER_BEARER_TOKEN"),
        rancher_ca_file=_optional("RANCHER_CA_FILE"),
        cycle_seconds=_get_int("KUBETEE_CYCLE_SECONDS", 360),
        window_hours=_get_float("KUBETEE_WINDOW_HOURS", 1.0),
        taostats_api_key=_require("TAOSTATS_API_KEY"),
        usd_card_override=_parse_usd_card(
            _optional("KUBETEE_GPU_USD_PRICES"), "KUBETEE_GPU_USD_PRICES"
        ),
        usd_floor_override=_parse_usd_card(
            _optional("KUBETEE_GPU_USD_FLOOR_PRICES"),
            "KUBETEE_GPU_USD_FLOOR_PRICES",
        ),
        emission_usd_per_hour=_get_float("KUBETEE_EMISSION_USD_PER_HOUR", 0.0),
        skip_rancher=_get_bool("KUBETEE_SKIP_RANCHER", False),
        hippius_access_key=_optional("KUBETEE_HIPPIUS_ACCESS_KEY"),
        hippius_secret_key=_optional("KUBETEE_HIPPIUS_SECRET_KEY"),
        metrics_port=_get_int("KUBETEE_METRICS_PORT", 9100),
        supplier_usd_per_day=supplier_usd_per_day,
        supplier_source=supplier_source,
    )
