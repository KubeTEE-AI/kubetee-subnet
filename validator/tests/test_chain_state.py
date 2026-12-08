"""ChainState.set_weights must use the configured endpoint, not public Finney."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from chain_state import ChainState


def _chain(fake=None):
    fake = fake or MagicMock()
    fake.endpoint = "ws://subtensor.example.com:9944"
    with (
        patch("chain_state.bt.Subtensor", return_value=fake),
        patch("chain_state.derive_hotkey_keypair", return_value="kp"),
    ):
        return (
            ChainState("finney", "ws://subtensor.example.com:9944", "seed"),
            fake,
        )


def test_set_weights_executes_on_the_instance_client():
    """Regression: bt.set_weights() defaults to network=finney and opens a
    second client on entrypoint-finney / lite.chain / lite.sub.latent.to,
    ignoring SUBTENSOR_ENDPOINT."""
    chain, fake = _chain()
    assert chain.endpoint == "ws://subtensor.example.com:9944"
    chain.set_weights(90, {0: 0.8, 56: 0.2})

    fake.execute.assert_called_once()
    intent, wallet = fake.execute.call_args[0]
    assert wallet == "kp"
    assert intent.netuid == 90
    fake.execute.return_value.raise_for_failure.assert_called_once()


def test_emissions_use_typed_neuron_balance():
    chain, _fake = _chain()
    chain._last_metagraph = SimpleNamespace(
        neurons=[
            SimpleNamespace(uid=0, emission=SimpleNamespace(amount=1.25)),
            SimpleNamespace(uid=56, emission=SimpleNamespace(amount=0.0)),
        ]
    )
    assert chain.emissions() == {0: 1.25, 56: 0.0}


def test_epoch_progress_uses_cached_metagraph():
    chain, _fake = _chain()
    chain._last_metagraph = SimpleNamespace(
        tempo=360, blocks_since_last_step=40
    )
    assert chain.epoch_progress(90) == (360, 40, 320)
    assert chain.tempo(90) == 360


def test_spot_and_moving_price_from_metagraph():
    chain, _fake = _chain()
    chain._last_metagraph = SimpleNamespace(price=0.0125, moving_price=0.01)
    assert chain.spot_price() == 0.0125
    assert chain.moving_price() == 0.01


def test_emission_pool_is_miner_share_of_combined_emission():
    """Regression (2026-09-15): metagraph emission[] is the COMBINED
    server+validator emission; miners only receive the miner slot of it,
    half while the miner and validator slots are equal. Summing the combined
    array as the weight denominator halved every miner payout (UID 97 got
    17.7083 alpha instead of ~35.6). The pool must be the miner part.
    """
    chain, _fake = _chain()
    # Combined per-UID emission sums to 100 alpha (miners + validators).
    chain._last_metagraph = SimpleNamespace(
        neurons=[
            SimpleNamespace(uid=97, emission=SimpleNamespace(amount=40.0)),
            SimpleNamespace(uid=3, emission=SimpleNamespace(amount=60.0)),
        ],
        price=0.5,
    )
    # tao_usd=2.0, spot=0.5 -> combined pool USD = 100 * 2.0 * 0.5 = 100
    # miner-accessible pool = 100 * 0.5 = 50
    assert chain.emission_pool_usd(2.0) == pytest.approx(50.0)


def test_emission_pool_fallbacks_when_chain_data_missing():
    chain, _fake = _chain()
    chain._last_metagraph = None
    assert chain.emission_pool_usd(2.0) == 1.0
    chain._last_metagraph = SimpleNamespace(neurons=[], price=0.5)
    assert chain.emission_pool_usd(2.0) == 1.0


# SN90's live vector on 2026-12-05 (owner 17.9995%, validator and miner
# 41.0002%) and the same vector after 2% of the miner slot moves to gamma
# shares: u64 parts of u64::MAX, [burn, recycle, owner, validator, miner].
_OWNER = 3320329489486196244
_VALIDATOR = 7563207292111677685
_MINER_41 = 7563207292111677686
_MINER_39 = 7194272410637486654


def _vector(miner):
    # The chain only holds vectors whose slots and gamma shares sum to
    # u64::MAX: the part moved out of the miner slot is a gamma share.
    gamma = 2**64 - 1 - (_OWNER + _VALIDATOR + miner)
    return SimpleNamespace(
        weights=[0, 0, _OWNER, _VALIDATOR, miner],
        gamma_shares={64: gamma} if gamma else {},
    )


def _combined_100():
    return SimpleNamespace(
        neurons=[
            SimpleNamespace(uid=97, emission=SimpleNamespace(amount=40.0)),
            SimpleNamespace(uid=3, emission=SimpleNamespace(amount=60.0)),
        ],
        price=0.5,
    )


def test_miner_share_is_half_while_slots_match():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _vector(_MINER_41)
    assert chain.refresh_miner_emission_share(90) == pytest.approx(0.5)
    fake.subnets.subnet_emission_weights.assert_called_once_with(90)
    chain._last_metagraph = _combined_100()
    assert chain.emission_pool_usd(2.0) == pytest.approx(50.0)


def test_emission_pool_follows_a_smaller_miner_slot():
    """Regression (2026-12-05): moving 2% of emission from the miner slot to
    gamma shares leaves validator 41% / miner 39%. A fixed 0.5 would price
    the pool at 40% of emission while miners can only receive 39%, so every
    miner would be paid 2.5% under its USD target."""
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _vector(_MINER_39)
    share = chain.refresh_miner_emission_share(90)
    assert share == pytest.approx(39.0002 / 80.0004, rel=1e-6)
    assert chain.miner_emission_share == share
    chain._last_metagraph = _combined_100()
    assert chain.emission_pool_usd(2.0) == pytest.approx(100 * share)


def test_miner_share_keeps_last_good_value_when_the_read_fails():
    chain, fake = _chain()
    assert chain.miner_emission_share == 0.5
    fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
    assert chain.refresh_miner_emission_share(90) == 0.5
    fake.subnets.subnet_emission_weights.side_effect = None
    fake.subnets.subnet_emission_weights.return_value = _vector(_MINER_39)
    good = chain.refresh_miner_emission_share(90)
    fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
    assert chain.refresh_miner_emission_share(90) == good


def test_miner_share_ignores_unusable_vectors():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = None
    assert chain.refresh_miner_emission_share(90) == 0.5
    fake.subnets.subnet_emission_weights.return_value = SimpleNamespace(
        weights=[2**64 - 1, 0, 0, 0, 0]
    )
    assert chain.refresh_miner_emission_share(90) == 0.5


def test_weights_rate_limit_uses_typed_namespace():
    fake = MagicMock()
    fake.hyperparameters.weights_rate_limit.return_value = 100
    chain, _ = _chain(fake)
    assert chain.weights_rate_limit(90) == 100
    fake.hyperparameters.weights_rate_limit.assert_called_once_with(90)
