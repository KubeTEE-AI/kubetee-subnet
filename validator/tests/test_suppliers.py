"""Configured suppliers: hotkeys paid fixed USD per day from the miner pool.

A supplier is not GPU capacity. It shares the pool with the GPU miners, is
keyed by hotkey, and is shown apart from them on every public output.
"""

import dataclasses
import math
import os
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from bittensor.intents.weights import normalize
from bittensor.sp_core import encode_ss58

import config
import dashboard
import price_feed
import validator as validator_module
import validator_metrics as metrics
from chain_state import ChainState, Miner
from config import ConfigError, load_config
from miner_scoring import (
    SUPPLIER_MAX_POOL_SHARE,
    MinerInput,
    SupplierInput,
    compute_weights,
    estimated_supplier_usd,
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


def _list_file(monkeypatch, tmp_path, text):
    path = tmp_path / "suppliers.toml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(config, "SUPPLIERS_FILE", path)
    monkeypatch.delenv(ENV, raising=False)
    return path


def test_shipped_list_parses():
    """Every release starts from this file: a bad entry stops them all."""
    assert isinstance(config._read_supplier_list(config.SUPPLIERS_FILE), dict)


def test_as_shipped_the_weights_are_those_of_main(monkeypatch):
    """The file in this repository, variable unset, through a whole cycle.

    The expected weights were computed by v1.7.2 (main at 5c982d9). The
    release that lists the first supplier changes this test on purpose.
    """
    _set(monkeypatch)
    monkeypatch.delenv(ENV, raising=False)
    cfg = load_config()
    assert cfg.supplier_source == "suppliers.toml"
    assert cfg.supplier_usd_per_day == {}
    assert _run(_cycle_validator(cfg.supplier_usd_per_day, gpu=True))[
        "weights"
    ] == {0: 0.4331065759637188, 3: 0.5668934240362812, 7: 0.0}


def test_unset_variable_reads_the_shipped_list(monkeypatch, tmp_path):
    _set(monkeypatch)
    _list_file(
        monkeypatch,
        tmp_path,
        f'[usd_per_day]\n"{SUP_A}" = 2  # who\n"{SUP_B}" = 13.50\n',
    )
    cfg = load_config()
    assert cfg.supplier_usd_per_day == {SUP_A: 2.0, SUP_B: 13.5}
    assert cfg.supplier_source == "suppliers.toml"


@pytest.mark.parametrize(
    "raw, expected", [("", {}), ("   ", {}), (f"{SUP_B}=1", {SUP_B: 1.0})]
)
def test_variable_replaces_the_shipped_list(
    monkeypatch, tmp_path, raw, expected
):
    """Set, even to nothing, it wins as a whole: no merge of the two."""
    _set(monkeypatch)
    _list_file(monkeypatch, tmp_path, f'[usd_per_day]\n"{SUP_A}" = 2.0\n')
    monkeypatch.setenv(ENV, raw)
    cfg = load_config()
    assert cfg.supplier_usd_per_day == expected
    assert cfg.supplier_source == ENV


@pytest.mark.parametrize(
    "text, reason",
    [
        ("", r"\[usd_per_day\]"),
        ("usd_per_day = 2", r"\[usd_per_day\]"),
        ("[usd_per_day]\n[other]\n", "nothing else"),
        (f"[usd_per_day]\n{SUP_A} = ", "TOML"),
        (f"[usd_per_day]\n{SUP_A} = 1\n{SUP_A} = 2", "TOML"),
        (f'[usd_per_day]\n{SUP_A} = "2.00"', "numeric"),
        (f"[usd_per_day]\n{SUP_A} = true", "numeric"),
        (f"[usd_per_day]\n{SUP_A} = -1", "negative"),
        (f"[usd_per_day]\n{SUP_A} = nan", "finite"),
        (f"[usd_per_day]\n{SUP_A} = inf", "finite"),
        ("[usd_per_day]\n5abc = 1", "SS58"),
        (f"[usd_per_day]\n{encode_ss58(bytes(32), 0)} = 1", "SS58"),
    ],
)
def test_malformed_shipped_list_exits_2(
    monkeypatch, tmp_path, capsys, text, reason
):
    _set(monkeypatch)
    _list_file(monkeypatch, tmp_path, text)
    with pytest.raises(ConfigError, match=reason):
        load_config()
    with pytest.raises(SystemExit) as stop:
        validator_module.main()
    assert stop.value.code == 2
    assert "suppliers.toml" in capsys.readouterr().err


def test_missing_shipped_list_stops_the_start(monkeypatch, tmp_path):
    _set(monkeypatch)
    _list_file(monkeypatch, tmp_path, "").unlink()
    with pytest.raises(ConfigError, match="cannot read suppliers.toml"):
        load_config()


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
    "miners, pool, weights, miner_usd, owner_weight",
    [
        ([OWNER, IDLE], POOL, {0: 1.0}, {}, 1.0),
        (
            [OWNER, _gpu(3, 8)],
            POOL,
            {3: 0.2834467120181406, 0: 0.7165532879818595},
            {3: 48.0},
            0.7165532879818595,
        ),
        (
            [OWNER, _gpu(3, 8), _gpu(4, 64)],
            POOL,
            {3: 0.11111111111111112, 4: 0.888888888888889, 0: 0.0},
            {3: 48.0, 4: 384.0},
            0.0,
        ),
        ([_gpu(3, 8)], POOL, {3: 1.0}, {3: 48.0}, 0.7165532879818595),
        ([], POOL, {}, {}, 1.0),
        ([OWNER, IDLE], math.nan, {0: 1.0}, {}, 1.0),
    ],
)
def test_no_supplier_scores_exactly_as_main(
    miners, pool, weights, miner_usd, owner_weight
):
    """Expected values computed by v1.7.2 (main at 5c982d9), not here."""
    scores = _score(miners, pool=pool)
    assert scores.weights == weights
    assert scores.miner_usd == miner_usd
    assert scores.owner_weight == owner_weight
    assert scores.supplier_usd == {}
    assert scores.supplier_scale == 1.0


@pytest.mark.parametrize("pool", [math.nan, math.inf])
def test_pool_without_a_finite_price_gives_suppliers_nothing(pool):
    scores = _score([OWNER, IDLE], [SupplierInput(5, "sup", 2.0)], pool)
    assert scores.weights == {0: 1.0}
    assert scores.supplier_usd == {}
    assert scores.supplier_scale == 1.0


@pytest.mark.parametrize(
    "carrying, usd",
    [(0.448, 0.0), (0.4999, 0.0), (0.504, 1.01), (0.6, 1.2), (1.0, 2.0)],
)
def test_estimate_follows_the_stake_that_carries_the_weight(carrying, usd):
    weight = 2.0 / POOL_PER_DAY
    assert estimated_supplier_usd(
        POOL_PER_DAY, weight, weight, carrying
    ) == pytest.approx(usd, abs=0.005)


def test_estimate_matches_the_chain_steps():
    """Median, clip, rank and normalize, as run_epoch.rs does them."""
    supplier, carrying = 0.2, 0.7
    rows = [(carrying, supplier), (1 - carrying, 0.0)]
    # Over half of the stake sets both weights at these values or higher.
    consensus_supplier, consensus_owner = supplier, 1 - supplier
    rank_s = sum(st * min(w, consensus_supplier) for st, w in rows)
    rank_o = sum(st * min(1 - w, consensus_owner) for st, w in rows)
    assert estimated_supplier_usd(
        100.0, supplier, supplier, carrying
    ) == pytest.approx(100.0 * rank_s / (rank_s + rank_o))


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
    obj.price_feed.tao_usd_age_seconds.return_value = 0.0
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


GPU_ONLY = {0: 0.4331065759637188, 3: 0.5668934240362812, 7: 0.0}  # main


@pytest.mark.parametrize(
    "change, reason",
    [
        (lambda o: setattr(o.chain, "last_pool_priced", False), "no price"),
        (lambda o: _price(o, tao=math.nan), "no usable price"),
        (lambda o: _price(o, alpha=math.nan), "no usable price"),
        (lambda o: _price(o, alpha=math.inf), "no usable price"),
        (lambda o: _price(o, tao=0.0), "no usable price"),
        (lambda o: _price(o, age=None), "unknown age"),
        (lambda o: _price(o, age=3601.0), "3601s old"),
        (lambda o: _price(o, age=-5.0), "-5s old"),
    ],
)
def test_without_a_recent_price_only_the_supplier_share_is_skipped(
    caplog, change, reason
):
    """GPU miners are scored exactly as on main, with no supplier set."""
    obj = _cycle_validator({SUP_A: 2.0}, gpu=True)
    change(obj)
    with caplog.at_level("WARNING", logger="kubetee-validator"):
        snap, weights = _published_and_weights(obj)
    assert weights == GPU_ONLY
    assert "suppliers get no weight this cycle" in caplog.text
    assert reason in caplog.text
    (row,) = snap["suppliers"]
    assert row["status"] == "no weight this epoch: no recent price"
    assert row["target_usd"] == 0.0 and row["weight"] == 0.0


def _price(obj, tao=150.0, alpha=1.5, age=0.0):
    obj.price_feed.tao_usd.return_value = tao
    obj.price_feed.usd_per_alpha.return_value = alpha
    obj.price_feed.tao_usd_age_seconds.return_value = age


def test_price_at_the_age_limit_is_still_used():
    obj = _cycle_validator({SUP_A: 2.0})
    _price(obj, age=float(validator_module.SUPPLIER_PRICE_MAX_AGE_SECONDS))
    assert _run(obj)["weights"][7] == pytest.approx(2.0 / POOL_PER_DAY)


def test_nan_pool_never_reaches_the_weights_with_a_supplier():
    obj = _cycle_validator({SUP_A: 2.0})
    obj.chain.emission_pool_usd.return_value = math.nan
    assert _run(obj)["weights"] == {0: 1.0, 3: 0.0, 7: 0.0}
    # A GPU miner's own USD over a NaN pool is NaN: set nothing at all.
    obj = _cycle_validator({SUP_A: 2.0}, gpu=True)
    obj.chain.emission_pool_usd.return_value = math.nan
    assert _run(obj) == {}


# --- the age of the TAO/USD price -----------------------------------------


@pytest.fixture
def feed(monkeypatch, tmp_path):
    monkeypatch.setattr(price_feed, "CACHE_PATH", str(tmp_path / "tao.json"))
    chain = MagicMock()
    chain.tao_usd_price.return_value = {
        "accepted_usd": 240.0,
        "blocks_since_last_feed": 3,
    }
    cfg = SimpleNamespace(taostats_api_key="k", netuid=90)

    def fail(*_a, **_k):
        raise price_feed.PriceFeedError("down")

    monkeypatch.setattr(price_feed, "_get_json", fail)
    return lambda: price_feed.PriceFeed(cfg, chain_state=chain), chain


def test_price_age_counts_from_the_last_live_read(monkeypatch, feed):
    make, chain = feed
    prices = make()
    assert prices.tao_usd_age_seconds() is None
    start = time.time()
    monkeypatch.setattr(price_feed.time, "time", lambda: start)
    assert prices.tao_usd() == 240.0
    assert prices.tao_usd_age_seconds() == 0.0
    # Every source is down: the cached price is used and gets older.
    chain.tao_usd_price.return_value = None
    monkeypatch.setattr(price_feed.time, "time", lambda: start + 7200)
    assert prices.tao_usd() == 240.0
    assert prices.tao_usd_age_seconds() == 7200.0


def test_price_age_survives_a_restart(feed):
    make, _ = feed
    make().tao_usd()
    old = time.time() - 5000
    os.utime(price_feed.CACHE_PATH, (old, old))
    assert make().tao_usd_age_seconds() == pytest.approx(5000, abs=60)


def test_published_price_has_no_known_age(feed):
    make, _ = feed
    prices = make()
    prices.tao_usd()
    prices.seed_from_published({"tao_usd": 240.0})  # its own price back
    assert prices.tao_usd_age_seconds() is not None
    prices.seed_from_published({"tao_usd": 239.0})
    assert prices.last_tao_usd == 239.0
    assert prices.tao_usd_age_seconds() is None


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
        netuid=90,
        owner_uid=0,
        supplier_usd_per_day=suppliers,
        supplier_source="suppliers.toml",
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
    with pytest.raises(
        ConfigError, match="suppliers.toml.*owner hotkey.*burn"
    ):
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
    return _published_and_weights(obj)[0]


def _published_and_weights(obj):
    obj.hippius = MagicMock()
    obj._last_market = {}
    obj._chutes_snapshot = lambda *a: None
    with (
        patch("validator.provider_rates", return_value={}),
        patch.object(
            validator_module._dashboard, "publish_dashboard"
        ) as publish,
    ):
        weights = _run(obj)["weights"]
    return publish.call_args[0][1], weights


def test_snapshot_lists_suppliers_apart_from_miners():
    snap = _published(_cycle_validator({SUP_A: 100.0, SUP_B: 5.0}, gpu=True))
    assert [m["uid"] for m in snap["miners"]] == [3]
    listed, absent = snap["suppliers"]
    usd = 100 / EPOCHS_PER_DAY
    assert listed["hotkey"] == SUP_A and listed["uid"] == 7
    assert listed["status"] == "weight computed"
    assert listed["configured_usd_per_day"] == 100.0
    assert listed["target_usd"] == pytest.approx(usd, abs=0.01)
    assert listed["weight"] == pytest.approx(usd / POOL)
    assert absent["uid"] is None and absent["weight"] == 0.0
    assert absent["status"] == "no weight: not registered"
    # Every dollar of the pool is miner, supplier or burned.
    assert snap["supplier_target_usd"] == pytest.approx(usd, abs=0.01)
    assert snap["miner_usd"] + snap["supplier_target_usd"] + snap[
        "owner_usd"
    ] == pytest.approx(snap["total_pool_usd"], abs=0.02)
    assert "B200" in snap["fleet_gpus"]


def test_public_json_and_page_name_the_supplier():
    snap = _published(_cycle_validator({SUP_A: 2.0, SUP_B: 5.0}))
    blob = dashboard.build_dashboard_json(snap)
    assert blob["miners"] == []
    assert blob["suppliers"] == snap["suppliers"]
    assert blob["supplier_target_usd"] == snap["supplier_target_usd"]
    assert blob["total_pool_usd"] == pytest.approx(POOL, abs=0.02)
    page = dashboard.build_html(snap)
    assert "Configured suppliers" in page
    assert "not GPU capacity" in page
    assert SUP_A in page and "not registered" in page
    assert "0.0591%" in page  # the small share is not rounded to 0.1%
    assert "No miners this epoch" in page


@pytest.mark.parametrize(
    "usd, coldkey, status",
    [
        (0.0, OTHER_CK, "no weight: configured at $0"),
        (0.01, OTHER_CK, "no weight: rounds to zero on chain"),
        (2.0, OWNER_CK, "no weight: owner key"),
        (2.0, OTHER_CK, "weight computed"),
    ],
)
def test_outputs_never_say_paid(usd, coldkey, status):
    """One validator cannot know what the chain pays."""
    obj = _cycle_validator({SUP_A: usd}, sup_coldkey=coldkey)
    snap = _published(obj)
    assert snap["suppliers"][0]["status"] == status
    blob = dashboard.build_dashboard_json(snap)
    assert "paid" not in repr(blob["suppliers"])
    page = dashboard.build_html(snap)
    panel = page[page.index("Configured suppliers") :]
    assert "not payments" in panel
    assert ">paid<" not in panel


def test_page_estimates_the_payout_by_carrying_stake():
    page = dashboard.build_html(_published(_cycle_validator({SUP_A: 2.0})))
    for share, usd in (("50%", "1.00"), ("75%", "1.50"), ("100%", "2.00")):
        assert f"Estimate at {share}" in page
        assert f"~${usd}<" in page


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
    assert metrics.SUPPLIER_TARGET_USD.labels(
        SUP_A
    )._value.get() == pytest.approx(usd)
    assert metrics.SUPPLIER_WEIGHT.labels(SUP_B)._value.get() == 0.0
    assert metrics.SUPPLIER_SCALE._value.get() == 1.0
    assert metrics.MINER_OWED_USD._value.get() == 0.0
    assert metrics.MINER_UNDERPAYMENT._value.get() == pytest.approx(usd / POOL)
    assert metrics.EARNING._value.get() is not None


def test_supplier_input_is_not_a_miner_input():
    names = {f.name for f in dataclasses.fields(SupplierInput)}
    assert names == {"uid", "hotkey", "usd_per_day"}
