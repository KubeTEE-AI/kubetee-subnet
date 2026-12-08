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


# --- v1.5.0 scope addition: the whole vector, changes, pool cross-check ---

_SLOTS_TODAY = {
    "burn": 0,
    "recycle": 0,
    "owner": _OWNER,
    "validator": _VALIDATOR,
    "miner": _MINER_41,
}


def _info_full(miner, gamma=None, owner=_OWNER, last_change=None, extra=0):
    return SimpleNamespace(
        weights=[0, 0, owner, _VALIDATOR, miner + extra],
        gamma_shares=gamma or {},
        last_change_block=last_change,
    )


def _metagraph(total_alpha, tempo=360, alpha_out_rao=10**9):
    return SimpleNamespace(
        neurons=[
            SimpleNamespace(
                uid=0, emission=SimpleNamespace(amount=total_alpha * 0.25)
            ),
            SimpleNamespace(
                uid=1, emission=SimpleNamespace(amount=total_alpha * 0.75)
            ),
        ],
        price=0.5,
        tempo=tempo,
        raw={"alpha_out_emission": alpha_out_rao},
    )


def test_every_slot_of_pierres_vector_is_read_and_exported():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA, last_change=9_680_000
    )
    chain.refresh_miner_emission_share(90)
    vector = chain.emission_vector
    assert vector.parts == {
        "burn": 0,
        "recycle": 0,
        "owner": _OWNER,
        "validator": _VALIDATOR,
        "miner": _MINER_33,
    }
    assert vector.gamma_parts == _GAMMA
    assert vector.parts_sum == U64_MAX and vector.sums_to_one
    assert chain.last_parts_deviation == 0
    metrics.record_emission_vector(
        chain.last_emission_read,
        chain.miner_emission_share,
        vector,
        changes=chain.last_vector_changes,
        parts_deviation=chain.last_parts_deviation,
    )
    expected = {
        "burn": 0.0,
        "recycle": 0.0,
        "owner": _OWNER / U64_MAX,
        "validator": _VALIDATOR / U64_MAX,
        "miner": _MINER_33 / U64_MAX,
    }
    for slot, share in expected.items():
        assert _sample(
            "kubetee_validator_emission_slot_share", slot=slot
        ) == pytest.approx(share, abs=1e-12)
    for target, parts in _GAMMA.items():
        assert _sample(
            "kubetee_validator_gamma_share", target_netuid=str(target)
        ) == pytest.approx(parts / U64_MAX, abs=1e-12)
    assert _sample("kubetee_validator_emission_vector_parts_deviation") == 0
    assert (
        _sample("kubetee_validator_emission_vector_chain_last_change_block")
        == 9_680_000
    )


@pytest.mark.parametrize("extra", [1, -1, 10**12])
def test_a_vector_that_does_not_sum_to_one_is_unusable(extra):
    """The chain rejects any vector whose parts do not sum to u64::MAX
    (EmissionWeightsDoNotSumToOne), so such a read is a bad read: keep the
    last good share and vector."""
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    good = chain.refresh_miner_emission_share(90)
    good_vector = chain.emission_vector
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_41, extra=extra
    )
    # Today's vector plus `extra` parts on the miner slot.
    assert chain.refresh_miner_emission_share(90) == good
    assert chain.last_emission_read == "unusable"
    assert chain.emission_vector is good_vector
    assert chain.last_parts_deviation == extra
    assert chain.last_vector_changes == ()
    metrics.record_emission_vector(
        chain.last_emission_read,
        chain.miner_emission_share,
        chain.emission_vector,
        parts_deviation=chain.last_parts_deviation,
    )
    assert (
        _sample("kubetee_validator_emission_vector_parts_deviation") == extra
    )
    assert _sample(
        "kubetee_validator_emission_slot_share", slot="miner"
    ) == pytest.approx(_MINER_33 / U64_MAX)


def test_vector_changes_are_detected_logged_and_counted(caplog):
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(_MINER_41)
    chain.refresh_miner_emission_share(90)
    assert chain.last_vector_changes == ()  # first read: nothing to compare

    fake.subnets.subnet_emission_weights.return_value = _info_full(_MINER_41)
    chain.refresh_miner_emission_share(90)
    assert chain.last_vector_changes == ()

    before = {
        s: _count_slot(s) for s in ("miner", "gamma", "owner", "validator")
    }
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    with caplog.at_level("WARNING", logger="validator"):
        chain.refresh_miner_emission_share(90)
    assert chain.last_vector_changes == ("miner", "gamma")
    assert "emission vector changed (miner, gamma)" in caplog.text
    assert "miner 0.410002 -> 0.330000" in caplog.text
    metrics.record_emission_vector(
        chain.last_emission_read,
        chain.miner_emission_share,
        chain.emission_vector,
        changes=chain.last_vector_changes,
    )
    assert _count_slot("miner") == before["miner"] + 1
    assert _count_slot("gamma") == before["gamma"] + 1
    assert _count_slot("owner") == before["owner"]
    assert (
        _sample(
            "kubetee_validator_emission_vector_last_change_timestamp_seconds"
        )
        > 0
    )

    # The owner moves part of its own slot to the validator slot.
    fake.subnets.subnet_emission_weights.return_value = SimpleNamespace(
        weights=[0, 0, _OWNER - 10**15, _VALIDATOR + 10**15, _MINER_33],
        gamma_shares=_GAMMA,
    )
    chain.refresh_miner_emission_share(90)
    assert chain.last_vector_changes == ("owner", "validator")

    # A failed read reports no change and keeps the vector.
    kept = chain.emission_vector
    fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
    chain.refresh_miner_emission_share(90)
    assert chain.last_vector_changes == ()
    assert chain.emission_vector is kept


def _count_slot(slot):
    return (
        _sample("kubetee_validator_emission_vector_changes_total", slot=slot)
        or 0.0
    )


def test_unknown_change_labels_are_ignored():
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(_MINER_41)
    chain.refresh_miner_emission_share(90)
    metrics.record_emission_vector(
        "ok", 0.5, chain.emission_vector, changes=("bogus",)
    )
    assert (
        _sample(
            "kubetee_validator_emission_vector_changes_total", slot="bogus"
        )
        is None
    )


@pytest.mark.parametrize(
    "miner, gamma", [(_MINER_41, None), (_MINER_33, _GAMMA)]
)
def test_pool_crosscheck_agrees_when_root_is_in_emission(miner, gamma):
    """Emission[] sums to (validator + miner) x alpha_out x tempo, root's
    cut included (it is part of the epoch's dividend budget), so the
    metagraph pool equals miner slot x alpha_out x tempo."""
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        miner, gamma
    )
    chain.refresh_miner_emission_share(90)
    slot_v, slot_m = _VALIDATOR / U64_MAX, miner / U64_MAX
    chain._last_metagraph = _metagraph(360 * 1.0 * (slot_v + slot_m))
    metagraph_pool = chain.miner_pool_alpha()
    vector_pool = chain.vector_miner_pool_alpha()
    assert vector_pool == pytest.approx(360 * slot_m)
    assert metagraph_pool == pytest.approx(vector_pool)
    metrics.record_pool_crosscheck(metagraph_pool, vector_pool)
    assert _sample(
        "kubetee_validator_miner_pool_crosscheck_ratio"
    ) == pytest.approx(0.0, abs=1e-9)
    assert _sample(
        "kubetee_validator_miner_pool_alpha", method="vector"
    ) == pytest.approx(360 * slot_m)


def test_pool_crosscheck_flags_root_alpha_left_out_of_emission():
    """When root's alpha is recycled before the epoch (the network's summed
    EMA price at or under 1), Emission[] lacks root's cut and the metagraph
    pool is too small: miners would be paid over target."""
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    chain.refresh_miner_emission_share(90)
    root = 0.1868
    slot_v, slot_m = _VALIDATOR / U64_MAX, _MINER_33 / U64_MAX
    chain._last_metagraph = _metagraph(360 * (slot_v + slot_m - root))
    ratio = metrics.pool_crosscheck_ratio(
        chain.miner_pool_alpha(), chain.vector_miner_pool_alpha()
    )
    assert ratio == pytest.approx(-root / (slot_v + slot_m), rel=1e-6)
    assert ratio < -0.2


def test_pool_crosscheck_missing_inputs():
    chain, fake = _chain()
    assert chain.miner_pool_alpha() is None
    assert chain.vector_miner_pool_alpha() is None
    fake.subnets.subnet_emission_weights.return_value = _info_full(_MINER_41)
    chain.refresh_miner_emission_share(90)
    chain._last_metagraph = _metagraph(100.0, tempo=0)
    assert chain.vector_miner_pool_alpha() is None
    chain._last_metagraph = _metagraph(100.0, alpha_out_rao=0)
    assert chain.vector_miner_pool_alpha() is None
    metrics.record_pool_crosscheck(None, 5.0)
    assert math.isnan(_sample("kubetee_validator_miner_pool_crosscheck_ratio"))
    assert math.isnan(
        _sample("kubetee_validator_miner_pool_alpha", method="metagraph")
    )
    assert math.isnan(metrics.pool_crosscheck_ratio(5.0, 0.0))


def test_validator_logs_and_exports_the_crosscheck(caplog):
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    fake.query.return_value = {"bits": 0}
    chain.refresh_miner_emission_share(90)
    chain._last_metagraph = _metagraph(
        360 * (_VALIDATOR + _MINER_33) / U64_MAX
    )
    with caplog.at_level("INFO", logger="kubetee-validator"):
        _validator_with(chain)._record_emission_metrics(90)
    assert "owner=0.179995" in caplog.text
    assert "miner=0.330000" in caplog.text
    assert "crosscheck=+0.0000" in caplog.text
    assert _sample(
        "kubetee_validator_miner_pool_crosscheck_ratio"
    ) == pytest.approx(0.0, abs=1e-9)


def test_gamma_gauges_are_reset_when_a_target_leaves():
    vector_three = _chain_vector(_MINER_33, _GAMMA)
    metrics.record_emission_vector("ok", 0.4459, vector_three)
    assert _sample(
        "kubetee_validator_gamma_share", target_netuid="22"
    ) == pytest.approx(0.005, abs=1e-9)
    # SN22 is dropped and its parts go to SN28.
    two = {28: _GAMMA_28 + _GAMMA_22, 64: _GAMMA_64}
    metrics.record_emission_vector("ok", 0.4459, _chain_vector(_MINER_33, two))
    assert _sample("kubetee_validator_gamma_share", target_netuid="22") == 0
    assert _sample(
        "kubetee_validator_gamma_share", target_netuid="28"
    ) == pytest.approx((_GAMMA_28 + _GAMMA_22) / U64_MAX)
    # A failed read does not touch the gauges.
    metrics.record_emission_vector("error", 0.4459, None)
    assert _sample(
        "kubetee_validator_gamma_share", target_netuid="28"
    ) == pytest.approx((_GAMMA_28 + _GAMMA_22) / U64_MAX)


def _chain_vector(miner, gamma):
    chain, fake = _chain()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        miner, gamma
    )
    chain.refresh_miner_emission_share(90)
    assert chain.last_emission_read == "ok"
    return chain.emission_vector
