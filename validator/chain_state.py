"""On-chain state: hotkey-seed wallet, metagraph read, and set_weights.

Only the hotkey is ever derived — the validator never touches a coldkey or a
keyfile. The seed-derived sr25519 Keypair satisfies the SDK's Signer protocol,
so it is passed directly as the wallet.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import bittensor as bt
from bittensor.keyfiles import Keypair
from bittensor.sp_core import CRYPTO_SR25519, encode_ss58

log = logging.getLogger("validator")

# Emission weight vector parts are u64 parts of u64::MAX, in slot order.
U64_MAX = 2**64 - 1
SLOT_NAMES = ("burn", "recycle", "owner", "validator", "miner")
# MinerBurned is a U96F32 fixed-point value: 32 fractional bits.
_U96F32_ONE = 2**32
# What an account-valued storage map returns for a key it does not hold.
_ZERO_ACCOUNT = encode_ss58(bytes(32))


@dataclass(frozen=True)
class Miner:
    """A metagraph neuron, reduced to what scoring needs."""

    uid: int
    hotkey: str
    is_validator: bool
    coldkey: str = ""


@dataclass(frozen=True)
class EmissionVector:
    """The subnet's live emission split, in exact u64 parts of u64::MAX.

    ``parts`` maps each of the five slots to its parts; ``gamma_parts`` maps
    each gamma target netuid to its parts. The chain only accepts a vector
    whose five slots and gamma shares sum to exactly u64::MAX
    (emission_weights.rs, EmissionWeightsDoNotSumToOne), so ``sums_to_one``
    false means the read itself is wrong. ``last_change_block`` is the
    chain's record of the owner's last change (0 = never), when the SDK
    gives it.
    """

    parts: dict[str, int]
    gamma_parts: dict[int, int]
    last_change_block: int | None = None

    @property
    def parts_sum(self) -> int:
        return sum(self.parts.values()) + sum(self.gamma_parts.values())

    @property
    def sums_to_one(self) -> bool:
        return self.parts_sum == U64_MAX

    @property
    def slots(self) -> dict[str, float]:
        """Each slot as a share of the subnet's emission (0..1)."""
        return {name: part / U64_MAX for name, part in self.parts.items()}

    @property
    def gamma_shares(self) -> dict[int, float]:
        """Each gamma target's share of the subnet's emission (0..1)."""
        return {t: part / U64_MAX for t, part in self.gamma_parts.items()}

    @property
    def gamma_total(self) -> float:
        return sum(self.gamma_parts.values()) / U64_MAX

    def changes_from(self, previous: "EmissionVector | None") -> list[str]:
        """Slots whose parts differ from ``previous`` (``gamma`` for any
        gamma share), in slot order; empty for the first read."""
        if previous is None:
            return []
        changed = [
            name
            for name in SLOT_NAMES
            if self.parts.get(name) != previous.parts.get(name)
        ]
        if self.gamma_parts != previous.gamma_parts:
            changed.append("gamma")
        return changed


def _vector_from_info(info, weights: list[int]) -> EmissionVector:
    parts = {name: int(part) for name, part in zip(SLOT_NAMES, weights)}
    raw_gamma = getattr(info, "gamma_shares", None)
    gamma: dict[int, int] = {}
    if isinstance(raw_gamma, dict):
        for target, part in raw_gamma.items():
            gamma[int(target)] = int(part)
    last_change = getattr(info, "last_change_block", None)
    return EmissionVector(
        parts=parts,
        gamma_parts=gamma,
        last_change_block=(
            int(last_change)
            if isinstance(last_change, int)
            and not isinstance(last_change, bool)
            else None
        ),
    )


def decode_miner_burned(raw) -> float | None:
    """Decode a ``MinerBurned`` storage value (U96F32) to a 0..1 ratio.

    The SDK returns the fixed-point value as ``{"bits": n}``; a bare integer
    is read as the same bits. Anything outside 0..1 is a decode error.
    """
    if isinstance(raw, dict):
        raw = raw.get("bits")
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        value = raw / _U96F32_ONE
    elif isinstance(raw, float):
        value = raw
    else:
        return None
    if not 0.0 <= value <= 1.0:
        return None
    return value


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
    """Thin wrapper over the official bittensor SDK (bittensor 11.3.16, subtensor v601)."""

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
                    coldkey=str(getattr(neuron, "coldkey", "") or ""),
                )
            )
        return miners

    @property
    def owner_hotkey(self) -> str | None:
        """The subnet owner's hotkey, from the last metagraph read."""
        value = getattr(self._last_metagraph, "owner_hotkey", None)
        return str(value) if value else None

    @property
    def owner_coldkey(self) -> str | None:
        """The subnet owner's coldkey, from the last metagraph read."""
        value = getattr(self._last_metagraph, "owner_coldkey", None)
        return str(value) if value else None

    def hotkey_owner(self, hotkey: str) -> str | None:
        """The coldkey that owns a hotkey, registered here or not.

        None when the chain does not know the hotkey (the storage default is
        the all-zero account) or the read fails.
        """
        try:
            owner = self._subtensor.query(
                bt.storage.SubtensorModule.Owner, [hotkey]
            )
        except Exception as exc:  # noqa: BLE001 - re-checked every cycle
            log.warning("Owner(%s) read failed: %s", hotkey, exc)
            return None
        if not owner or str(owner) == _ZERO_ACCOUNT:
            return None
        return str(owner)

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
    # The last good vector (None before the first good read), the outcome of
    # the latest read (ok | error | unusable | None before any read), and
    # whether the latest emission_pool_usd() was priced from chain data
    # rather than its 1.0 fallback.
    _emission_vector: EmissionVector | None = None
    _last_emission_read: str | None = None
    _last_vector_changes: tuple[str, ...] = ()
    _last_parts_deviation: int | None = None
    _last_pool_priced = False
    # Weights are set only from a vector read that succeeded since process
    # start and is at most this old: three SN90 tempos (3 x 360 blocks x
    # 12 s = 12960 s, 3.6 h). Before the first good read the share is the
    # 0.5 default, which underpays every miner once the owner moves part of
    # the miner slot to gamma shares; a last good read older than the bound
    # may predate a vector change the validator has not seen.
    EMISSION_VECTOR_MAX_AGE_SECONDS = 3 * 360 * 12
    _last_good_read_monotonic: float | None = None

    def emission_vector_age_seconds(self) -> float | None:
        """Seconds since the last good vector read, None before the first."""
        if self._last_good_read_monotonic is None:
            return None
        return time.monotonic() - self._last_good_read_monotonic

    def emission_vector_usable(self) -> tuple[bool, str]:
        """Whether weights may be set from the share in use, and why not."""
        age = self.emission_vector_age_seconds()
        if age is None:
            return False, (
                "no good emission vector read since start "
                f"(latest read: {self._last_emission_read or 'none'})"
            )
        if age > self.EMISSION_VECTOR_MAX_AGE_SECONDS:
            return False, (
                f"last good emission vector read is {age:.0f}s old "
                f"(bound {self.EMISSION_VECTOR_MAX_AGE_SECONDS}s, latest "
                f"read: {self._last_emission_read or 'none'})"
            )
        return True, ""

    @property
    def last_vector_changes(self) -> tuple[str, ...]:
        """Slots that changed at the latest good read (empty if none)."""
        return self._last_vector_changes

    @property
    def last_parts_deviation(self) -> int | None:
        """Parts sum minus u64::MAX at the latest decodable read (0 = ok)."""
        return self._last_parts_deviation

    @property
    def emission_vector(self) -> EmissionVector | None:
        """The last good emission vector read, or None."""
        return self._emission_vector

    @property
    def last_emission_read(self) -> str | None:
        """Outcome of the latest vector read: ok, error or unusable."""
        return self._last_emission_read

    @property
    def last_pool_priced(self) -> bool:
        """False when the latest pool fell back to 1.0 (no chain data)."""
        return self._last_pool_priced

    @property
    def miner_emission_share(self) -> float:
        """Miner slot / (validator + miner slots), as last read."""
        return self._miner_emission_share

    def refresh_miner_emission_share(self, netuid: int) -> float:
        """Re-read the miner part of the combined emission from the chain.

        A failed or unusable read keeps the last good value (0.5 before the
        first read), so one RPC error cannot swing every payout. Weights are
        set only while emission_vector_usable() holds. The epoch
        right after a vector change is priced with the previous epoch's
        combined emission and the new split; later epochs are exact.
        """
        self._last_vector_changes = ()
        try:
            info = self._subtensor.subnets.subnet_emission_weights(netuid)
        except Exception as exc:  # noqa: BLE001 - keep the last good share
            self._last_emission_read = "error"
            log.warning(
                "emission weights read failed, keeping miner share %.4f: %s",
                self._miner_emission_share,
                exc,
            )
            return self._miner_emission_share
        self._last_emission_read = "unusable"
        weights = list(getattr(info, "weights", None) or ())
        if len(weights) < 5:
            log.warning(
                "no emission weight vector for netuid %d, keeping %.4f",
                netuid,
                self._miner_emission_share,
            )
            return self._miner_emission_share
        try:
            vector = _vector_from_info(info, weights)
        except (TypeError, ValueError) as exc:
            log.warning(
                "emission vector for netuid %d not decodable, keeping "
                "%.4f: %s",
                netuid,
                self._miner_emission_share,
                exc,
            )
            return self._miner_emission_share
        self._last_parts_deviation = vector.parts_sum - U64_MAX
        if not vector.sums_to_one:
            log.warning(
                "emission vector for netuid %d sums to %d parts, not "
                "u64::MAX (off by %d), keeping %.4f",
                netuid,
                vector.parts_sum,
                self._last_parts_deviation,
                self._miner_emission_share,
            )
            return self._miner_emission_share
        validator, miner = vector.parts["validator"], vector.parts["miner"]
        if validator + miner <= 0:
            log.warning(
                "emission vector for netuid %d has no validator or miner "
                "slot, keeping %.4f",
                netuid,
                self._miner_emission_share,
            )
            return self._miner_emission_share
        changes = vector.changes_from(self._emission_vector)
        if changes:
            previous = self._emission_vector
            log.warning(
                "emission vector changed (%s): %s; gamma %s -> %s; "
                "chain last_change_block=%s",
                ", ".join(changes),
                ", ".join(
                    f"{name} {previous.slots[name]:.6f} -> "
                    f"{vector.slots[name]:.6f}"
                    for name in changes
                    if name != "gamma"
                )
                or "slots unchanged",
                previous.gamma_shares,
                vector.gamma_shares,
                vector.last_change_block,
            )
        self._last_vector_changes = tuple(changes)
        self._miner_emission_share = miner / (validator + miner)
        self._emission_vector = vector
        self._last_emission_read = "ok"
        self._last_good_read_monotonic = time.monotonic()
        return self._miner_emission_share

    def miner_pool_alpha(self) -> float | None:
        """Miner alpha last epoch, from the metagraph: the combined per-UID
        emission times miner / (validator + miner). This is what the payout
        formula prices. None without a metagraph."""
        emissions = self.emissions()
        if not emissions:
            return None
        return sum(emissions.values()) * self._miner_emission_share

    def vector_miner_pool_alpha(self) -> float | None:
        """Independent cross-check: miner slot x alpha minted per block x
        tempo, from the live vector and the metagraph's alpha_out_emission.

        The epoch's Emission[] array sums to the miner + validator slots of
        every block of the tempo, root's cut included while root sells
        (run_coinbase.rs, PendingRootAlphaDivs; mechanism.rs,
        epoch_per_mechanism_with_budgets). When root's alpha is recycled
        instead, or an epoch covers more or fewer blocks, the two pools
        differ. None when an input is missing.
        """
        vector = self._emission_vector
        mg = self._last_metagraph
        if vector is None or mg is None:
            return None
        tempo = getattr(mg, "tempo", None)
        per_block = self.alpha_out_emission()
        if not isinstance(tempo, (int, float)) or tempo <= 0:
            return None
        if per_block <= 0:
            return None
        return vector.slots["miner"] * per_block * float(tempo)

    def miner_burned(self, netuid: int) -> float | None:
        """``MinerBurned(netuid)``: the part of last tempo's miner emission
        the chain withheld from miners (paid to owner-owned hotkeys, then
        recycled or burned), 0..1. None when the read or decode fails.
        """
        try:
            raw = self._subtensor.query(
                bt.storage.SubtensorModule.MinerBurned, [netuid]
            )
        except Exception as exc:  # noqa: BLE001 - observational read only
            log.warning("MinerBurned read failed: %s", exc)
            return None
        value = decode_miner_burned(raw)
        if value is None:
            log.warning("MinerBurned value not decodable: %r", raw)
        return value

    def emission_pool_usd(self, tao_usd: float) -> float:
        """Miner-accessible USD emission pool per epoch (on-chain).

        Uses the actual emission[] array from the metagraph (the real alpha
        paid last epoch), not the EMA-based Targon formula which is near-zero
        for new subnets.

        pool_usd = total_emission_alpha × miner_share × tao_usd × spot_price
        """
        self._last_pool_priced = False
        emissions = self.emissions()
        if not emissions:
            return 1.0
        total_alpha = sum(emissions.values())
        spot = self.spot_price()
        if total_alpha <= 0 or spot <= 0 or tao_usd <= 0:
            return 1.0
        self._last_pool_priced = True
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
