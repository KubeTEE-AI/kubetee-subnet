"""Epoch-frozen three-provider inputs (v1.4.0; rules revised in v1.6.0).

`epoch` is the PRICING epoch: every reader must fetch this version's exact
chain epoch. `source_epoch` is separate: a publisher outage may explicitly
memorialize an older last-good provider observation. The two are never
confused. Readers NEVER call provider APIs.
$0 is a valid scalar observation, not an instruction to substitute a price.

v1.6.0 (owner decisions 2026-12-13):
- Hopper (H100, H200) is no longer rewarded. `GPU_TYPES` is the rewarded set;
  a retired class is never written to, nor accepted in, a snapshot, has no
  price and earns nothing.
- Targon: PAYOUT/h (`unitRate`) when positive; otherwise the Target price
  (`targetPrice`) of that class's single TDX VM row; otherwise Targon gives
  no price for the class. Maximum (`maxPrice`) is carried for the legacy
  v1.3.x feed and for pre-v1.6.0 readers only; it is never a price here.
"""

from datetime import datetime, timezone
import math
import os

# The rewarded GPU classes. Everything keyed by class is limited to these.
GPU_TYPES = ("B300", "B200", "RTX6000")
# No longer rewarded (v1.6.0). Kept by name so callers can say why a node
# of this class earns nothing; never priced, published or accepted.
RETIRED_GPU_TYPES = ("H200", "H100")
PROVIDERS = ("targon", "lium", "chutes")
MARKET_KEY = "market.json"
MARKET_VERSION = 3
# Source-epoch age (in pricing epochs; one epoch is one tempo, 72 min on
# SN90) past which a provider's carried rates are reported as stale.
STALE_WARN_EPOCHS = 3
# A Lium fallback older than this is not carried any more: the class is then
# priced from Targon, Chutes and the floor only. 140 epochs is 7 days, the
# window of Lium's own "Earned p75, last 7 days" figure.
LIUM_MAX_AGE_EPOCHS = 140


def _env_epochs(name, default):
    try:
        value = int(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


def stale_warn_epochs():
    return _env_epochs("KUBETEE_MARKET_STALE_WARN_EPOCHS", STALE_WARN_EPOCHS)


def lium_max_age_epochs():
    return _env_epochs("KUBETEE_LIUM_MAX_AGE_EPOCHS", LIUM_MAX_AGE_EPOCHS)


def _number(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        return None
    return float(value)


def _positive(raw):
    if not isinstance(raw, dict):
        return {}
    return {
        key: float(value)
        for key, value in raw.items()
        if key in GPU_TYPES and _number(value) is not None and value > 0
    }


def market_rows(raw):
    """Known scalar $/GPU/hr fields ONLY; zero is not missing."""
    if not isinstance(raw, dict):
        return {}
    result = {}
    for key in GPU_TYPES:
        value = raw.get(key)
        if isinstance(value, dict):
            value = value.get("maxPrice")
        if _number(value) is not None:
            result[key] = {"maxPrice": float(value)}
    return result


def _has_payout(fields):
    return fields["unitRate"] is not None and fields["unitRate"] > 0


def targon_rate(row):
    """PAYOUT/h if positive; otherwise THIS row's Target price.

    Raises ValueError when the row has neither: Targon then gives no price
    for the class. Maximum is never a fallback (owner decision 2026-12-13)
    and no other SKU's rate is substituted.
    """
    if not isinstance(row, dict):
        raise ValueError("Targon raw observation missing")
    hourly = _number(row.get("unitRate"))
    if hourly is not None and hourly > 0:
        return hourly
    target = _number(row.get("targetPrice"))
    if target is not None:
        return target
    raise ValueError(
        "Targon has neither PAYOUT/h nor Target price; never Maximum"
    )


def _targon_row(row):
    """The typed fields kept from one Targon row, or None if it has none."""
    fields = {"unitRate": _number(row.get("unitRate"))}
    for name in ("maxPrice", "targetPrice"):
        value = _number(row.get(name))
        if value is not None:
            fields[name] = value
    if not _has_payout(fields) and len(fields) == 1:
        return None
    return fields


def targon_fields(raw):
    """Select one Targon row for each rewarded GPU type.

    Use the highest positive PAYOUT/h across SKUs. When no SKU of this GPU
    type has one, select the TDX VM row (not an SEV VM or bare-metal row):
    its Target price is the fallback rate (`targon_rate`). With no TDX VM
    row, or more than one, Targon has no entry for the class.

    The selected row keeps `maxPrice` beside `unitRate` and `targetPrice`.
    Maximum is not a price here; it stays so that the legacy v1.3.x feed
    and pre-v1.6.0 readers, which rebuild the row from `unitRate` and
    `maxPrice` only, still accept the snapshot. The rate itself is derived
    on read, never stored, and the codec is idempotent.
    """
    if not isinstance(raw, dict):
        raise ValueError("Targon grouped raw rows required")
    result = {}
    for key in GPU_TYPES:
        candidates = raw.get(key)
        if not isinstance(candidates, list):
            candidates = [candidates]
        selected = []
        for row in candidates:
            if not isinstance(row, dict):
                continue
            fields = _targon_row(row)
            if fields is not None:
                selected.append((fields, str(row.get("key", ""))))
        hourly_rows = [row for row in selected if _has_payout(row[0])]
        if hourly_rows:
            result[key] = max(hourly_rows, key=lambda row: row[0]["unitRate"])[
                0
            ]
            continue
        if any(row[1] for row in selected):
            # Raw SKU rows: only the single TDX VM row may stand in. Never
            # let SEV/BM, or a guess between two TDX VM rows, become an
            # undocumented alternate fallback.
            tdx_vm = [
                row for row in selected if row[1].upper().startswith("TDX-VM-")
            ]
            if len(tdx_vm) == 1:
                result[key] = tdx_vm[0][0]
        elif selected:
            # Synthetic/already-normalized rows carry no SKU key (one row
            # per class). This keeps the v3 writer/reader codec idempotent.
            result[key] = max(
                selected,
                key=lambda row: (
                    row[0].get("targetPrice", -1.0),
                    row[0].get("maxPrice", -1.0),
                ),
            )[0]
    return result


def targon_by_gpu(compute):
    """Preserve raw source observations grouped by SKU GPU type."""
    from targon_payout_feed import _gpu_class_of

    grouped = {}
    for row in compute if isinstance(compute, list) else []:
        if not isinstance(row, dict) or row.get("kind", "gpu") != "gpu":
            continue
        key = _gpu_class_of(str(row.get("key", "")))
        if key in GPU_TYPES:
            grouped.setdefault(key, []).append(row)
    return grouped


def chutes_for_epoch(raw, epoch):
    """Canonical Chutes snapshot read/write shape, not four incompatible forms.

    A previous sample must be explicitly marked `stale`; its original bucket
    is preserved for observability. A future post-epoch observation is never
    imported as current input. The containing market's chain epoch is checked
    independently by `parse_market_snapshot`.
    """
    if (
        type(epoch) is not int
        or epoch <= 0
        or not isinstance(raw, dict)
        or not isinstance(raw.get("per_class_usd"), dict)
        or type(raw.get("bucket")) is not int
        or raw["bucket"] > epoch
        or raw["bucket"] <= 0
    ):
        return None
    if raw["bucket"] != epoch and raw.get("stale") is not True:
        return None
    return {**raw, "observation_window": "current_24h"}


def _volatile_provider_rates(raw, providers, gpu_type=None):
    if not isinstance(raw, dict):
        raise ValueError("invalid shared market snapshot")
    if providers not in PROVIDERS:
        raise ValueError("unknown market provider")
    rows = raw.get("providers", {}).get(providers, {})
    if providers == "targon":
        result = {}
        for key, value in rows.items():
            try:
                result[key] = targon_rate(value)
            except ValueError:
                # Neither PAYOUT/h nor Target price: no Targon price.
                continue
    else:
        result = {key: value["maxPrice"] for key, value in rows.items()}
    return (
        {gpu_type: result[gpu_type]}
        if gpu_type in result
        else {} if gpu_type is not None else result
    )


def provider_rates(snapshot, provider):
    """Read same typed provider field for writer AND reader, not derived price."""
    return _volatile_provider_rates(snapshot, provider)


def carried_lium(raw, epoch):
    """Lium rates and their true source epoch from a published v3 object.

    Publisher recovery only, never a reader path. It takes the Lium rows of
    the rewarded classes from the object last published, also when that
    object is not accepted as a whole: one written by an older version that
    names a retired class, or one older than the previous epoch after a long
    outage. Returns ``(rates, source_epoch)`` or ``None``.
    """
    try:
        if raw.get("version") != MARKET_VERSION:
            return None
        source = raw["source_epochs"]["lium"]
        if (
            type(source) is not int
            or type(raw.get("epoch")) is not int
            or type(epoch) is not int
            or not 0 < source <= raw["epoch"] <= epoch
        ):
            return None
        rates = {}
        for klass, row in raw["providers"]["lium"].items():
            value = _number(row.get("maxPrice"))
            if klass in GPU_TYPES and value:
                rates[klass] = value
    except (AttributeError, KeyError, TypeError):
        return None
    return (rates, source) if rates else None


def fetch_published_raw():
    """The published market object, unparsed, or None. Publisher only."""
    try:
        from hippius_store import _get_public

        raw = _get_public(MARKET_KEY)
    except Exception:
        return None
    return raw if isinstance(raw, dict) else None


def source_ages(snapshot):
    """Age in epochs of each provider's observation in a parsed snapshot."""
    return {
        provider: snapshot["epoch"] - snapshot["source_epochs"][provider]
        for provider in PROVIDERS
    }


def build_market_snapshot(
    epoch, floors, targon, lium, chutes, source_epochs=None, raw_targon=None
):
    """Normalize raw markets with optional exact Targon recovery provenance."""
    frozen = chutes_for_epoch(chutes, epoch)
    if frozen is None:
        raise ValueError("invalid Chutes source epoch")
    # Only rewarded classes are published. A retired class left in the
    # Chutes medians would also make a pre-v1.6.0 reader reject the object.
    frozen = {
        **frozen,
        "per_class_usd": {
            key: value
            for key, value in frozen["per_class_usd"].items()
            if key in GPU_TYPES
        },
    }
    if not isinstance(lium, dict):
        raise ValueError("invalid Lium source rows")
    data = {
        "targon": targon_fields(targon),
        # Lium's dashboard omits rather than reports zero earned rates.
        "lium": market_rows(_positive(lium)),
        "chutes": market_rows(frozen["per_class_usd"]),
    }
    if not any(data.values()):
        raise ValueError("no usable raw market fields")
    if not isinstance(floors, dict):
        raise ValueError(
            "manual floors map required; static card is not input"
        )
    old_floors = _positive(floors)
    inputs = source_epochs or {provider: epoch for provider in PROVIDERS}
    if not isinstance(inputs, dict):
        raise ValueError("missing input epochs")
    for provider in PROVIDERS:
        if (
            type(inputs.get(provider)) is not int
            or inputs[provider] > epoch
            or inputs[provider] <= 0
        ):
            raise ValueError(f"invalid {provider} source epoch")
    for provider, raw in data.items():
        if (
            raw
            and not source_epochs
            and provider == "chutes"
            and frozen["bucket"] != epoch
        ):
            inputs["chutes"] = frozen["bucket"]
    observed_epochs = dict(inputs)
    if not source_epochs and frozen["bucket"] != epoch:
        observed_epochs["chutes"] = frozen["bucket"]
    result = {
        "version": MARKET_VERSION,
        "epoch": epoch,
        "floors": old_floors,
        "providers": data,
        "source_epochs": observed_epochs,
        "chutes_snapshot": frozen,
        "taken_at": datetime.now(timezone.utc).isoformat(),
    }
    if raw_targon:
        if targon_fields(raw_targon) != data["targon"]:
            raise ValueError("raw Targon does not match normalized rate")
        # Per-SKU raw values are publisher recovery provenance, not a second
        # pricing input: MAXIMUM for v1.3.x; hourly-or-Target-price here.
        result["targon_raw"] = raw_targon
    return result


def parse_market_snapshot(raw, epoch):
    """Strict v3 current-chain-epoch read; never legacy card interpretation.

    A snapshot that names a retired class (written before v1.6.0) is
    rejected whole; the publisher then freezes the epoch again.
    """
    if (
        not isinstance(raw, dict)
        or raw.get("version") != MARKET_VERSION
        or type(epoch) is not int
        or epoch <= 0
        or type(raw.get("epoch")) is not int
        or raw["epoch"] != epoch
        or not isinstance(raw.get("floors"), dict)
        or not isinstance(raw.get("providers"), dict)
        or not isinstance(raw.get("source_epochs"), dict)
    ):
        return None
    try:
        chutes = chutes_for_epoch(raw.get("chutes_snapshot"), epoch)
        if chutes is None or chutes != raw["chutes_snapshot"]:
            return None
        data = raw["providers"]
        for provider in ("lium", "chutes"):
            for klass, row in data[provider].items():
                if row != market_rows({klass: row}).get(klass) or not (
                    provider == "chutes" or _positive({klass: row["maxPrice"]})
                ):
                    return None
        if market_rows(chutes["per_class_usd"]) != market_rows(
            data.get("chutes")
        ):
            return None
        provider_data = {
            "targon": targon_fields(data.get("targon")),
            "lium": market_rows(data.get("lium")),
            "chutes": market_rows(data.get("chutes")),
        }
        if raw["floors"] != _positive(raw["floors"]):
            return None
        for provider in PROVIDERS:
            source_epoch = raw["source_epochs"].get(provider)
            if (
                type(source_epoch) is not int
                or source_epoch <= 0
                or source_epoch > epoch
            ):
                return None
        for provider, values in data.items():
            if not isinstance(values, dict) or set(values) - set(GPU_TYPES):
                return None
        if set(data) != set(PROVIDERS):
            return None
        if raw["source_epochs"]["chutes"] != chutes["bucket"]:
            return None
        if "targon_raw" in raw:
            if targon_fields(raw["targon_raw"]) != provider_data["targon"]:
                return None
        raw_targon = raw.get("targon_raw")
        if raw_targon is not None:
            from targon_payout_feed import _legacy_maximum_rows

            if not _legacy_maximum_rows(raw_targon):
                return None
    except (TypeError, ValueError, KeyError, AttributeError):
        return None
    return {
        **raw,
        "floors": _positive(raw["floors"]),
        "providers": provider_data,
        "chutes_snapshot": chutes,
    }


def fetch_market_snapshot(epoch):
    """Sole transport seam; reader receives parsed snapshot or None only."""
    if type(epoch) is not int or epoch <= 0:
        return None
    try:
        from hippius_store import _get_public

        return parse_market_snapshot(_get_public(MARKET_KEY), epoch)
    except Exception:
        return None


def market_price(klass, market):
    """Rule: AVERAGE of the providers that report the class, then manual floor.

    No premium is added. A provider with no observation for the class is left
    out of the average, and so is a rate of zero, so one or two providers
    still give a price.

    A retired class (Hopper) has no price: it raises like any class with no
    observation, whatever an older snapshot or a stray floor says.
    """
    if klass not in GPU_TYPES:
        raise ValueError("GPU class is not rewarded: " + str(klass))
    rates = []
    for provider in PROVIDERS:
        rate = provider_rates(market, provider).get(klass)
        # A zero or negative rate is "no observation", not a price: it would
        # pull the average down.
        if rate is not None and rate > 0:
            rates.append(rate)
    if not rates:
        raise ValueError("no shared scalar observation for " + klass)
    # A class with no configured manual floor has NO retired 0.75*card floor.
    return max(
        float(market.get("floors", {}).get(klass, 0.0)),
        sum(rates) / len(rates),
    )


def fetch_market_snapshot(epoch):
    """Read a v3 object only if it matches exactly this pricing epoch."""
    if type(epoch) is not int or epoch <= 0:
        return None
    try:
        from hippius_store import _get_public

        return parse_market_snapshot(_get_public(MARKET_KEY), epoch)
    except Exception:
        return None
