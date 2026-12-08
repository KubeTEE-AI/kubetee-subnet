"""v1.5.0 emission metrics: MinerBurned, the live vector, the miner pool."""

import math
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from prometheus_client import REGISTRY

import validator_metrics as metrics
from chain_state import U64_MAX, ChainState, decode_miner_burned
from validator import Validator

# SN90 today (2026-12-08): owner 17.9995%, validator and miner 41.0002%.
_OWNER = 3320329489486196244
_VALIDATOR = 7563207292111677685
_MINER_41 = 7563207292111677686
# Pierre's change: the miner slot to 33%, the freed 8.0002% to three gamma
# shares (SN22 0.50%, SN28 and SN64 the rest, split evenly). The owner and
# validator slots do not move, so the five slots and the shares still sum to
# u64::MAX.
_MINER_33 = 6087425544324152032
_GAMMA_22 = 92233720368547758
_GAMMA_28 = 691774013709488948
_GAMMA_64 = 691774013709488948
_GAMMA = {22: _GAMMA_22, 28: _GAMMA_28, 64: _GAMMA_64}


def _chain(fake=None):
    fake = fake or MagicMock()
    with (
        patch("chain_state.bt.Subtensor", return_value=fake),
        patch("chain_state.derive_hotkey_keypair", return_value="kp"),
    ):
        return ChainState("finney", "ws://node:9944", "seed"), fake


def _info(miner, gamma=None):
    return SimpleNamespace(
        weights=[0, 0, _OWNER, _VALIDATOR, miner], gamma_shares=gamma or {}
    )


def _combined_100():
    return SimpleNamespace(
        neurons=[
            SimpleNamespace(uid=97, emission=SimpleNamespace(amount=40.0)),
            SimpleNamespace(uid=3, emission=SimpleNamespace(amount=60.0)),
        ],
        price=0.5,
    )


def _sample(name, **labels):
    return REGISTRY.get_sample_value(name, labels or None)


def _count(name, outcome):
    return _sample(name, outcome=outcome) or 0.0


def test_pierres_vector_sums_to_u64_max():
    total = _OWNER + _VALIDATOR + _MINER_33 + sum(_GAMMA.values())
    assert total == U64_MAX
    assert _OWNER + _VALIDATOR + _MINER_41 == U64_MAX


def test_miner_share_after_pierres_change_is_0_4459():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info(
        _MINER_33, _GAMMA
    )
    share = chain.refresh_miner_emission_share(90)
    assert round(share, 4) == 0.4459
    assert share == pytest.approx(_MINER_33 / (_VALIDATOR + _MINER_33))
    assert chain.last_emission_read == "ok"
    vector = chain.emission_vector
    assert vector.slots["miner"] == pytest.approx(0.33, abs=1e-6)
    assert vector.slots["validator"] == pytest.approx(0.410002, abs=1e-6)
    assert vector.gamma_shares[22] == pytest.approx(0.005, abs=1e-9)
    assert vector.gamma_total == pytest.approx(0.080002, abs=1e-6)
    assert sum(vector.slots.values()) + vector.gamma_total == pytest.approx(1)


def test_vector_change_cuts_the_pool_by_the_miner_share_ratio():
    """The same combined emission prices a pool 10.8% smaller after the
    change; a fixed 0.5 would keep paying every miner 12% over the pool."""
    chain, fake = _chain()
    chain._last_metagraph = _combined_100()
    fake.subnets.subnet_emission_weights.return_value = _info(_MINER_41)
    chain.refresh_miner_emission_share(90)
    before = chain.emission_pool_usd(2.0)
    fake.subnets.subnet_emission_weights.return_value = _info(
        _MINER_33, _GAMMA
    )
    chain.refresh_miner_emission_share(90)
    after = chain.emission_pool_usd(2.0)
    assert before == pytest.approx(50.0)
    assert after / before == pytest.approx(0.4459 / 0.5, abs=1e-4)
    # Miners owed 95% of the old pool are underpaid after the change.
    owed = 0.95 * before
    assert metrics.underpayment_ratio(owed, after, True) == pytest.approx(
        1.0652, abs=1e-4
    )


def test_record_emission_vector_exports_slots_and_gamma():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info(
        _MINER_33, _GAMMA
    )
    chain.refresh_miner_emission_share(90)
    ok_before = _count("kubetee_validator_emission_vector_reads_total", "ok")
    metrics.record_emission_vector(
        chain.last_emission_read,
        chain.miner_emission_share,
        chain.emission_vector,
    )
    assert _count(
        "kubetee_validator_emission_vector_reads_total", "ok"
    ) == pytest.approx(ok_before + 1)
    assert _sample("kubetee_validator_miner_emission_share") == pytest.approx(
        0.4459, abs=1e-4
    )
    assert _sample(
        "kubetee_validator_emission_slot_share", slot="miner"
    ) == pytest.approx(0.33, abs=1e-6)
    assert _sample(
        "kubetee_validator_emission_slot_share", slot="owner"
    ) == pytest.approx(0.179995, abs=1e-6)
    assert _sample("kubetee_validator_gamma_share_total") == pytest.approx(
        0.080002, abs=1e-6
    )
    assert _sample(
        "kubetee_validator_gamma_share", target_netuid="64"
    ) == pytest.approx(0.0375, abs=1e-4)
    assert (
        _sample(
            "kubetee_validator_emission_vector_last_success_timestamp_seconds"
        )
        > 0
    )


def test_failed_read_keeps_last_good_share_and_gauges():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info(
        _MINER_33, _GAMMA
    )
    chain.refresh_miner_emission_share(90)
    metrics.record_emission_vector("ok", chain.miner_emission_share, None)
    metrics.record_emission_vector(
        "ok", chain.miner_emission_share, chain.emission_vector
    )
    last_ok = _sample(
        "kubetee_validator_emission_vector_last_success_timestamp_seconds"
    )
    errors_before = _count(
        "kubetee_validator_emission_vector_reads_total", "error"
    )

    fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
    share = chain.refresh_miner_emission_share(90)
    assert round(share, 4) == 0.4459
    assert chain.last_emission_read == "error"
    assert chain.emission_vector.slots["miner"] == pytest.approx(0.33, 1e-6)
    metrics.record_emission_vector(
        chain.last_emission_read, share, chain.emission_vector
    )
    assert _count(
        "kubetee_validator_emission_vector_reads_total", "error"
    ) == pytest.approx(errors_before + 1)
    assert (
        _sample(
            "kubetee_validator_emission_vector_last_success_timestamp_seconds"
        )
        == last_ok
    )
    assert _sample("kubetee_validator_miner_emission_share") == pytest.approx(
        share
    )
    assert _sample(
        "kubetee_validator_emission_slot_share", slot="miner"
    ) == pytest.approx(0.33, abs=1e-6)


def test_unusable_vector_is_counted_and_keeps_the_share():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = None
    assert chain.refresh_miner_emission_share(90) == 0.5
    assert chain.last_emission_read == "unusable"
    assert chain.emission_vector is None
    before = _count(
        "kubetee_validator_emission_vector_reads_total", "unusable"
    )
    metrics.record_emission_vector("unusable", 0.5, None)
    assert _count(
        "kubetee_validator_emission_vector_reads_total", "unusable"
    ) == pytest.approx(before + 1)


def test_record_emission_vector_ignores_unknown_outcomes():
    before = _count("kubetee_validator_emission_vector_reads_total", "ok")
    metrics.record_emission_vector(MagicMock(), MagicMock(), MagicMock())
    metrics.record_emission_vector(None, 0.5, None)
    assert (
        _count("kubetee_validator_emission_vector_reads_total", "ok") == before
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        ({"bits": 835699475}, 835699475 / 2**32),  # SN90, block ~9,679,300
        ({"bits": 0}, 0.0),
        (2**32, 1.0),
        (0.25, 0.25),
        ({"bits": 2**33}, None),
        ({}, None),
        (None, None),
        (True, None),
        ("0.2", None),
    ],
)
def test_decode_miner_burned(raw, expected):
    assert decode_miner_burned(raw) == expected


def test_miner_burned_reads_the_storage_item():
    chain, fake = _chain()
    fake.query.return_value = {"bits": 835699475}
    assert chain.miner_burned(90) == pytest.approx(0.19458, abs=1e-5)
    item, params = fake.query.call_args.args
    assert (item.container, item.name) == ("SubtensorModule", "MinerBurned")
    assert params == [90]


def test_miner_burned_read_failure_returns_none():
    chain, fake = _chain()
    fake.query.side_effect = RuntimeError("rpc")
    assert chain.miner_burned(90) is None
    fake.query.side_effect = None
    fake.query.return_value = {"bits": 2**40}
    assert chain.miner_burned(90) is None


def test_record_miner_burned():
    errors = _count("kubetee_validator_miner_burned_reads_total", "error")
    oks = _count("kubetee_validator_miner_burned_reads_total", "ok")
    metrics.record_miner_burned(0.1946)
    assert _sample("kubetee_validator_miner_burned_ratio") == 0.1946
    metrics.record_miner_burned(None)
    assert _sample("kubetee_validator_miner_burned_ratio") == 0.1946
    assert _count(
        "kubetee_validator_miner_burned_reads_total", "ok"
    ) == pytest.approx(oks + 1)
    assert _count(
        "kubetee_validator_miner_burned_reads_total", "error"
    ) == pytest.approx(errors + 1)


def test_pool_priced_flag_follows_the_fallback():
    chain, _ = _chain()
    assert chain.emission_pool_usd(2.0) == 1.0
    assert chain.last_pool_priced is False
    chain._last_metagraph = _combined_100()
    assert chain.emission_pool_usd(2.0) == pytest.approx(50.0)
    assert chain.last_pool_priced is True
    assert chain.emission_pool_usd(0.0) == 1.0
    assert chain.last_pool_priced is False


def test_record_miner_pool_and_underpayment_ratio():
    metrics.record_miner_pool(1000.0, 1100.0, True)
    assert _sample("kubetee_validator_miner_pool_usd") == 1000.0
    assert _sample("kubetee_validator_miner_owed_usd") == 1100.0
    assert _sample(
        "kubetee_validator_miner_underpayment_ratio"
    ) == pytest.approx(1.1)
    metrics.record_miner_pool(1000.0, 400.0, True)
    assert _sample(
        "kubetee_validator_miner_underpayment_ratio"
    ) == pytest.approx(0.4)
    metrics.record_miner_pool(1.0, 400.0, False)
    assert math.isnan(_sample("kubetee_validator_miner_pool_usd"))
    assert math.isnan(_sample("kubetee_validator_miner_underpayment_ratio"))
    assert _sample("kubetee_validator_miner_owed_usd") == 400.0
    assert math.isnan(metrics.underpayment_ratio(5.0, 0.0, True))


def _validator_with(chain):
    obj = object.__new__(Validator)
    obj.chain = chain
    return obj


def test_validator_records_the_cycle_metrics():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info(
        _MINER_33, _GAMMA
    )
    fake.query.return_value = {"bits": 2**31}
    chain._last_metagraph = _combined_100()
    chain.refresh_miner_emission_share(90)
    pool = chain.emission_pool_usd(2.0)
    v = _validator_with(chain)
    v._record_emission_metrics(90)
    v._record_miner_pool(pool, 2 * pool)
    assert _sample("kubetee_validator_miner_burned_ratio") == 0.5
    assert _sample("kubetee_validator_miner_emission_share") == pytest.approx(
        0.4459, abs=1e-4
    )
    assert _sample("kubetee_validator_miner_pool_usd") == pytest.approx(pool)
    assert _sample(
        "kubetee_validator_miner_underpayment_ratio"
    ) == pytest.approx(2.0)


def test_metric_errors_never_break_the_cycle():
    broken = MagicMock()
    broken.miner_burned.side_effect = RuntimeError("boom")
    type(broken).last_pool_priced = property(
        lambda self: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    v = _validator_with(broken)
    v._record_emission_metrics(90)
    v._record_miner_pool(10.0, 5.0)
