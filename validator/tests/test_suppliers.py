"""Configured suppliers: hotkeys paid fixed USD per day from the miner pool.

A supplier is not GPU capacity. It shares the pool with the GPU miners, is
keyed by hotkey, and is shown apart from them on every public output.
"""

import dataclasses
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from bittensor.intents.weights import normalize
from bittensor.sp_core import encode_ss58

import dashboard
import validator as validator_module
import validator_metrics as metrics
from chain_state import ChainState, Miner
from config import ConfigError, load_config
from miner_scoring import (
    SUPPLIER_MAX_POOL_SHARE,
    MinerInput,
    SupplierInput,
    compute_weights,
    rounds_to_zero,
)
from test_config import _set
from test_infrastructure_validation import _healthy_cluster
from test_no_uid_exception import _run, _validator

SUP_A = encode_ss58(b"\x11" * 32)
SUP_B = encode_ss58(b"\x22" * 32)
OWNER_HK = encode_ss58(b"\x33" * 32)
OWNER_CK = encode_ss58(b"\x44" * 32)
OTHER_CK = encode_ss58(b"\x55" * 32)
ENV = "KUBETEE_SUPPLIER_USD_PER_DAY"

CARD = {"B200": 5.0}
HOURS = 360 * 12 / 3600  # one SN90 tempo, 1.2 h
EPOCHS_PER_DAY = 24 / HOURS
# Read on 2026-12-25: 2,304 alpha a day to miners, about $1.47 per alpha.
POOL_PER_DAY = 2304 * 1.47
POOL = POOL_PER_DAY / EPOCHS_PER_DAY

OWNER = MinerInput(0, "own", ready=False, gpu_class=None, gpu_workers=0)
IDLE = MinerInput(5, "sup", ready=False, gpu_class=None, gpu_workers=0)
IDLE_B = MinerInput(6, "sup2", ready=False, gpu_class=None, gpu_workers=0)


def _gpu(uid, gpus):
    return MinerInput(
        uid,
        f"gpu{uid}",
        ready=True,
        gpu_class="B200",
        gpu_workers=gpus,
        gpu_breakdown=(("B200", gpus),),
    )


def _score(miners, suppliers=(), pool=POOL, owner_uid=0):
    return compute_weights(
        miners, CARD, 1.47, HOURS, owner_uid, pool, suppliers=suppliers
    )


# --- settings -------------------------------------------------------------


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_unset_or_empty_setting_is_no_supplier(monkeypatch, raw):
    _set(monkeypatch)
    monkeypatch.delenv(ENV, raising=False)
    if raw is not None:
        monkeypatch.setenv(ENV, raw)
    assert load_config().supplier_usd_per_day == {}


def test_setting_maps_hotkey_to_usd_per_day(monkeypatch):
    _set(monkeypatch)
    monkeypatch.setenv(ENV, f" {SUP_A}=2.00 , {SUP_B} = 13.50 ")
    assert load_config().supplier_usd_per_day == {SUP_A: 2.0, SUP_B: 13.5}


@pytest.mark.parametrize(
    "raw, reason",
    [
        (f"{SUP_A}", "hotkey=usd"),
        (f"{SUP_A}=", "numeric"),
        (f"{SUP_A}=two", "numeric"),
        (f"{SUP_A}=-1", "negative"),
        (f"{SUP_A}=nan", "finite"),
        (f"{SUP_A}=inf", "finite"),
        (f"{SUP_A}=1,{SUP_A}=2", "twice"),
        (f"{SUP_A}=1,", "hotkey=usd"),
        ("5=2.00", "SS58"),
        (SUP_A[:-1] + ("a" if SUP_A[-1] != "a" else "b") + "=1", "SS58"),
        (encode_ss58(b"\x11" * 32, 0) + "=1", "SS58"),
    ],
)
def test_malformed_setting_stops_the_start(monkeypatch, raw, reason):
    _set(monkeypatch)
    monkeypatch.setenv(ENV, raw)
    with pytest.raises(ConfigError, match=reason) as err:
        load_config()
    assert ENV in str(err.value)


# --- scoring --------------------------------------------------------------


@pytest.mark.parametrize(
    "miners, pool",
    [
        ([OWNER, IDLE], POOL),
        ([OWNER, _gpu(3, 8)], POOL),
        ([OWNER, _gpu(3, 8), _gpu(4, 64)], POOL),
        ([_gpu(3, 8)], POOL),
        ([], POOL),
    ],
)
def test_no_supplier_scores_exactly_as_before(miners, pool):
    before = compute_weights(miners, CARD, 1.47, HOURS, 0, pool)
    after = _score(miners, pool=pool)
    assert after == before
    assert after.supplier_usd == {}
    assert after.supplier_scale == 1.0


def test_one_supplier_and_no_miner():
    scores = _score([OWNER, IDLE], [SupplierInput(5, "sup", 2.0)])
    assert scores.supplier_usd == {5: pytest.approx(2.0 / EPOCHS_PER_DAY)}
    assert scores.miner_usd == {}
    assert scores.weights[5] == pytest.approx(2.0 / POOL_PER_DAY)
    assert scores.weights[0] == pytest.approx(1 - 2.0 / POOL_PER_DAY)
    assert scores.owner_weight == pytest.approx(scores.weights[0])
    assert sum(scores.weights.values()) == pytest.approx(1.0)


def test_weight_follows_the_alpha_price():
    one = _score([OWNER, IDLE], [SupplierInput(5, "sup", 2.0)])
    half = _score([OWNER, IDLE], [SupplierInput(5, "sup", 2.0)], POOL / 2)
    assert half.weights[5] == pytest.approx(2 * one.weights[5])
    assert half.weights[5] * POOL / 2 == pytest.approx(one.weights[5] * POOL)


def test_supplier_and_miner_under_the_pool():
    scores = _score([OWNER, _gpu(3, 8), IDLE], [SupplierInput(5, "sup", 100)])
    miner = 8 * 5.0 * HOURS
    supplier = 100 / EPOCHS_PER_DAY
    assert scores.miner_usd == {3: pytest.approx(miner)}
    assert scores.supplier_usd == {5: pytest.approx(supplier)}
    assert scores.weights[3] == pytest.approx(miner / POOL)
    assert scores.weights[5] == pytest.approx(supplier / POOL)
    assert scores.weights[0] == pytest.approx(1 - (miner + supplier) / POOL)


def test_supplier_and_miner_over_the_pool_share_pro_rata():
    scores = _score([OWNER, _gpu(3, 64), IDLE], [SupplierInput(5, "sup", 500)])
    miner = 64 * 5.0 * HOURS
    supplier = 500 / EPOCHS_PER_DAY
    assert miner + supplier > POOL
    assert scores.supplier_scale == 1.0
    total = miner + supplier
    assert scores.weights[3] == pytest.approx(miner / total)
    assert scores.weights[5] == pytest.approx(supplier / total)
    assert scores.owner_weight == 0.0
    assert sum(scores.weights.values()) == pytest.approx(1.0)


def test_a_uid_that_is_miner_and_supplier_earns_both():
    scores = _score([OWNER, _gpu(3, 8)], [SupplierInput(3, "gpu3", 100)])
    both = 8 * 5.0 * HOURS + 100 / EPOCHS_PER_DAY
    assert scores.weights[3] == pytest.approx(both / POOL)
    assert sum(scores.weights.values()) == pytest.approx(1.0)


def test_suppliers_together_never_pass_the_cap():
    scores = _score(
        [OWNER, IDLE, IDLE_B],
        [SupplierInput(5, "sup", 3000), SupplierInput(6, "sup2", 1000)],
    )
    asked = 4000 / POOL_PER_DAY
    assert scores.supplier_scale == pytest.approx(
        SUPPLIER_MAX_POOL_SHARE / asked
    )
    paid = scores.weights[5] + scores.weights[6]
    assert paid == pytest.approx(SUPPLIER_MAX_POOL_SHARE)
    assert scores.weights[5] == pytest.approx(3 * scores.weights[6])
    assert scores.weights[0] == pytest.approx(1 - SUPPLIER_MAX_POOL_SHARE)


def test_cap_does_not_touch_gpu_miners():
    scores = _score([OWNER, _gpu(3, 8), IDLE], [SupplierInput(5, "sup", 9e9)])
    assert scores.weights[3] == pytest.approx(8 * 5.0 * HOURS / POOL)
    assert scores.weights[5] == pytest.approx(SUPPLIER_MAX_POOL_SHARE)


def test_zero_dollars_earns_nothing():
    scores = _score([OWNER, IDLE], [SupplierInput(5, "sup", 0.0)])
    assert scores.weights == {0: 1.0}
    assert scores.supplier_usd == {}


def test_supplier_never_receives_the_owner_remainder():
    """Without the owner UID the remainder has no place to burn. The GPU
    miners' rule folds it back to the earners; a fixed USD amount must not
    grow into the whole pool that way, so the cycle is refused instead."""
    with pytest.raises(ValueError, match="owner UID 0"):
        _score([IDLE], [SupplierInput(5, "sup", 2.0)])


# --- the chain's integer weights ------------------------------------------


def test_small_share_survives_the_chain_conversion():
    scores = _score([OWNER, IDLE], [SupplierInput(5, "sup", 2.0)])
    uids, values = normalize(
        list(scores.weights), list(scores.weights.values())
    )
    on_chain = dict(zip(uids, values))
    assert on_chain == {0: 65535, 5: 39}
    paid = on_chain[5] / sum(on_chain.values()) * POOL_PER_DAY
    assert paid == pytest.approx(2.0, rel=0.01)


@pytest.mark.parametrize("usd, survives", [(0.025, False), (0.026, True)])
def test_smallest_dollars_per_day_that_survive(usd, survives):
    """Half of 1/65535 of the pool: $0.0258 a day at the 2026-12-25 pool."""
    scores = _score([OWNER, IDLE], [SupplierInput(5, "sup", usd)])
    uids, _ = normalize(list(scores.weights), list(scores.weights.values()))
    assert (5 in uids) is survives
    assert rounds_to_zero(scores.weights, 5) is not survives


# --- the cycle ------------------------------------------------------------

GPU_HK = "hk3"


def _cycle_validator(suppliers, *, gpu=False, sup_coldkey=OTHER_CK):
    clusters, nodes = _healthy_cluster(GPU_HK) if gpu else ([], {})
    miners = [
        Miner(uid=0, hotkey=OWNER_HK, is_validator=True, coldkey=OWNER_CK),
        Miner(uid=3, hotkey=GPU_HK, is_validator=False, coldkey="ck3"),
        Miner(uid=7, hotkey=SUP_A, is_validator=False, coldkey=sup_coldkey),
    ]
    obj = _validator(clusters, nodes, miners)
    obj.config.supplier_usd_per_day = suppliers
    obj.chain.owner_hotkey = OWNER_HK
    obj.chain.owner_coldkey = OWNER_CK
    obj.chain.emission_pool_usd.return_value = POOL
    return obj


def test_cycle_pays_a_registered_supplier():
    recorded = _run(_cycle_validator({SUP_A: 2.0}))
    assert recorded["weights"][7] == pytest.approx(2.0 / POOL_PER_DAY)
    assert sum(recorded["weights"].values()) == pytest.approx(1.0)
    assert recorded["earning"] == 0  # a supplier is not an earning miner


def test_cycle_without_suppliers_never_reads_the_owner_keys():
    obj = _cycle_validator({})
    del obj.chain.owner_hotkey, obj.chain.owner_coldkey
    assert _run(obj)["weights"] == {0: 1.0, 3: 0.0, 7: 0.0}


def test_unregistered_supplier_earns_nothing_and_is_logged_once(caplog):
    obj = _cycle_validator({SUP_A: 2.0, SUP_B: 13.5})
    with caplog.at_level("INFO", logger="kubetee-validator"):
        weights = _run(obj)["weights"]
    assert weights[7] == pytest.approx(2.0 / POOL_PER_DAY)
    assert weights[0] == pytest.approx(1 - 2.0 / POOL_PER_DAY)
    lines = [r for r in caplog.records if SUP_B in r.getMessage()]
    assert len(lines) == 1
    assert "not registered" in lines[0].getMessage()
    assert lines[0].levelname != "ERROR"


def test_supplier_moved_to_the_owner_coldkey_earns_nothing(caplog):
    obj = _cycle_validator({SUP_A: 2.0}, sup_coldkey=OWNER_CK)
    with caplog.at_level("WARNING", logger="kubetee-validator"):
        assert _run(obj)["weights"][7] == 0.0
    assert "owner coldkey" in caplog.text


def test_unpriced_pool_skips_the_cycle_when_suppliers_are_set():
    """The pool falls back to $1 without chain data: $2 a day would then be
    a tenth of the pool. Keep the previous weights instead."""
    obj = _cycle_validator({SUP_A: 2.0})
    obj.chain.last_pool_priced = False
    before = metrics.SKIP.labels("pool_unpriced")._value.get()
    assert _run(obj) == {}
    assert metrics.SKIP.labels("pool_unpriced")._value.get() == before + 1
    # GPU-only validators keep today's behavior.
    obj = _cycle_validator({})
    obj.chain.last_pool_priced = False
    assert _run(obj)["weights"][0] == 1.0


def test_capped_and_vanishing_suppliers_are_warned_about(caplog):
    with caplog.at_level("WARNING", logger="kubetee-validator"):
        _run(_cycle_validator({SUP_A: 3000.0}))
        assert "over 25% of the miner pool" in caplog.text
        caplog.clear()
        _run(_cycle_validator({SUP_A: 0.01}))
        assert "rounds to zero" in caplog.text


# --- refusal at start -----------------------------------------------------


def _start_validator(suppliers, owners=None):
    obj = object.__new__(validator_module.Validator)
    obj.config = SimpleNamespace(
        netuid=90, owner_uid=0, supplier_usd_per_day=suppliers
    )
    obj.chain = MagicMock()
    obj.chain.owner_hotkey = OWNER_HK
    obj.chain.owner_coldkey = OWNER_CK
    obj.chain.metagraph.return_value = [
        Miner(uid=0, hotkey=OWNER_HK, is_validator=True, coldkey=OWNER_CK)
    ]
    obj.chain.hotkey_owner.side_effect = lambda hk: (owners or {}).get(hk)
    return obj


def test_start_refuses_the_owner_hotkey():
    with pytest.raises(ConfigError, match="owner hotkey.*burn"):
        _start_validator({OWNER_HK: 2.0}).check_suppliers()


def test_start_refuses_a_hotkey_of_the_owner_coldkey():
    obj = _start_validator({SUP_A: 2.0}, {SUP_A: OWNER_CK})
    with pytest.raises(ConfigError, match="owner coldkey.*burn"):
        obj.check_suppliers()


def test_start_refuses_the_hotkey_at_the_owner_uid():
    obj = _start_validator({SUP_B: 2.0})
    obj.chain.metagraph.return_value = [
        Miner(uid=0, hotkey=SUP_B, is_validator=True, coldkey=OTHER_CK)
    ]
    with pytest.raises(ConfigError, match="KUBETEE_OWNER_UID"):
        obj.check_suppliers()


def test_start_accepts_foreign_and_unknown_hotkeys():
    _start_validator(
        {SUP_A: 2.0, SUP_B: 1.0}, {SUP_A: OTHER_CK}
    ).check_suppliers()


def test_start_reads_nothing_without_suppliers():
    obj = _start_validator({})
    obj.check_suppliers()
    obj.chain.metagraph.assert_not_called()


def test_start_goes_on_when_the_chain_cannot_be_read(caplog):
    obj = _start_validator({SUP_A: 2.0})
    obj.chain.metagraph.side_effect = RuntimeError("rpc")
    with caplog.at_level("WARNING", logger="kubetee-validator"):
        obj.check_suppliers()
    assert "checked again every cycle" in caplog.text


def test_main_exits_2_with_the_reason(capsys):
    fake = MagicMock()
    fake.check_suppliers.side_effect = ConfigError("owner hotkey")
    cfg = SimpleNamespace(
        is_publisher=False, metrics_port=0, rancher_url="u", rancher_token=""
    )
    with (
        patch.object(validator_module, "Validator", return_value=fake),
        patch.object(
            validator_module, "load_validated_config", return_value=cfg
        ),
        patch.object(metrics, "start_metrics_server"),
    ):
        assert validator_module.main() == 2
    fake.run_forever.assert_not_called()
    assert "owner hotkey" in capsys.readouterr().err


def test_chain_state_exposes_the_owner_keys():
    chain = object.__new__(ChainState)
    chain._last_metagraph = None
    assert chain.owner_hotkey is None and chain.owner_coldkey is None
    neuron = SimpleNamespace(uid=0, hotkey=OWNER_HK, coldkey=OWNER_CK)
    graph = SimpleNamespace(
        neurons=[neuron], owner_hotkey=OWNER_HK, owner_coldkey=OWNER_CK
    )
    chain._subtensor = MagicMock()
    chain._subtensor.subnets.metagraph.return_value = graph
    assert chain.metagraph(90)[0].coldkey == OWNER_CK
    assert (chain.owner_hotkey, chain.owner_coldkey) == (OWNER_HK, OWNER_CK)


def test_hotkey_owner_is_none_for_an_unknown_key_or_a_failed_read():
    chain = object.__new__(ChainState)
    chain._subtensor = MagicMock()
    chain._subtensor.query.return_value = OTHER_CK
    assert chain.hotkey_owner(SUP_A) == OTHER_CK
    chain._subtensor.query.return_value = encode_ss58(b"\x00" * 32)
    assert chain.hotkey_owner(SUP_A) is None
    chain._subtensor.query.side_effect = RuntimeError("rpc")
    assert chain.hotkey_owner(SUP_A) is None


# --- public outputs -------------------------------------------------------


def _published(obj):
    obj.hippius = MagicMock()
    obj._last_market = {}
    obj._chutes_snapshot = lambda *a: None
    with (
        patch("validator.provider_rates", return_value={}),
        patch.object(
            validator_module._dashboard, "publish_dashboard"
        ) as publish,
    ):
        _run(obj)
    return publish.call_args[0][1]


def test_snapshot_lists_suppliers_apart_from_miners():
    snap = _published(_cycle_validator({SUP_A: 100.0, SUP_B: 5.0}, gpu=True))
    assert [m["uid"] for m in snap["miners"]] == [3]
    paid, absent = snap["suppliers"]
    usd = 100 / EPOCHS_PER_DAY
    assert paid["hotkey"] == SUP_A and paid["uid"] == 7
    assert paid["status"] == "paid"
    assert paid["usd_per_day"] == 100.0
    assert paid["usd"] == pytest.approx(usd, abs=0.01)
    assert paid["weight"] == pytest.approx(usd / POOL)
    assert absent["uid"] is None and absent["weight"] == 0.0
    assert absent["status"] == "not registered"
    # Every dollar of the pool is miner, supplier or burned.
    assert snap["supplier_usd"] == pytest.approx(usd, abs=0.01)
    assert snap["miner_usd"] + snap["supplier_usd"] + snap[
        "owner_usd"
    ] == pytest.approx(snap["total_pool_usd"], abs=0.02)
    assert "B200" in snap["fleet_gpus"]


def test_public_json_and_page_name_the_supplier():
    snap = _published(_cycle_validator({SUP_A: 2.0, SUP_B: 5.0}))
    blob = dashboard.build_dashboard_json(snap)
    assert blob["miners"] == []
    assert blob["suppliers"] == snap["suppliers"]
    assert blob["supplier_usd"] == snap["supplier_usd"]
    assert blob["total_pool_usd"] == pytest.approx(POOL, abs=0.02)
    page = dashboard.build_html(snap)
    assert "Configured suppliers" in page
    assert "not GPU capacity" in page
    assert SUP_A in page and "not registered" in page
    assert "0.0591%" in page  # the small share is not rounded to 0.1%
    assert "No miners this epoch" in page


def test_outputs_without_suppliers_carry_no_supplier_field():
    snap = _published(_cycle_validator({}, gpu=True))
    assert not [k for k in snap if "supplier" in k]
    assert not [k for k in dashboard.build_dashboard_json(snap) if "supp" in k]
    assert "upplier" not in dashboard.build_html(snap)


def test_metrics_label_suppliers_and_count_them_in_the_pool_ratio():
    _run(_cycle_validator({SUP_A: 100.0, SUP_B: 5.0}))
    usd = 100 / EPOCHS_PER_DAY
    weight = metrics.SUPPLIER_WEIGHT.labels(SUP_A)._value.get()
    assert weight == pytest.approx(usd / POOL)
    assert metrics.SUPPLIER_USD.labels(SUP_A)._value.get() == pytest.approx(
        usd
    )
    assert metrics.SUPPLIER_WEIGHT.labels(SUP_B)._value.get() == 0.0
    assert metrics.SUPPLIER_SCALE._value.get() == 1.0
    assert metrics.MINER_OWED_USD._value.get() == 0.0
    assert metrics.MINER_UNDERPAYMENT._value.get() == pytest.approx(usd / POOL)
    assert metrics.EARNING._value.get() is not None


def test_supplier_input_is_not_a_miner_input():
    names = {f.name for f in dataclasses.fields(SupplierInput)}
    assert names == {"uid", "hotkey", "usd_per_day"}
