"""On-chain state: hotkey-seed wallet, metagraph read, and set_weights.

Only the hotkey is ever derived — the validator never touches a coldkey or a
keyfile. The seed-derived sr25519 Keypair satisfies the SDK's Signer protocol,
so it is passed directly as the wallet.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import bittensor as bt
from bittensor.keyfiles import Keypair
from bittensor.sp_core import CRYPTO_SR25519

log = logging.getLogger("validator")


@dataclass(frozen=True)
class Miner:
    """A metagraph neuron, reduced to what scoring needs."""

    uid: int
    hotkey: str
    is_validator: bool


def derive_hotkey_keypair(seed: str) -> Keypair:
    """Derive the validator hotkey keypair from a seed (mnemonic or hex)."""
    seed = seed.strip()
    if not seed:
        raise ValueError("VALIDATOR_HOTKEY_SEED is empty")
    if seed.startswith("0x"):
        return Keypair.create_from_seed(
            bytes.fromhex(seed[2:]), CRYPTO_SR25519
        )
    return Keypair.create_from_mnemonic(seed, CRYPTO_SR25519)


class ChainState:
    """Thin wrapper over the official bittensor SDK (subtensor v493)."""

    def __init__(self, network: str, endpoint: str, hotkey_seed: str) -> None:
        network = (network or "finney").strip()
        self._subtensor = bt.Subtensor(endpoint or network)
        self._keypair = derive_hotkey_keypair(hotkey_seed)
        self._last_metagraph = None

    @property
    def endpoint(self) -> str:
        """Resolved websocket URL the SDK is actually using."""
        return self._subtensor.endpoint

    @property
    def hotkey_ss58(self) -> str:
        return self._keypair.ss58_address

    @property
    def keypair(self):
        """The validator's sr25519 keypair (used for set_weights + proxy auth)."""
        return self._keypair

    def metagraph(self, netuid: int) -> list[Miner]:
        """Read the subnet metagraph as a list of miners keyed by uid."""
        graph = self._subtensor.subnets.metagraph(netuid, commitments=False)
        if graph is None:
            raise RuntimeError(f"no metagraph for netuid {netuid}")
        # Cache the raw metagraph for emission/price reads
        self._last_metagraph = graph
        miners: list[Miner] = []
        for neuron in getattr(graph, "neurons", []):
            miners.append(
                Miner(
                    uid=int(neuron.uid),
                    hotkey=str(neuron.hotkey),
                    is_validator=bool(
                        getattr(neuron, "validator_permit", False)
                    ),
                )
            )
        return miners

    def emissions(self) -> dict[int, float]:
        """On-chain emission per UID (alpha tokens, from last epoch)."""
        mg = self._last_metagraph
        if mg is None:
            return {}
        neurons = getattr(mg, "neurons", None)
        if neurons:
            out: dict[int, float] = {}
            for neuron in neurons:
                em = getattr(neuron, "emission", None)
                amount = getattr(em, "amount", em)
                try:
                    value = float(amount) if amount else 0.0
                except (TypeError, ValueError):
                    value = 0.0
                out[int(neuron.uid)] = value
            return out
        raw = getattr(mg, "raw", None) or {}
        raw_em = raw.get("emission", [])
        return {
            uid: float(em) / 1e9 if em else 0.0
            for uid, em in enumerate(raw_em)
        }

    def alpha_out_emission(self) -> float:
        """Alpha minted per block for the subnet (in TAO, from chain storage)."""
        mg = getattr(self, "_last_metagraph", None)
        if mg is None or not hasattr(mg, "raw") or not mg.raw:
            return 0.0
        raw = mg.raw.get("alpha_out_emission", 0)
        return float(raw) / 1e9 if raw else 0.0

    def moving_price(self) -> float:
        """On-chain EMA alpha->TAO price (from metagraph)."""
        mg = getattr(self, "_last_metagraph", None)
        if mg is None:
            return 0.0
        return float(getattr(mg, "moving_price", 0.0) or 0.0)

    def spot_price(self) -> float:
        """On-chain spot alpha->TAO price from the metagraph."""
        mg = getattr(self, "_last_metagraph", None)
        if mg is None:
            return 0.0
        return float(getattr(mg, "price", 0.0) or 0.0)

    # The metagraph's emission[] array stores the COMBINED per-UID emission
    # (server/miner incentive + validator dividends) — see the pallet's
    # persist_netuid_epoch_terms(), which inserts Emission::<T> from
    # combined_emission. Miners draw only on the miner slot of the subnet's
    # emission weight vector [burn, recycle, owner, validator, miner], and
    # validators, root included, on its validator slot (run_coinbase.rs:
    # share(EmissionIndex::Miner) / share(EmissionIndex::Validator)). Burn,
    # recycle, the owner cut and gamma shares never reach emission[]. The
    # miner-accessible pool is therefore the miner slot's part of the
    # combined emission, miner / (validator + miner), read from the live
    # vector every cycle. Equal slots (SN90's 41/41) give 0.5, the value
    # used until the first successful read. Summing the combined array
    # without this factor gives a pool ~2x what miners can receive and
    # halves every weight (2026-09-15 incident); a stale 0.5 after the owner
    # moves part of the miner slot to gamma shares underpays every miner.
    DEFAULT_MINER_EMISSION_SHARE = 0.5
    _miner_emission_share = DEFAULT_MINER_EMISSION_SHARE

    @property
    def miner_emission_share(self) -> float:
        """Miner slot / (validator + miner slots), as last read."""
        return self._miner_emission_share

    def refresh_miner_emission_share(self, netuid: int) -> float:
        """Re-read the miner part of the combined emission from the chain.

        A failed or unusable read keeps the last good value (0.5 before the
        first read), so one RPC error cannot swing every payout. The epoch
        right after a vector change is priced with the previous epoch's
        combined emission and the new split; later epochs are exact.
        """
        try:
            info = self._subtensor.subnets.subnet_emission_weights(netuid)
        except Exception as exc:  # noqa: BLE001 - keep the last good share
            log.warning(
                "emission weights read failed, keeping miner share %.4f: %s",
                self._miner_emission_share,
                exc,
            )
            return self._miner_emission_share
        weights = list(getattr(info, "weights", None) or ())
        if len(weights) < 5:
            log.warning(
                "no emission weight vector for netuid %d, keeping %.4f",
                netuid,
                self._miner_emission_share,
            )
            return self._miner_emission_share
        validator, miner = int(weights[3]), int(weights[4])
        if validator + miner <= 0:
            log.warning(
                "emission vector for netuid %d has no validator or miner "
                "slot, keeping %.4f",
                netuid,
                self._miner_emission_share,
            )
            return self._miner_emission_share
        self._miner_emission_share = miner / (validator + miner)
        return self._miner_emission_share

    def emission_pool_usd(self, tao_usd: float) -> float:
        """Miner-accessible USD emission pool per epoch (on-chain).

        Uses the actual emission[] array from the metagraph (the real alpha
        paid last epoch), not the EMA-based Targon formula which is near-zero
        for new subnets.

        pool_usd = total_emission_alpha × miner_share × tao_usd × spot_price
        """
        emissions = self.emissions()
        if not emissions:
            return 1.0
        total_alpha = sum(emissions.values())
        spot = self.spot_price()
        if total_alpha <= 0 or spot <= 0 or tao_usd <= 0:
            return 1.0
        return total_alpha * self._miner_emission_share * tao_usd * spot

    def tao_usd_price(self) -> dict | None:
        """Mainnet TAO/USD oracle state, including the chain-accepted price.

        The SDK reads a consistent block and decodes gamma units. Consumers
        should use accepted_usd, not feed_usd: an upward raw feed is limited
        to 66 ppm per block by the chain before mints accept it.
        """
        try:
            state = self._subtensor.gamma.tao_usd_price()
        except Exception:  # noqa: BLE001 - caller falls back to market feeds
            return None
        return state if isinstance(state, dict) else None

    def hyperparams(self, netuid: int) -> dict | None:
        """Subnet hyperparameters as a flat name -> value map, or None."""
        try:
            raw = self._subtensor.subnets.subnet_hyperparameters(netuid)
        except Exception:  # noqa: BLE001 - best-effort read
            return None
        if not isinstance(raw, dict):
            return None
        out: dict[str, object] = {}
        for key, value in raw.items():
            if (
                isinstance(value, (int, float, str, bool))
                and value is not None
            ):
                out[str(key)] = value
        return out

    def tempo(self, netuid: int) -> int | None:
        """Subnet epoch length in blocks, if available."""
        progress = self.epoch_progress(netuid)
        if progress:
            return progress[0]
        return None

    def weights_rate_limit(self, netuid: int) -> int | None:
        """Blocks a validator must wait between set_weights calls."""
        try:
            value = self._subtensor.hyperparameters.weights_rate_limit(netuid)
        except Exception:  # noqa: BLE001 - fall back to the flat map
            hyperparams = self.hyperparams(netuid)
            value = (hyperparams or {}).get("weights_rate_limit")
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
        return None

    def epoch_progress(self, netuid: int) -> tuple[int, int, int] | None:
        """Epoch state: (tempo, blocks_since_last_step, blocks_until_next_epoch)."""
        mg = self._last_metagraph
        if mg is not None:
            tempo = getattr(mg, "tempo", None)
            since = getattr(mg, "blocks_since_last_step", None)
            if isinstance(tempo, (int, float)) and tempo > 0:
                tempo_i = int(tempo)
                since_i = int(since) if isinstance(since, (int, float)) else 0
                return tempo_i, since_i, max(tempo_i - since_i, 0)
        hyperparams = self.hyperparams(netuid)
        if not hyperparams:
            return None
        tempo = None
        for attr in ("tempo", "blocks_per_epoch", "epoch_length"):
            v = hyperparams.get(attr)
            if isinstance(v, (int, float)):
                tempo = int(v)
                break
        since = None
        for attr in (
            "blocks_since_last_step",
            "blocks_since_last_epoch",
            "steps_since_last_epoch",
        ):
            v = hyperparams.get(attr)
            if isinstance(v, (int, float)):
                since = int(v)
                break
        until = None
        for attr in ("blocks_until_next_epoch", "blocks_until_epoch"):
            v = hyperparams.get(attr)
            if isinstance(v, (int, float)):
                until = int(v)
                break
        if tempo is None:
            return None
        if until is None and since is not None:
            until = max(tempo - since, 0)
        return tempo, since, until

    def set_weights(
        self, netuid: int, weights_by_uid: dict[int, float]
    ) -> None:
        """Set on-chain weights, signed by the hotkey keypair."""
        if not weights_by_uid:
            raise ValueError("weights_by_uid must not be empty")
        # Use this instance's endpoint. bt.set_weights() defaults to
        # network="finney" and opens a *second* client on the public pool,
        # ignoring SUBTENSOR_ENDPOINT (readers with a private Finney node
        # then hit entrypoint-finney / lite.chain / lite.sub.latent.to).
        result = self._subtensor.execute(
            bt.SetWeights(netuid=netuid, weights=weights_by_uid),
            self._keypair,
            retries=2,
        )
        result.raise_for_failure()
