"""KubeTEE subnet-owner validator: epoch loop.

Per cycle: metagraph -> Rancher enumerate -> price feeds -> readiness ->
proportional USD-per-epoch weight split -> set_weights once per chain epoch.
The subnet-owner also publishes the public dashboard to Hippius S3.
"""

from __future__ import annotations

import logging
import math
import os
import sys
import threading
import time
import traceback

import validator_metrics as metrics
import cycle_watchdog
import dashboard as _dashboard
from chain_state import ChainState
from config import Config, ConfigError, load_config
from hippius_store import (
    DEFAULT_CARD_KEY,
    DEFAULT_PAYOUT_KEY,
    HippiusError,
    HippiusStore,
    fetch_published_dashboard,
    fetch_published_payout,
)
from infrastructure_validation import (
    node_posture,
    scored_worker,
    validate_miner,
)
from miner_scoring import (
    SUPPLIER_MAX_POOL_SHARE,
    MinerInput,
    ScoreWeights,
    SupplierInput,
    compute_weights,
    rounds_to_zero,
)
from price_card import (
    DEFAULT_PRICING,
    build_price_card,
    parse_price_card,
    resolve_card,
)
from price_feed import PriceFeed, PriceFeedError
from rancher_client import RancherClient, RancherEvidenceError, hotkey_of
from targon_payout_feed import (
    DEFAULT_FLOOR_FRAC,
    DEFAULT_USD_CARD,
    TargonPayoutFeed,
    fetch_targon_snapshot_rows,
    rewarded_only,
    _legacy_maximum_rows,
)
from market_pricing import (
    fetch_lium_per_card_usd,
    load_lium_cache,
    load_lium_cache_epoch,
    save_lium_cache,
)
from chutes_earnings_feed import ChutesEarningsFeed
from market_snapshot import (
    GPU_TYPES,
    MARKET_KEY,
    build_market_snapshot,
    carried_lium,
    chutes_for_epoch,
    fetch_market_snapshot,
    fetch_published_raw,
    lium_max_age_epochs,
    market_price,
    provider_rates,
    source_ages,
    stale_warn_epochs,
    targon_fields,
)

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-7s %(message)s",
)
log = logging.getLogger("kubetee-validator")

# Oldest TAO/USD price a supplier's fixed USD amount may be converted with.
# One hour is the chain's own limit for its price oracle (300 blocks). An SN90
# epoch is 1.2 h, so in an outage a cached price serves about one epoch, not
# a series of them.
SUPPLIER_PRICE_MAX_AGE_SECONDS = 3600


def load_validated_config() -> Config:
    try:
        return load_config()
    except ConfigError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        sys.exit(2)


class Validator:
    def __init__(
        self, config: Config, dry_run: bool, once: bool = False
    ) -> None:
        self.config = config
        self.dry_run = dry_run
        self.once = once
        self.chain = ChainState(
            config.network, config.endpoint, config.hotkey_seed
        )
        # Reader-mode: when RANCHER_BEARER_TOKEN is empty, the client signs
        # each request with the validator hotkey (proxy path). The keypair
        # is the same one used for set_weights — no new key material.
        self.rancher = RancherClient(
            config,
            keypair=None if config.rancher_token else self.chain.keypair,
        )
        self.price_feed = PriceFeed(config, chain_state=self.chain)
        self.targon = TargonPayoutFeed(config)
        self.hippius: HippiusStore | None = None
        if config.is_publisher:
            self.hippius = HippiusStore(
                config.hippius_access_key, config.hippius_secret_key
            )
        self._last_card: dict[str, float] | None = None
        self._last_floors: dict[str, float] | None = None
        self._last_pricing: dict[str, bool] = dict(DEFAULT_PRICING)
        self._last_submitted_epoch = -1
        self._last_set_block: int | None = None
        self._last_targon_payout: dict[str, float] = {}
        # Delegated candidates only read v3, never query providers or write.
        self._delegated = os.environ.get(
            "KUBETEE_MARKET_PUBLISH_DELEGATED", ""
        ).strip().lower() in ("1", "true", "yes")
        self._market: dict | None = None
        self._market_epoch = -1
        self._last_market: dict | None = None
        # Chutes is one shared pricing observation; publisher caches its value.
        self.chutes_feed: ChutesEarningsFeed | None = None
        self._last_chutes_snapshot: dict | None = None
        if self.hippius is not None:
            self._cache_published_chutes_snapshot()
            self.chutes_feed = ChutesEarningsFeed(config.taostats_api_key)
            if self._last_chutes_snapshot is not None:
                self.chutes_feed.last = dict(self._last_chutes_snapshot)

    def check_suppliers(self) -> None:
        """Refuse a configured supplier that the chain would burn.

        Miner emission to any hotkey of the subnet owner's coldkey is burned
        (run_coinbase.rs, get_owner_hotkeys), so such a supplier would never
        be paid. Raises ConfigError. When the chain cannot be read the
        validator still starts: run_cycle repeats the check on every
        metagraph and pays such a hotkey nothing.
        """
        suppliers = self.config.supplier_usd_per_day
        if not suppliers:
            return
        log.info(
            "suppliers: %d from %s",
            len(suppliers),
            self.config.supplier_source,
        )
        try:
            miners = self.chain.metagraph(self.config.netuid)
        except Exception as exc:  # noqa: BLE001 - re-checked every cycle
            log.warning(
                "suppliers not checked against the owner keys at start "
                "(%s); they are checked again every cycle",
                exc,
            )
            return
        coldkeys = {m.hotkey: m.coldkey for m in miners}
        for hotkey in suppliers:
            coldkey = coldkeys.get(hotkey) or self.chain.hotkey_owner(hotkey)
            reason = self._burned_supplier(hotkey, coldkey, miners)
            if reason:
                raise ConfigError(
                    f"{self.config.supplier_source}: {hotkey} is {reason}; "
                    "the chain would burn its share instead of paying it"
                )

    def _burned_supplier(self, hotkey, coldkey, miners) -> str | None:
        """Why the chain burns miner emission to this hotkey, or None."""
        if hotkey == self.chain.owner_hotkey:
            return "the subnet owner hotkey"
        if any(
            m.uid == self.config.owner_uid and m.hotkey == hotkey
            for m in miners
        ):
            return "the hotkey at KUBETEE_OWNER_UID"
        if coldkey and coldkey == self.chain.owner_coldkey:
            return "a hotkey of the subnet owner coldkey"
        return None

    def _supplier_inputs(self, miners) -> list[SupplierInput]:
        """The configured suppliers that can be paid from this metagraph."""
        by_hotkey = {m.hotkey: m for m in miners}
        inputs = []
        for hotkey, usd in self.config.supplier_usd_per_day.items():
            neuron = by_hotkey.get(hotkey)
            if neuron is None:
                log.warning(
                    "supplier %s is not registered on netuid %d: earns "
                    "nothing this cycle",
                    hotkey,
                    self.config.netuid,
                )
                continue
            reason = self._burned_supplier(hotkey, neuron.coldkey, miners)
            if reason:
                log.warning(
                    "supplier %s is %s, whose share the chain burns: earns "
                    "nothing this cycle",
                    hotkey,
                    reason,
                )
                continue
            inputs.append(SupplierInput(neuron.uid, hotkey, usd))
        return inputs

    def _supplier_price_problem(
        self, pool_usd: float, tao_usd: float, usd_per_alpha: float
    ) -> str | None:
        """Why USD cannot be turned into weight this cycle, or None.

        Only suppliers depend on this: GPU miners are scored as without them.
        """
        if not self.chain.last_pool_priced:
            # The pool is then a $1 placeholder: a fixed USD amount over it
            # would be a large, wrong share.
            return "the miner pool has no price"
        if not all(
            math.isfinite(value) and value > 0
            for value in (pool_usd, tao_usd, usd_per_alpha)
        ):
            return "the miner pool has no usable price"
        age = self.price_feed.tao_usd_age_seconds()
        if age is None:
            return "the TAO/USD price is of unknown age"
        if not 0 <= age <= SUPPLIER_PRICE_MAX_AGE_SECONDS:
            return (
                f"the TAO/USD price is {age:.0f}s old, over the limit of "
                f"{SUPPLIER_PRICE_MAX_AGE_SECONDS}s"
            )
        return None

    def _supplier_rows(
        self,
        suppliers: list[SupplierInput],
        scores: ScoreWeights,
        miners,
        price_problem: str | None,
    ) -> list[dict]:
        """One public row per configured supplier, with or without a weight.

        The rows say what this validator configured and computed. Whether the
        chain pays depends on the other validators and is not known here.
        """
        payable = {s.hotkey: s.uid for s in suppliers}
        registered = {m.hotkey: m.uid for m in miners}
        rows = []
        for hotkey, usd_per_day in self.config.supplier_usd_per_day.items():
            uid = payable.get(hotkey)
            if hotkey not in registered:
                status = "no weight: not registered"
            elif price_problem:
                status = "no weight this epoch: no recent price"
            elif uid is None:
                status = "no weight: owner key"
            elif usd_per_day == 0:
                status = "no weight: configured at $0"
            elif rounds_to_zero(scores.weights, uid):
                status = "no weight: rounds to zero on chain"
            else:
                status = "weight computed"
            rows.append(
                {
                    "uid": registered.get(hotkey),
                    "hotkey": hotkey,
                    "status": status,
                    "configured_usd_per_day": usd_per_day,
                    "target_usd": scores.supplier_usd.get(uid, 0.0),
                    "weight": scores.supplier_weights.get(uid, 0.0),
                }
            )
        return rows

    def _report_suppliers(
        self, rows: list[dict], scores: ScoreWeights
    ) -> None:
        """Log and export the weight each configured supplier gets."""
        for row in rows:
            if row["target_usd"] <= 0:
                continue
            log.info(
                "supplier weight (configured, not GPU capacity): uid=%d %s "
                "$%.2f/day -> target $%.4f this epoch, weight %.6f; the "
                "chain pays it only as far as other validators set it too",
                row["uid"],
                row["hotkey"],
                row["configured_usd_per_day"],
                row["target_usd"],
                row["weight"],
            )
            if rounds_to_zero(scores.weights, row["uid"]):
                log.warning(
                    "supplier %s: its weight rounds to zero on chain, so it "
                    "is paid nothing; raise its USD per day",
                    row["hotkey"],
                )
        if scores.supplier_scale < 1.0:
            log.warning(
                "suppliers ask for over %.0f%% of the miner pool: every "
                "supplier is scaled by %.4f",
                SUPPLIER_MAX_POOL_SHARE * 100,
                scores.supplier_scale,
            )
        metrics.record_suppliers(rows, scores.supplier_scale)

    def shared_reader(self, epoch: int) -> dict | None:
        """Reader: current-chain-epoch shared snapshot; no independent API."""
        return fetch_market_snapshot(epoch)

    def targon_chart(self, snapshot: dict) -> dict:
        return provider_rates(snapshot, "targon")

    def lium_chart(self, snapshot: dict) -> dict:
        return provider_rates(snapshot, "lium")

    def effective_market(self, snapshot: dict) -> dict[str, float]:
        prices = {}
        # Rewarded classes only: Hopper has no price and earns nothing.
        for gpu in GPU_TYPES:
            try:
                prices[gpu] = market_price(gpu, snapshot)
            except ValueError as exc:
                log.warning("provider missing for %s: %s", gpu, exc)
        if not prices:
            raise RuntimeError("shared market has no usable GPU price")
        return prices

    def market_for_epoch(
        self, epoch: int, block: int, tempo: int, tao_usd: float
    ) -> dict:
        """At most one source sample/published object per pricing epoch.

        Epoch guard blocks cross-epoch reader objects; source freshness is a
        separate key so a known old provider cache is never mislabeled new.
        """
        if epoch <= 0 or block // tempo != epoch:
            raise RuntimeError("chain epoch mismatch")
        if self._market_epoch == epoch and self._market is not None:
            # v3 remains frozen for this epoch. The legacy feed has its own
            # block clock and must still retry/publish on every cycle.
            self._publish_legacy_for_market(self._market)
            return self._market
        if self._market_epoch > epoch:
            raise RuntimeError("chain epoch moved backwards")
        shared = self.shared_reader(epoch)
        publisher = (
            self.hippius is not None
            and self.config.is_publisher
            and not self._delegated
        )
        if shared is None and self.config.is_publisher and self._delegated:
            # A delegated rehearsal must never become a second publisher.
            raise RuntimeError("delegated reader has no shared epoch snapshot")
        if shared is None and publisher:
            shared = self._publisher_market(epoch, block, tempo, tao_usd)
        if shared is None and not self._delegated:
            # Recover the same epoch's raw Targon provenance for v1.3.x too.
            shared = self.shared_reader(epoch)
        if shared is None:
            raise RuntimeError("no shared v3 market for current chain epoch")
        if publisher:
            self._publisher_targon_raw = shared.get("targon_raw", {})
            self._restore_publisher_lium(shared)
        self._publish_legacy_for_market(shared)
        self._observe_market_sources(shared)
        self._market = shared
        self._market_epoch = epoch
        self._last_chutes_snapshot = dict(shared.get("chutes_snapshot") or {})
        self._last_market = dict(shared)
        self._last_market["targon_raw"] = getattr(
            self,
            "_publisher_targon_raw",
            {},
        )
        return shared

    # Raw Targon provenance lives in the same shared v3 object. Do not cache
    # it on a separate dashboard key: a restart must not infer raw fields.

    def _restore_publisher_lium(self, shared: dict) -> None:
        """Cache only observed Lium rates for a later epoch's outage fallback."""
        if (
            shared["source_epochs"].get("lium") == shared["epoch"]
            and provider_rates(shared, "lium")
            and load_lium_cache_epoch() != shared["epoch"]
        ):
            save_lium_cache(provider_rates(shared, "lium"), shared["epoch"])

    def _lium_fallback(
        self, epoch, previous, cached, cached_epoch, exc
    ) -> tuple[dict, int]:
        """Lium is unreachable: newest retained rates, or publish without it.

        Candidates, newest true source epoch first: the local cache and the
        accepted previous snapshot; with neither, the Lium rows of the
        object last published, even when this version does not accept it as
        a whole (an older writer, or a gap of more than one epoch). A
        missing candidate is skipped, never an error. Rates older than the age limit are not
        carried: the epoch is then published with no Lium rows, and every
        class is priced from Targon, Chutes and the floor.
        """
        candidates = []
        if cached and cached_epoch > 0:
            candidates.append((cached_epoch, cached, "cache"))
        try:
            rates = provider_rates(previous, "lium") if previous else {}
            if rates:
                candidates.append(
                    (previous["source_epochs"]["lium"], rates, "previous")
                )
        except (KeyError, TypeError, ValueError):
            pass
        if not candidates:
            # Neither is available on a fresh pod whose previous snapshot is
            # not accepted. The published object is never newer than them.
            carried = carried_lium(fetch_published_raw(), epoch)
            if carried is not None:
                candidates.append((carried[1], carried[0], "published"))
        limit = lium_max_age_epochs()
        usable = [
            (source, rewarded_only(rates), origin)
            for source, rates, origin in candidates
            if type(source) is int and 0 < source <= epoch
        ]
        usable = [item for item in usable if item[1]]
        if usable:
            source, rates, origin = max(usable, key=lambda item: item[0])
            if epoch - source <= limit:
                log.warning(
                    "Lium unavailable (%s); carrying rates of epoch %d "
                    "(%d epochs old) from %s",
                    exc,
                    source,
                    epoch - source,
                    origin,
                )
                return rates, source
            log.warning(
                "Lium unavailable (%s); retained rates of epoch %d are %d "
                "epochs old, over the limit of %d: publishing without Lium",
                exc,
                source,
                epoch - source,
                limit,
            )
        else:
            log.warning(
                "Lium unavailable (%s) and no retained rates: publishing "
                "without Lium",
                exc,
            )
        # No rows. The object still needs a valid source epoch for every
        # provider (all v3 readers check it): the publishing epoch.
        return {}, epoch

    def _observe_market_sources(self, shared: dict) -> None:
        """WARNING and gauges when a provider is stale or absent."""
        try:
            ages = source_ages(shared)
            classes = {
                provider: len(provider_rates(shared, provider))
                for provider in ages
            }
            warn = stale_warn_epochs()
            for provider in metrics.record_market_sources(ages, classes, warn):
                if classes[provider] == 0:
                    log.warning(
                        "market source %s is absent: no class is priced "
                        "from it in epoch %d",
                        provider,
                        shared["epoch"],
                    )
                else:
                    log.warning(
                        "market source %s is stale: rates observed in epoch "
                        "%d, %d epochs ago (warning threshold %d)",
                        provider,
                        shared["source_epochs"][provider],
                        ages[provider],
                        warn,
                    )
        except Exception as exc:  # observability must not stop pricing
            log.warning("market source check failed: %s", exc)

    def _publisher_market(self, epoch, block, tempo, tao_usd) -> dict:
        """Freeze source observations once and preserve each source's epoch."""
        previous = self._last_market or self.shared_reader(epoch - 1) or {}
        epochs = {provider: epoch for provider in ("targon", "lium", "chutes")}
        try:
            raw_targon = fetch_targon_snapshot_rows()
        except Exception:
            raw_targon = previous.get("targon_raw") or {}
            if not raw_targon:
                raise RuntimeError(
                    "Targon unavailable and no retained raw snapshot"
                )
            epochs["targon"] = previous["source_epochs"]["targon"]
        # Rewarded classes only. A v1.4.x/v1.5.0 reader rebuilds the Targon
        # rows from ``targon_raw`` and rejects the whole object when a
        # retired class appears there and not in ``providers``.
        raw_targon = rewarded_only(raw_targon)
        if not raw_targon:
            raise RuntimeError("Targon has no row for a rewarded class")
        self._publisher_targon_raw = raw_targon
        targon = targon_fields(raw_targon)
        if self.chutes_feed is None:
            raise RuntimeError("publisher Chutes feed is not initialized")
        if previous.get("chutes_snapshot") is not None:
            self.chutes_feed.last = previous["chutes_snapshot"]
        chutes = self.chutes_feed.snapshot(block, tempo, tao_usd)
        if chutes_for_epoch(chutes, epoch) is None:
            raise RuntimeError(
                "no current or explicitly stale Chutes observation"
            )
        epochs["chutes"] = chutes["bucket"]
        cached_lium = load_lium_cache()
        lium_epoch = load_lium_cache_epoch()
        try:
            lium = fetch_lium_per_card_usd()
            save_lium_cache(lium, epoch)
        except Exception as exc:
            lium, epochs["lium"] = self._lium_fallback(
                epoch, previous, cached_lium, lium_epoch, exc
            )
        shared = build_market_snapshot(
            epoch,
            self._publisher_floors(),
            targon,
            lium,
            chutes,
            source_epochs=epochs,
            raw_targon=raw_targon,
        )
        self.hippius.put_json(MARKET_KEY, shared)
        return shared

    # The publisher writes v3 in its epoch-opening read, then reads back.

    def _publish_legacy_for_market(self, shared: dict) -> None:
        """Best-effort legacy feed refresh, never a v3 pricing dependency."""
        if (
            self.hippius is None
            or not self.config.is_publisher
            or self._delegated
        ):
            return
        try:
            self._publish_legacy(shared["floors"])
        except Exception as exc:  # match _publish_card/_publish_payout
            log.warning("legacy maximum feed refresh failed: %s", exc)

    def _publisher_maximums(self) -> dict[str, float]:
        raw = getattr(self, "_publisher_targon_raw", {})
        rates = _legacy_maximum_rows(raw) if raw else {}
        if not rates:
            raise RuntimeError(
                "no epoch-shared raw Targon Maximum for legacy feed"
            )
        return rates

    def _publish_legacy(
        self, floors: dict, publish_payout: bool = True
    ) -> None:
        """Legacy Maximum-only feed; never copy v1.4.0 pricing inputs."""
        self._publish_card(
            self.targon.card(),
            self._publisher_floors(),
            self._publisher_pricing(),
        )
        per_card = self._publisher_maximums()
        self._last_targon_payout = per_card
        if not publish_payout:
            return
        self._publish_payout(
            per_card,
            tao_usd=self.price_feed.last_tao_usd,
            alpha_to_tao=self.chain.spot_price() or None,
        )

    def _cache_published_chutes_snapshot(self) -> None:
        """Seed the last-good reference card across publisher restarts."""
        try:
            published = fetch_published_dashboard()
        except Exception:
            published = None
        if not isinstance(published, dict):
            return
        chutes = published.get("chutes_earnings")
        if (
            not isinstance(chutes, dict)
            or not isinstance(chutes.get("per_class_usd"), dict)
            or not chutes["per_class_usd"]
        ):
            return
        snapshot = dict(chutes)
        if snapshot.get("stale") is True:
            snapshot["stale"] = False
        self._last_chutes_snapshot = snapshot

    def _chutes_snapshot(
        self, block: int, tempo: int, tao_usd: float
    ) -> dict | None:
        if self.chutes_feed is None:
            return None
        if self._last_chutes_snapshot is None:
            self._cache_published_chutes_snapshot()
        result = self.chutes_feed.snapshot(block, tempo, tao_usd)
        if result is not None and result.get("per_class_usd"):
            self._last_chutes_snapshot = dict(result)
        return result

    def run_cycle(self) -> None:
        cfg = self.config

        miners = self.chain.metagraph(cfg.netuid)
        log.info("metagraph: %d neurons", len(miners))

        try:
            clusters = self.rancher.list_clusters()
            nodes_by_cluster = {
                self.rancher.cluster_id(c): self.rancher.list_nodes(
                    self.rancher.cluster_id(c)
                )
                for c in clusters
            }
        except RancherEvidenceError as exc:
            log.warning("skip cycle: rancher evidence outage: %s", exc)
            metrics.record_skip("rancher")
            return

        # v1.4.0 prices are resolved below from the epoch-shared raw market.
        # The publisher additionally calls _publish_legacy(), preserving v1.3
        # floor/card/switch semantics for validators not yet upgraded.
        # Price feed: live Taostats (cached on 429) + chain, else S3 snapshot.
        published_payout = fetch_published_payout()
        if published_payout:
            self.price_feed.seed_from_published(published_payout)
        tao_usd_fb: float | None = None
        alpha_to_tao_fb: float | None = None
        try:
            usd_per_alpha = self.price_feed.usd_per_alpha()
        except PriceFeedError as exc:
            # Fallback: try the owner's last-known price snapshot from S3
            # (payout.json carries tao_usd + alpha_to_tao). This lets a reader
            # validator keep scoring for one cycle when Taostats is down,
            # instead of skipping indefinitely and leaving stale weights.
            fallback = self._fallback_usd_per_alpha()
            if fallback is None:
                log.warning(
                    "skip cycle: price feed unavailable: %s (no S3 fallback)",
                    exc,
                )
                metrics.record_skip("price_feed")
                return
            usd_per_alpha, tao_usd_fb, alpha_to_tao_fb = fallback
            log.warning(
                "price feed down (%s) — using S3 fallback "
                "usd_per_alpha=%.6g tao_usd=%.2f alpha_to_tao=%.6g",
                exc,
                usd_per_alpha,
                tao_usd_fb,
                alpha_to_tao_fb,
            )
        log.info("usd_per_alpha=%.6g", usd_per_alpha)

        # Read on-chain emissions (alpha tokens paid per UID last epoch)
        chain_emissions = self.chain.emissions()
        if chain_emissions:
            for uid, em in sorted(chain_emissions.items()):
                if em > 0:
                    log.info(
                        "chain emission: UID %d = %.4f alpha/epoch", uid, em
                    )

        # Compute the emission pool (Targon-style): the total USD value of
        # alpha the subnet mints for miners per epoch, from on-chain data.
        # If the price feed was down and we used the S3 fallback, reuse that
        # tao_usd (don't re-fetch — it would fail again).
        if tao_usd_fb is not None:
            tao_usd = tao_usd_fb
        else:
            try:
                tao_usd = self.price_feed.tao_usd()
            except PriceFeedError:
                tao_usd = 0.0
        # The miner slot's part of the combined emission, from the live
        # emission weight vector (0.5 while miner and validator slots match).
        miner_share = self.chain.refresh_miner_emission_share(cfg.netuid)
        emission_pool_usd = self.chain.emission_pool_usd(tao_usd)
        log.info(
            "emission pool: $%.2f USD/epoch (miner_share=%.4f, alpha_out=%.4f TAO/blk, moving_price=%.8f, tao_usd=%.2f)",
            emission_pool_usd,
            miner_share,
            self.chain.alpha_out_emission(),
            self.chain.moving_price(),
            tao_usd,
        )
        self._record_emission_metrics(cfg.netuid)

        # Resolve once for the cycle: publisher reads shared inputs without
        # duplicate store reads, and the maximum-only v1 feed uses the same
        # provider observation provenance retained within this v3 epoch.
        epoch = self._current_epoch_from_chain()
        try:
            market = self.market_for_epoch(
                epoch, self._epoch(), self._tempo_from_chain(), tao_usd
            )
        except (RuntimeError, ValueError) as exc:
            metrics.record_skip("market")
            log.warning("skip cycle: pricing observation unavailable: %s", exc)
            return

        registered_hotkeys = {m.hotkey for m in miners}
        metagraph_clusters = [
            c for c in clusters if hotkey_of(c) in registered_hotkeys
        ]
        orphans = len(clusters) - len(metagraph_clusters)
        if orphans:
            log.info("dropping %d unbound/spoofed labeled clusters", orphans)

        inputs: list[MinerInput] = []
        for miner in miners:
            verdict = validate_miner(
                miner.hotkey,
                metagraph_clusters,
                nodes_by_cluster,
                self.rancher.cluster_id,
            )
            gpu_class, workers, breakdown = self._miner_gpu_posture(
                miner.hotkey,
                clusters,
                nodes_by_cluster,
                verdict.ready,
            )
            if verdict.ready:
                log.info(
                    "miner uid=%d ready: %s",
                    miner.uid,
                    ", ".join(
                        f"{count}x {klass} GPU"
                        for klass, count in sorted(breakdown.items())
                    )
                    or "no qualifying GPUs",
                )
            else:
                log.info(
                    "miner uid=%d NOT ready: %s",
                    miner.uid,
                    "; ".join(verdict.reasons),
                )
            # Cluster display name for the dashboard: the Rancher cluster
            # that carried this miner's kubetee.ai/hotkey binding.
            cluster_name = None
            bound = [
                c for c in metagraph_clusters if hotkey_of(c) == miner.hotkey
            ]
            if bound:
                cluster_name = bound[0].get("name")
            inputs.append(
                MinerInput(
                    uid=miner.uid,
                    hotkey=miner.hotkey,
                    ready=verdict.ready,
                    gpu_class=gpu_class,
                    gpu_workers=workers,
                    gpu_breakdown=tuple(sorted(breakdown.items())),
                    total_qualifying_workers=sum(breakdown.values()),
                    cluster_name=cluster_name,
                )
            )

        tempo = self._tempo_from_chain()
        try:
            effective_card = self.effective_market(market)
        except (RuntimeError, ValueError) as exc:
            metrics.record_skip("market")
            log.warning("skip cycle: shared market unusable: %s", exc)
            return
        floors = dict(market["floors"])
        pricing = {"targon": True, "lium": True, "chutes": True}
        card = self.targon.card()
        self._last_card = card
        self._last_floors = floors
        self._last_pricing = pricing
        log.info(
            "market prices=%s floors=%s source_epochs=%s",
            effective_card,
            floors,
            market["source_epochs"],
        )
        card_source, pricing_source, targon_age = (
            "published",
            "shared-three-provider-average-floor",
            0.0,
        )
        hours_per_epoch = (tempo * 12) / 3600.0
        suppliers: list[SupplierInput] = []
        price_problem: str | None = None
        if cfg.supplier_usd_per_day:
            price_problem = self._supplier_price_problem(
                emission_pool_usd, tao_usd, usd_per_alpha
            )
            if price_problem:
                log.warning(
                    "suppliers get no weight this cycle: %s", price_problem
                )
            else:
                suppliers = self._supplier_inputs(miners)
        try:
            scores = compute_weights(
                inputs,
                effective_card,
                usd_per_alpha,
                hours_per_epoch,
                cfg.owner_uid,
                emission_pool_usd,
                suppliers=suppliers,
            )
        except ValueError as exc:
            log.warning("skip cycle: scoring error: %s", exc)
            metrics.record_skip("scoring")
            return
        weights = scores.weights
        if cfg.supplier_usd_per_day and not all(
            math.isfinite(w) for w in weights.values()
        ):
            log.warning("skip cycle: a weight is not a finite number")
            metrics.record_skip("scoring")
            return

        usd = scores.miner_usd
        total_earned = sum(usd.values())
        supplier_usd = sum(scores.supplier_usd.values())
        owner_usd = max(0.0, emission_pool_usd - total_earned - supplier_usd)
        self._record_miner_pool(emission_pool_usd, total_earned, supplier_usd)
        supplier_rows: list[dict] = []
        if cfg.supplier_usd_per_day:
            supplier_rows = self._supplier_rows(
                suppliers, scores, miners, price_problem
            )
            self._report_suppliers(supplier_rows, scores)
        total_pool = emission_pool_usd
        parts = []
        for uid, amount in sorted(usd.items()):
            alpha_amount = amount / usd_per_alpha
            share = scores.miner_shares.get(uid, 0.0) * 100
            parts.append(
                f"uid={uid} ${amount:,.2f} -> {alpha_amount:,.4f} alpha ({share:.1f}%)"
            )
        log.info("miner payout: %s", "; ".join(parts) or "(none)")
        log.info(
            "total pool this epoch: $%s USD (miner earned $%s "
            "%s+ burned $%s)",
            f"{total_pool:,.2f}",
            f"{total_earned:,.2f}",
            (
                f"+ supplier targets ${supplier_usd:,.2f} "
                if supplier_rows
                else ""
            ),
            f"{owner_usd:,.2f}",
        )

        fleet_gpus: dict[str, int] = {}
        for inp in inputs:
            if inp.ready:
                for klass, count in inp.gpu_breakdown or (
                    (inp.gpu_class, inp.gpu_workers) if inp.gpu_class else ()
                ):
                    fleet_gpus[str(klass)] = fleet_gpus.get(
                        str(klass), 0
                    ) + int(count)
        if fleet_gpus:
            log.info(
                "GPU inventory this cycle: %s",
                ", ".join(
                    f"{count}x {klass}"
                    for klass, count in sorted(fleet_gpus.items())
                ),
            )
        log.info(
            "weights: earning=%d burned=%.4f %s",
            sum(1 for i in inputs if i.ready),
            scores.owner_weight,
            {u: round(w, 4) for u, w in sorted(weights.items())},
        )
        if not weights:
            log.warning("skip cycle: no weight vector produced")
            metrics.record_skip("scoring")
            return

        # The share prices the whole pool: never set weights from the 0.5
        # default before a good read, nor from a read past the age bound.
        usable, why = self.chain.emission_vector_usable()
        if not usable:
            log.warning("skip cycle: no set_weights: %s", why)
            metrics.record_skip("emission_vector")
            return

        weights = self._pad_to_metagraph(weights, miners)
        if self.dry_run:
            log.info("dry-run: would set_weights on %d uids", len(weights))
        else:
            self._set_weights_once_per_epoch(weights)

        metrics.record_cycle(
            earning=sum(1 for i in inputs if i.ready),
            weights=weights,
            owner_weight=scores.owner_weight,
            usd_per_alpha=usd_per_alpha,
            effective_card=effective_card,
            pricing_source=pricing_source,
            card_source=card_source,
            targon_age_seconds=targon_age,
        )

        if self.hippius is not None:
            snapshot = {
                "epoch": self._current_epoch_from_chain(),
                "block": self._epoch(),
                "tempo": tempo,
                "hours_per_epoch": hours_per_epoch,
                "usd_per_alpha": usd_per_alpha,
                "targon_raw": self._last_market.get("targon_raw", {}),
                "market_source_epochs": market["source_epochs"],
                "market_chutes": market["chutes_snapshot"],
                "chutes_earnings": self._chutes_snapshot(
                    self._epoch(), tempo, tao_usd
                ),
                "card": rewarded_only(card),
                "floors": floors or {},
                "effective_card": effective_card,
                "targon_payout": provider_rates(market, "targon"),
                "lium_payout": provider_rates(market, "lium"),
                "lium_pricing": bool(pricing.get("lium", False)),
                "targon_pricing": bool(pricing.get("targon", True)),
                "chain_emissions": chain_emissions,
                "pricing_source": pricing_source,
                "card_source": card_source,
                "miner_usd": round(total_earned, 2),
                "owner_usd": round(owner_usd, 2),
                "total_pool_usd": round(total_pool, 2),
                "fleet_gpus": fleet_gpus,
                "miners": [
                    {
                        "uid": inp.uid,
                        "cluster_name": inp.cluster_name,
                        "ready": bool(inp.ready),
                        "gpus": [
                            list(x) for x in sorted(inp.gpu_breakdown or ())
                        ],
                        "usd": round(
                            sum(
                                effective_card.get(k, 0.0) * int(c)
                                for k, c in sorted(inp.gpu_breakdown or ())
                            )
                            * hours_per_epoch,
                            2,
                        ),
                        "alpha": round(
                            (
                                sum(
                                    effective_card.get(k, 0.0) * int(c)
                                    for k, c in sorted(inp.gpu_breakdown or ())
                                )
                                * hours_per_epoch
                                / usd_per_alpha
                                if usd_per_alpha > 0
                                else 0.0
                            ),
                            4,
                        ),
                        "share": round(
                            (
                                sum(
                                    effective_card.get(k, 0.0) * int(c)
                                    for k, c in sorted(inp.gpu_breakdown or ())
                                )
                                * hours_per_epoch
                                / total_pool
                                * 100
                                if total_pool > 0
                                else 0.0
                            ),
                            1,
                        ),
                    }
                    for inp in inputs
                    if inp.ready
                ],
            }
            if supplier_rows:
                # Never in "miners": those rows are GPU capacity.
                snapshot["suppliers"] = [
                    {**row, "target_usd": round(row["target_usd"], 4)}
                    for row in supplier_rows
                ]
                snapshot["supplier_target_usd"] = round(supplier_usd, 4)
            try:
                _dashboard.publish_dashboard(self.hippius, snapshot)
            except Exception as exc:  # noqa: BLE001
                log.warning("dashboard publish failed: %s", exc)

    def _record_emission_metrics(self, netuid: int) -> None:
        """Export the vector read, the share in use and MinerBurned."""
        try:
            metrics.record_emission_vector(
                self.chain.last_emission_read,
                self.chain.miner_emission_share,
                self.chain.emission_vector,
                changes=self.chain.last_vector_changes,
                parts_deviation=self.chain.last_parts_deviation,
            )
            miner_burned = self.chain.miner_burned(netuid)
            metrics.record_miner_burned(miner_burned)
            pool_metagraph = self.chain.miner_pool_alpha()
            pool_vector = self.chain.vector_miner_pool_alpha()
            metrics.record_pool_crosscheck(pool_metagraph, pool_vector)
            vector = self.chain.emission_vector
            slots = (
                " ".join(f"{k}={v:.6f}" for k, v in vector.slots.items())
                if vector
                else "n/a"
            )
            log.info(
                "emission vector: read=%s %s gamma=%s gamma_total=%s "
                "miner_burned=%s pool_alpha metagraph=%s vector=%s "
                "(crosscheck=%+.4f)",
                self.chain.last_emission_read,
                slots,
                (
                    {t: round(v, 6) for t, v in vector.gamma_shares.items()}
                    if vector
                    else "n/a"
                ),
                f"{vector.gamma_total:.6f}" if vector else "n/a",
                (
                    f"{miner_burned:.4f}"
                    if isinstance(miner_burned, float)
                    else "n/a"
                ),
                (
                    f"{pool_metagraph:.4f}"
                    if isinstance(pool_metagraph, float)
                    else "n/a"
                ),
                (
                    f"{pool_vector:.4f}"
                    if isinstance(pool_vector, float)
                    else "n/a"
                ),
                metrics.pool_crosscheck_ratio(pool_metagraph, pool_vector),
            )
        except Exception as exc:  # noqa: BLE001 - metrics never break a cycle
            log.debug("emission metrics not recorded: %s", exc)

    def _record_miner_pool(
        self, pool_usd: float, owed_usd: float, supplier_usd: float = 0.0
    ) -> None:
        """Export the miner pool, the USD owed and their ratio."""
        try:
            priced = self.chain.last_pool_priced is True
            metrics.record_miner_pool(
                pool_usd, owed_usd, priced, supplier_usd=supplier_usd
            )
            log.info(
                "miner pool: owed $%.2f of $%.2f (underpayment_ratio=%.4f)",
                owed_usd,
                pool_usd,
                metrics.underpayment_ratio(
                    owed_usd + supplier_usd, pool_usd, priced
                ),
            )
        except Exception as exc:  # noqa: BLE001 - metrics never break a cycle
            log.debug("miner pool metrics not recorded: %s", exc)

    def _resolve_card(
        self,
    ) -> tuple[
        dict[str, float],
        dict[str, float] | None,
        dict[str, bool],
        str,
    ]:
        if self.hippius is not None:
            card = self.targon.card()
            floors = self._publisher_floors()
            pricing = self._publisher_pricing()
            self._publish_card(card, floors, pricing)
            return card, floors, pricing, "published"
        card, floors, pricing, source = resolve_card(
            self._read_published_card,
            (self._last_card, self._last_floors, self._last_pricing),
        )
        return card, floors, pricing, source

    def _publisher_pricing(self) -> dict[str, bool]:
        """The owner's pricing switches to publish (v1.3.3).

        PRESERVES the currently published `pricing` object when it parses:
        the owner flips the switches by editing price-card.json in S3
        (scripts/set_pricing_flags.py), and the validator must not clobber
        that deliberate act on its next re-publish. Only when the
        published object is unreadable (or predates v1.3.3) do we fall
        back to the defaults (targon on, lium off) — matching what every
        reader computes for the same card.
        """
        try:
            published = self._read_published_card()
            from price_card import parse_price_card

            parsed = parse_price_card(published)
            if parsed is not None:
                return parsed[2]
        except Exception:  # noqa: BLE001 - unreadable => defaults
            pass
        return dict(DEFAULT_PRICING)

    def _publisher_floors(self) -> dict[str, float] | None:
        """The owner's manual per-class floors, in the published card.

        Defaults to exactly `DEFAULT_FLOOR_FRAC x card` per class (the
        v1.2.0 floor) so the published card's floors never diverge from
        what a still-on-v1.2.0 validator computes on its own — the
        transition contract. The owner overrides per class via
        KUBETEE_GPU_USD_FLOOR_PRICES once every validator runs v1.3.0.
        """
        card = self.targon.card()
        override = self.config.usd_floor_override
        floors: dict[str, float] = {}
        for klass, price in card.items():
            if klass in override and override[klass] > 0:
                floors[klass] = float(override[klass])
            else:
                floors[klass] = round(price * DEFAULT_FLOOR_FRAC, 4)
        return floors

    def _read_published_card(self) -> dict | None:
        store = self.hippius or HippiusStore("", "")
        return store.get_json(DEFAULT_CARD_KEY)

    def _fallback_usd_per_alpha(self) -> tuple[float, float, float] | None:
        """S3 fallback for the price feed: read the owner's last payout.json.

        Returns (usd_per_alpha, tao_usd, alpha_to_tao) from the published
        snapshot, or None if the snapshot is unavailable / missing the
        price fields. Used when the live Taostats feed is down — one cycle
        stale, strictly better than skipping and leaving stale weights.
        """
        published = fetch_published_payout()
        if published:
            self.price_feed.seed_from_published(published)
        tao_usd = self.price_feed.last_tao_usd
        if tao_usd is None and published:
            tao_usd = self.price_feed.tao_usd_from_published(published)
        alpha_to_tao_raw = (
            published.get("alpha_to_tao")
            if isinstance(published, dict)
            else None
        )
        alpha_to_tao = (
            float(alpha_to_tao_raw)
            if isinstance(alpha_to_tao_raw, (int, float))
            and alpha_to_tao_raw > 0
            else None
        )
        if alpha_to_tao is None:
            spot = self.chain.spot_price()
            alpha_to_tao = spot if spot and spot > 0 else None
        if tao_usd is None or alpha_to_tao is None:
            return None
        return (
            float(tao_usd) * float(alpha_to_tao),
            float(tao_usd),
            float(alpha_to_tao),
        )

    def _publish_card(
        self,
        card: dict[str, float],
        floors: dict[str, float] | None = None,
        pricing: dict[str, bool] | None = None,
    ) -> None:
        if self.dry_run:
            log.info("dry-run: skip publish price-card %s", card)
            return
        try:
            self.hippius.put_json(
                DEFAULT_CARD_KEY,
                # Rewarded classes only: no Hopper entry is published. A
                # v1.3.x reader fills an omitted class from its own card.
                build_price_card(
                    epoch=self._epoch(),
                    usd_per_gpu_hour=rewarded_only(card),
                    floors=rewarded_only(floors),
                    pricing=pricing,
                ),
            )
            metrics.record_publish("price-card", True)
        except HippiusError as exc:
            metrics.record_publish("price-card", False)
            log.warning("publish price-card failed: %s", exc)

    def _targon_card(self) -> tuple[dict[str, float], str, float]:
        per_card, pricing_source = self.targon.resolve_per_card_usd()
        self._last_targon_payout = per_card
        # NOTE: payout publish is deferred to run_cycle after tao_usd +
        # alpha_to_tao are known (they're included in the snapshot so
        # readers can fall back to them when Taostats is down).
        effective, _ = self.targon.effective_card()
        return effective, pricing_source, 0.0

    def _publish_payout(
        self,
        per_card: dict[str, float],
        tao_usd: float | None = None,
        alpha_to_tao: float | None = None,
    ) -> None:
        if self.dry_run:
            log.info("dry-run: skip publish payout %s", per_card)
            return
        payload: dict = {
            # v1 compatibility: this key has always carried the block epoch.
            # Only new market.json uses block // tempo as its consensus epoch.
            "epoch": self._epoch(),
            "per_card_usd": {
                k: float(v) for k, v in rewarded_only(per_card).items()
            },
            "published_at": time.time(),
            "source": "https://stats.targon.com/api/miners",
            "version": 1,
        }
        # Include the price snapshot so reader validators can fall back to
        # these when Taostats is down (one cycle stale, strictly better than
        # skipping and leaving stale weights on chain indefinitely).
        if tao_usd is not None and tao_usd > 0:
            payload["tao_usd"] = float(tao_usd)
        if alpha_to_tao is not None and alpha_to_tao > 0:
            payload["alpha_to_tao"] = float(alpha_to_tao)
        try:
            self.hippius.put_json(DEFAULT_PAYOUT_KEY, payload)
            metrics.record_publish("payout", True)
        except HippiusError as exc:
            metrics.record_publish("payout", False)
            log.warning("publish payout failed: %s", exc)

    def _miner_gpu_breakdown(
        self,
        hotkey: str,
        clusters,
        nodes_by_cluster,
    ) -> dict[str, int]:
        """{gpu_class: total GPU count}, summed per qualifying node per class.

        Only GPUs of a rewarded class, on nodes with VFIO passthrough and a
        Kata confidential runtime, qualify, for every miner alike.
        """
        bound = [c for c in clusters if hotkey_of(c) == hotkey]
        if not bound:
            return {}
        cid = self.rancher.cluster_id(bound[0])
        breakdown: dict[str, int] = {}
        for node in nodes_by_cluster.get(cid, []):
            p = node_posture(node)
            if not (
                scored_worker(p) and p.ready and p.schedulable and p.gpu_class
            ):
                continue
            labels = node.get("labels") or {}
            raw = labels.get("nvidia.com/gpu.count")
            if raw is None:
                count = 8
            else:
                try:
                    count = max(0, int(str(raw)))
                except (TypeError, ValueError):
                    count = 0
            if count < 8:
                continue
            if p.gpu_class not in GPU_TYPES:
                # Not a rewarded class (Hopper since v1.6.0): never counted.
                continue
            if p.vm_passthrough and p.kata_confidential_runtime:
                breakdown[p.gpu_class] = breakdown.get(p.gpu_class, 0) + count
        return breakdown

    def _miner_gpu_posture(
        self,
        hotkey: str,
        clusters,
        nodes_by_cluster,
        ready: bool,
    ) -> tuple[str | None, int, dict[str, int]]:
        """Dominant (highest-value) gpu class + its GPU count + per-class counts."""
        if not ready:
            return None, 0, {}
        breakdown = self._miner_gpu_breakdown(
            hotkey, clusters, nodes_by_cluster
        )
        if not breakdown:
            return None, 0, breakdown
        order = {"B300": 2, "B200": 1, "RTX6000": 0}
        dominant = max(
            breakdown, key=lambda k: (breakdown[k], order.get(k, -1))
        )
        return dominant, breakdown[dominant], breakdown

    def _pad_to_metagraph(
        self, weights: dict[int, float], miners
    ) -> dict[int, float]:
        return {m.uid: weights.get(m.uid, 0.0) for m in miners}

    def _epoch(self) -> int:
        try:
            return int(self.chain._subtensor.block)
        except Exception:  # noqa: BLE001
            return 0

    def _epoch_progress(self) -> tuple[int, int, int] | None:
        try:
            return self.chain.epoch_progress(self.config.netuid)
        except Exception:  # noqa: BLE001
            return None

    def _tempo_from_chain(self) -> int:
        progress = self._epoch_progress()
        if progress and progress[0]:
            return int(progress[0])
        return 360

    def _current_epoch_from_chain(self) -> int:
        tempo = self._tempo_from_chain()
        block = self._epoch()
        return block // tempo if tempo > 0 else 0

    def _set_weights_once_per_epoch(self, weights: dict[int, float]) -> None:
        tempo = self._tempo_from_chain()
        block = self._epoch()
        current_epoch = block // tempo
        if self._last_submitted_epoch >= current_epoch:
            log.info(
                "epoch %d: already attempted this epoch; not submitting",
                current_epoch,
            )
            return

        # Wait for the chain's weights_rate_limit cooldown before attempting.
        rate_limit = 100
        try:
            rl = self.chain.weights_rate_limit(self.config.netuid)
            if rl is not None:
                rate_limit = rl
        except Exception:
            pass

        blocks_since = block - (self._last_set_block or 0)
        if self._last_set_block is not None and blocks_since < rate_limit:
            remaining = rate_limit - blocks_since
            log.info(
                "epoch %d: cooldown %d/%d blocks (wait %d more ~%ds); skipping",
                current_epoch,
                blocks_since,
                rate_limit,
                remaining,
                remaining * 12,
            )
            return

        try:
            log.info(
                "epoch %d boundary (block=%d tempo=%d rate_limit=%d) -> set_weights",
                current_epoch,
                block,
                tempo,
                rate_limit,
            )
            self.chain.set_weights(self.config.netuid, weights)
            self._last_submitted_epoch = current_epoch
            self._last_set_block = block
            log.info(
                "set_weights OK (epoch %d, block %d)", current_epoch, block
            )
        except Exception as exc:
            # Do NOT advance _last_submitted_epoch on rejection: the next cycle
            # should retry within the same epoch if the rate limit allows.
            log.warning(
                "set_weights rejected for epoch %d (will retry): %s",
                current_epoch,
                exc,
            )
            metrics.record_skip("set_weights")

    def _log_chain_hyperparams(self) -> None:
        hyperparams = self.chain.hyperparams(self.config.netuid)
        if not hyperparams:
            log.info("hyperparams: not available")
            return
        for name, value in sorted(hyperparams.items()):
            log.info("hyperparameter %-32s = %s", name, value)

    def run_forever(self) -> None:
        log.info(
            "validator start netuid=%d network=%s endpoint=%s publisher=%s dry_run=%s owner_uid=%d",
            self.config.netuid,
            self.config.network,
            self.chain.endpoint,
            self.config.is_publisher,
            self.dry_run,
            self.config.owner_uid,
        )
        self._log_chain_hyperparams()
        if self.hippius is not None:
            log.info("publishing startup banner to dashboard")
            _, pricing_source = self.targon.resolve_per_card_usd()
            try:
                _dashboard.publish_dashboard(
                    self.hippius,
                    {
                        "epoch": 0,
                        "block": 0,
                        "tempo": 360,
                        "usd_per_alpha": 0.0,
                        "card": rewarded_only(self.targon.card()),
                        "effective_card": {},
                        "targon_payout": {},
                        "chutes_earnings": self._last_chutes_snapshot,
                        "pricing_source": pricing_source,
                        "card_source": "starting",
                        "miner_usd": 0.0,
                        "owner_usd": 0.0,
                        "total_pool_usd": 0.0,
                        "fleet_gpus": {},
                        "miners": [],
                    },
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("startup dashboard publish failed: %s", exc)
        while True:
            started = time.monotonic()
            watchdog = cycle_watchdog.start_stall_watchdog(
                started, timeout_seconds=900
            )
            try:
                self.run_cycle()
            except KeyboardInterrupt:
                raise
            except Exception:  # noqa: BLE001
                log.error(
                    "unexpected cycle error:\n%s", traceback.format_exc()
                )
                metrics.record_skip("unexpected")
            except BaseException:
                watchdog.set()
                raise
            else:
                metrics.record_cycle_completed()
            finally:
                watchdog.set()
            if self.once:
                log.info("--once: single cycle done")
                return
            elapsed = time.monotonic() - started
            time.sleep(max(0.0, self.config.cycle_seconds - elapsed))


def main() -> int:
    config = load_validated_config()
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    once = os.environ.get("ONCE", "").strip().lower() in {"1", "true", "yes"}
    if config.is_publisher and not config.hippius_secret_key:
        print(
            "ERROR publisher needs KUBETEE_HIPPIUS_SECRET_KEY", file=sys.stderr
        )
        return 2
    metrics.start_metrics_server(config.metrics_port)

    # Start the hotkey-authenticated Rancher proxy on the subnet-owner
    # instance only (RANCHER_URL + RANCHER_BEARER_TOKEN both set). Reader
    # validators skip this entirely — they point RANCHER_URL at the proxy.
    if config.rancher_url and config.rancher_token:
        import rancher_proxy

        proxy_chain = ChainState(
            config.network, config.endpoint, config.hotkey_seed
        )
        proxy_rancher = RancherClient(
            config
        )  # owner path — token set, no keypair needed
        proxy_port = int(os.environ.get("KUBETEE_PROXY_PORT", "9101"))
        threading.Thread(
            target=rancher_proxy.start_proxy_server,
            args=(proxy_port, proxy_chain, proxy_rancher, config.netuid, log),
            daemon=True,
        ).start()
        log.info("rancher proxy started on port %d", proxy_port)

    validator = Validator(config, dry_run=dry_run, once=once)
    try:
        validator.check_suppliers()
    except ConfigError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    validator.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
