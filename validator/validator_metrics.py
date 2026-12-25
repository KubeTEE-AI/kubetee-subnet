"""Prometheus metrics + degraded-mode skip accountant."""

from __future__ import annotations

import math
import time

from prometheus_client import Counter, Gauge, start_http_server

CYCLES = Counter(
    "kubetee_validator_cycles_total",
    "Validator cycles, partitioned by outcome.",
    ["outcome"],  # ok | skip
)
LAST_CYCLE_COMPLETED = Gauge(
    "kubetee_validator_last_completed_cycle_timestamp_seconds",
    "Unix time of the last fully completed synchronous scoring cycle.",
)
SKIP = Counter(
    "kubetee_validator_skip_total",
    "Cycles skipped (previous on-chain weights persist, counters freeze).",
    ["reason"],
)
EARNING = Gauge(
    "kubetee_validator_miners_earning", "Miners that earned weight this cycle."
)
WEIGHT_UID = Gauge(
    "kubetee_validator_uid_weight",
    "Normalized weight assigned to a uid this cycle.",
    ["uid"],
)
OWNER_WEIGHT = Gauge(
    "kubetee_validator_owner_weight", "Owner remainder weight this cycle."
)
PRICING_SOURCE = Gauge(
    "kubetee_pricing_source",
    "The source the Targon clamp priced off this cycle (1).",
    ["source"],  # live | cache | card
)
CARD_SOURCE = Gauge(
    "kubetee_card_source",
    "The source the price card resolved from this cycle (1).",
    ["source"],  # published | cache | default
)
TARGON_AGE = Gauge(
    "kubetee_targon_price_age_seconds",
    "Age of the pricing data the Targon clamp used (seconds).",
)
USD_PER_ALPHA = Gauge(
    "kubetee_usd_per_alpha", "USD per alpha token this cycle."
)
EFFECTIVE_CARD = Gauge(
    "kubetee_effective_usd_per_card",
    "Post-clamp USD per GPU-hour per class.",
    ["class"],
)
PUBLISH = Counter(
    "kubetee_hippius_publish_total",
    "Hippius publish attempts by the owner validator.",
    ["object", "outcome"],  # payout|price-card x ok|error
)

# Emission economics (v1.5.0): what the miner pool is priced with, what the
# chain withheld from miners, and whether miners are owed more than the pool.
MINER_BURNED = Gauge(
    "kubetee_validator_miner_burned_ratio",
    "MinerBurned(netuid) from chain storage: part of the last tempo's miner "
    "emission withheld from miners and recycled or burned (0..1).",
)
MINER_BURNED_READS = Counter(
    "kubetee_validator_miner_burned_reads_total",
    "MinerBurned storage reads, partitioned by outcome.",
    ["outcome"],  # ok | error
)
MINER_EMISSION_SHARE = Gauge(
    "kubetee_validator_miner_emission_share",
    "Miner slot / (validator + miner slots) the miner pool is priced with "
    "(the last good vector read; 0.5 before the first).",
)
EMISSION_SLOT_SHARE = Gauge(
    "kubetee_validator_emission_slot_share",
    "Live emission weight vector: share of subnet emission per slot "
    "(last good read, 0..1).",
    ["slot"],  # burn | recycle | owner | validator | miner
)
GAMMA_SHARE = Gauge(
    "kubetee_validator_gamma_share",
    "Live gamma share of subnet emission per target subnet "
    "(last good read, 0..1).",
    ["target_netuid"],
)
GAMMA_SHARE_TOTAL = Gauge(
    "kubetee_validator_gamma_share_total",
    "Sum of the live gamma shares (last good read, 0..1).",
)
EMISSION_VECTOR_READS = Counter(
    "kubetee_validator_emission_vector_reads_total",
    "Emission weight vector reads, partitioned by outcome. On error or "
    "unusable the last good miner share is kept.",
    ["outcome"],  # ok | error | unusable
)
EMISSION_VECTOR_LAST_OK = Gauge(
    "kubetee_validator_emission_vector_last_success_timestamp_seconds",
    "Unix time of the last good emission weight vector read.",
)
MINER_POOL_USD = Gauge(
    "kubetee_validator_miner_pool_usd",
    "Miner-accessible emission pool this epoch, in USD.",
)
MINER_OWED_USD = Gauge(
    "kubetee_validator_miner_owed_usd",
    "Sum of the miners' USD targets this epoch, before pro-rata scaling.",
)
MINER_UNDERPAYMENT = Gauge(
    "kubetee_validator_miner_underpayment_ratio",
    "Miner owed USD / miner pool USD. Above 1, every miner is paid pro rata "
    "under its USD target. NaN while the pool is unpriced.",
)

EMISSION_VECTOR_PARTS_DEVIATION = Gauge(
    "kubetee_validator_emission_vector_parts_deviation",
    "Sum of the five slots and the gamma shares minus u64::MAX, in parts, at "
    "the latest decodable read. The chain only accepts 0; anything else "
    "marks the read unusable (the last good vector is kept).",
)
EMISSION_VECTOR_CHANGES = Counter(
    "kubetee_validator_emission_vector_changes_total",
    "Changes of the emission vector seen between two good reads, per slot "
    "(gamma = any gamma share).",
    ["slot"],  # burn | recycle | owner | validator | miner | gamma
)
EMISSION_VECTOR_LAST_CHANGE = Gauge(
    "kubetee_validator_emission_vector_last_change_timestamp_seconds",
    "Unix time the validator last saw the emission vector change.",
)
EMISSION_VECTOR_CHAIN_LAST_CHANGE_BLOCK = Gauge(
    "kubetee_validator_emission_vector_chain_last_change_block",
    "Block of the owner's last vector change, as the chain records it "
    "(0 = never).",
)
MINER_POOL_ALPHA = Gauge(
    "kubetee_validator_miner_pool_alpha",
    "Miner alpha per epoch by method: metagraph = combined per-UID emission "
    "x miner/(validator+miner) (what payouts use); vector = miner slot x "
    "alpha_out_emission x tempo (independent cross-check).",
    ["method"],  # metagraph | vector
)
MINER_POOL_CROSSCHECK = Gauge(
    "kubetee_validator_miner_pool_crosscheck_ratio",
    "metagraph miner pool / vector miner pool - 1. Near 0 while root's cut "
    "is in Emission[]; NaN when an input is missing.",
)

# Configured suppliers: hotkeys paid USD from the miner pool that provide no
# GPU capacity. They also appear in kubetee_validator_uid_weight, by UID.
# All of these are what this validator configured and computed; the chain
# pays only as far as other validators set the same weights.
SUPPLIER_USD_PER_DAY = Gauge(
    "kubetee_validator_supplier_configured_usd_per_day",
    "Configured supplier (not a GPU miner): USD per day in its setting.",
    ["hotkey"],
)
SUPPLIER_TARGET_USD = Gauge(
    "kubetee_validator_supplier_target_usd",
    "Configured supplier (not a GPU miner): USD its weight is computed from "
    "this epoch, after the suppliers' cap. A target, not a payment. 0 while "
    "it gets no weight (not registered, or no recent price).",
    ["hotkey"],
)
SUPPLIER_WEIGHT = Gauge(
    "kubetee_validator_supplier_weight",
    "Configured supplier (not a GPU miner): the weight this validator "
    "computed for it.",
    ["hotkey"],
)
SUPPLIER_SCALE = Gauge(
    "kubetee_validator_supplier_scale",
    "Factor the cap on the suppliers' share of the miner pool applied to "
    "every supplier (1 = not capped).",
)
SUPPLIER_SCALE.set(1.0)

_VECTOR_OUTCOMES = ("ok", "error", "unusable")
_CHANGE_SLOTS = ("burn", "recycle", "owner", "validator", "miner", "gamma")
_READ_OUTCOMES = ("ok", "error")
for _outcome in _VECTOR_OUTCOMES:
    EMISSION_VECTOR_READS.labels(_outcome)
for _outcome in _READ_OUTCOMES:
    MINER_BURNED_READS.labels(_outcome)
for _slot in _CHANGE_SLOTS:
    EMISSION_VECTOR_CHANGES.labels(_slot)


def start_metrics_server(port: int) -> None:
    start_http_server(port)


def _reset_gauge_family(gauge: Gauge, label_names) -> None:
    # prometheus_client has no reset-all; clear known children by setting to 0.
    try:
        for sample in gauge.collect()[0].samples:
            label_values = tuple(
                sample.labels.get(name) for name in label_names
            )
            gauge.labels(*label_values).set(0)
    except Exception:  # noqa: BLE001 - metrics must never break the cycle
        pass


def record_cycle_completed() -> None:
    LAST_CYCLE_COMPLETED.set(time.time())


def record_skip(reason: str) -> None:
    SKIP.labels(reason).inc()
    CYCLES.labels("skip").inc()


def record_cycle(
    earning: int,
    weights: dict[int, float],
    owner_weight: float,
    usd_per_alpha: float,
    effective_card: dict[str, float],
    pricing_source: str,
    card_source: str,
    targon_age_seconds: float,
) -> None:
    CYCLES.labels("ok").inc()
    EARNING.set(earning)
    OWNER_WEIGHT.set(owner_weight)
    USD_PER_ALPHA.set(usd_per_alpha)
    TARGON_AGE.set(targon_age_seconds)

    _reset_gauge_family(WEIGHT_UID, ("uid",))
    for uid, weight in weights.items():
        WEIGHT_UID.labels(str(uid)).set(weight)

    _reset_gauge_family(EFFECTIVE_CARD, ("class",))
    for klass, price in effective_card.items():
        EFFECTIVE_CARD.labels(klass).set(price)

    for source in ("live", "cache", "card"):
        PRICING_SOURCE.labels(source).set(1 if source == pricing_source else 0)
    for source in ("published", "cache", "default"):
        CARD_SOURCE.labels(source).set(1 if source == card_source else 0)


def record_publish(obj: str, ok: bool) -> None:
    PUBLISH.labels(obj, "ok" if ok else "error").inc()


def record_emission_vector(
    outcome, miner_share, vector, changes=(), parts_deviation=None
) -> None:
    """Record one emission vector read and the share in use.

    ``outcome`` is ok, error or unusable; ``vector`` is the last good
    ``chain_state.EmissionVector`` (or None). The slot and gamma gauges keep
    the last good values when a read fails, like the share itself.
    """
    if outcome not in _VECTOR_OUTCOMES:
        return
    EMISSION_VECTOR_READS.labels(outcome).inc()
    if isinstance(parts_deviation, int) and not isinstance(
        parts_deviation, bool
    ):
        EMISSION_VECTOR_PARTS_DEVIATION.set(parts_deviation)
    if outcome == "ok":
        EMISSION_VECTOR_LAST_OK.set(time.time())
    if isinstance(miner_share, (int, float)):
        MINER_EMISSION_SHARE.set(float(miner_share))
    if outcome != "ok" or vector is None:
        return
    for slot, share in vector.slots.items():
        EMISSION_SLOT_SHARE.labels(slot).set(share)
    changed = [slot for slot in changes or () if slot in _CHANGE_SLOTS]
    for slot in changed:
        EMISSION_VECTOR_CHANGES.labels(slot).inc()
    if changed:
        EMISSION_VECTOR_LAST_CHANGE.set(time.time())
    if vector.last_change_block is not None:
        EMISSION_VECTOR_CHAIN_LAST_CHANGE_BLOCK.set(vector.last_change_block)
    _reset_gauge_family(GAMMA_SHARE, ("target_netuid",))
    for target, share in vector.gamma_shares.items():
        GAMMA_SHARE.labels(str(target)).set(share)
    GAMMA_SHARE_TOTAL.set(vector.gamma_total)


def record_miner_burned(value) -> None:
    """Record a MinerBurned read; None counts as a failed read."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        MINER_BURNED.set(float(value))
        MINER_BURNED_READS.labels("ok").inc()
    else:
        MINER_BURNED_READS.labels("error").inc()


def underpayment_ratio(owed_usd: float, pool_usd: float, priced: bool):
    """owed / pool, or NaN when the pool is unpriced or not positive."""
    if not priced or pool_usd <= 0:
        return math.nan
    return owed_usd / pool_usd


def record_suppliers(suppliers: list[dict], scale: float) -> None:
    """Record the configured suppliers as the published snapshot lists them."""
    for entry in suppliers:
        hotkey = entry["hotkey"]
        SUPPLIER_USD_PER_DAY.labels(hotkey).set(
            entry["configured_usd_per_day"]
        )
        SUPPLIER_TARGET_USD.labels(hotkey).set(entry["target_usd"])
        SUPPLIER_WEIGHT.labels(hotkey).set(entry["weight"])
    SUPPLIER_SCALE.set(scale)


def record_miner_pool(
    pool_usd: float, owed_usd: float, priced: bool, supplier_usd: float = 0.0
) -> None:
    """Record the miner pool, what miners are owed, and their ratio.

    Suppliers draw on the same pool, so the ratio counts their USD: above 1,
    miners and suppliers are both paid pro rata.
    """
    MINER_POOL_USD.set(pool_usd if priced else math.nan)
    MINER_OWED_USD.set(owed_usd)
    MINER_UNDERPAYMENT.set(
        underpayment_ratio(owed_usd + supplier_usd, pool_usd, priced)
    )


def _positive(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
    )


def pool_crosscheck_ratio(metagraph_alpha, vector_alpha):
    """metagraph / vector - 1, or NaN when either pool is missing."""
    if not (_positive(metagraph_alpha) and _positive(vector_alpha)):
        return math.nan
    return metagraph_alpha / vector_alpha - 1.0


def record_pool_crosscheck(metagraph_alpha, vector_alpha) -> None:
    """Record both miner pools (alpha per epoch) and their difference."""
    for method, value in (
        ("metagraph", metagraph_alpha),
        ("vector", vector_alpha),
    ):
        MINER_POOL_ALPHA.labels(method).set(
            float(value) if _positive(value) else math.nan
        )
    MINER_POOL_CROSSCHECK.set(
        pool_crosscheck_ratio(metagraph_alpha, vector_alpha)
    )


# Shared market inputs (v1.6.1): how old each provider's observation is and
# how many rewarded classes it prices. Alert on age > N or on classes == 0.
MARKET_SOURCE_AGE = Gauge(
    "kubetee_market_source_age_epochs",
    "Pricing epochs since the provider's rates in the shared market "
    "snapshot were observed (0 = observed this epoch).",
    ["provider"],
)
MARKET_SOURCE_CLASSES = Gauge(
    "kubetee_market_source_classes",
    "Rewarded GPU classes the provider prices in the shared market "
    "snapshot (0 = the provider is absent).",
    ["provider"],
)
MARKET_SOURCE_STALE = Gauge(
    "kubetee_market_source_stale",
    "1 when the provider's observation is older than the warning "
    "threshold or the provider is absent, else 0.",
    ["provider"],
)


def record_market_sources(
    ages: dict[str, int], classes: dict[str, int], warn_epochs: int
) -> list[str]:
    """Set the per-provider gauges; return the providers that are stale."""
    stale = []
    for provider, age in ages.items():
        count = classes.get(provider, 0)
        is_stale = age > warn_epochs or count == 0
        MARKET_SOURCE_AGE.labels(provider=provider).set(age)
        MARKET_SOURCE_CLASSES.labels(provider=provider).set(count)
        MARKET_SOURCE_STALE.labels(provider=provider).set(1 if is_stale else 0)
        if is_stale:
            stale.append(provider)
    return stale
