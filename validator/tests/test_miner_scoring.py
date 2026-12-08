"""minimize_scoring: USD-denominated split, owner recycle, weights sum 1.0."""

import pytest

from miner_scoring import MinerInput, compute_weights, usd_target_per_hour

CARD = {"H100": 3.0, "H200": 3.5, "B200": 6.5, "B300": 8.0}


def test_usd_target_per_hour():
    assert usd_target_per_hour("H200", 1, CARD) == 3.5 * 8
    assert usd_target_per_hour("h200", 2, CARD) == 3.5 * 8 * 2
    assert usd_target_per_hour(None, 1, CARD) == 0.0
    assert usd_target_per_hour("H100", 0, CARD) == 0.0
    assert usd_target_per_hour("UNKNOWN", 1, CARD) == 0.0


def _sum(weights):
    return round(sum(weights.values()), 9)


def test_one_ready_miner_owner_remainder_v1():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "miner-hk", ready=True, gpu_class="H200", gpu_workers=1),
    ]
    # v1 (fill off): miner earns 3.5*8 = 28 USD/hr of 100 -> owner gets 72
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=100.0,
        remainder_fill_max_mult=1.0,
    )
    assert scores.weights[1] == pytest.approx(28.0 / 100.0)
    assert scores.weights[0] == pytest.approx(72.0 / 100.0)
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_two_miners_split_proportionally_owner_zero_budget():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "a", ready=True, gpu_class="H100", gpu_workers=1),  # 24
        MinerInput(2, "b", ready=True, gpu_class="H200", gpu_workers=1),  # 28
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=1.0,
    )
    # budget 0 -> owner remainder 0 -> miners split the pot proportionally
    assert scores.weights[1] == pytest.approx(24.0 / 52.0)
    assert scores.weights[2] == pytest.approx(28.0 / 52.0)
    assert scores.weights.get(0, 0.0) == 0.0
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_not_ready_miner_earns_nothing():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "down", ready=False, gpu_class="H200", gpu_workers=1),
        MinerInput(2, "up", ready=True, gpu_class="H100", gpu_workers=1),
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=24.0,
    )
    assert 1 not in scores.weights or scores.weights[1] == 0.0
    assert scores.weights[2] == pytest.approx(1.0)


def test_nothing_ready_recycles_to_owner():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "down", ready=False, gpu_class="B200", gpu_workers=1),
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=1000.0,
    )
    assert scores.weights[0] == pytest.approx(1.0)
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_tenure_scales_earnings():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(
            1,
            "probation",
            ready=True,
            gpu_class="H200",
            gpu_workers=1,
            tenure=0.5,
        ),
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=28.0,
        remainder_fill_max_mult=1.0,
    )
    assert scores.weights[1] == pytest.approx(0.5)


def test_emission_pool_validated():
    with pytest.raises(ValueError):
        compute_weights(
            [],
            CARD,
            usd_per_alpha=1.0,
            window_hours=1.0,
            owner_uid=0,
            emission_pool_usd=0.0,
        )


def _one_h200(pool, mult):
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "miner-hk", ready=True, gpu_class="H200", gpu_workers=1),
    ]
    # target 3.5*8 = 28 USD per window
    return compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=pool,
        remainder_fill_max_mult=mult,
    )


def test_remainder_fill_off_by_default_matches_recycle():
    scores = _one_h200(100.0, 1.0)
    assert scores.fill_scale == pytest.approx(1.0)
    assert scores.weights[1] == pytest.approx(0.28)
    assert scores.weights[0] == pytest.approx(0.72)
    assert scores.paid_usd == {1: pytest.approx(28.0)}


def test_remainder_fill_capped_by_multiplier():
    scores = _one_h200(100.0, 1.5)
    assert scores.fill_scale == pytest.approx(1.5)
    assert scores.weights[1] == pytest.approx(0.42)
    assert scores.weights[0] == pytest.approx(0.58)
    assert scores.owner_weight == pytest.approx(0.58)
    assert scores.paid_usd == {1: pytest.approx(42.0)}
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_remainder_fill_stops_at_whole_pot():
    scores = _one_h200(100.0, 10.0)
    assert scores.fill_scale == pytest.approx(100.0 / 28.0)
    assert scores.weights[1] == pytest.approx(1.0)
    assert scores.owner_weight == 0.0
    assert scores.weights.get(0, 0.0) == 0.0
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_remainder_fill_keeps_proportions_between_miners():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "a", ready=True, gpu_class="H100", gpu_workers=1),  # 24
        MinerInput(2, "b", ready=True, gpu_class="H200", gpu_workers=1),  # 28
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=104.0,
        remainder_fill_max_mult=1.5,
    )
    assert scores.weights[1] / scores.weights[2] == pytest.approx(24 / 28)
    assert scores.weights[1] == pytest.approx(36.0 / 104.0)
    assert scores.weights[0] == pytest.approx(26.0 / 104.0)


def test_remainder_fill_no_effect_when_oversubscribed():
    scores = _one_h200(20.0, 2.0)  # target 28 > pool 20: pro rata
    assert scores.fill_scale == pytest.approx(1.0)
    assert scores.weights[1] == pytest.approx(1.0)
    assert scores.paid_usd == {1: pytest.approx(20.0)}


def test_remainder_fill_nothing_ready_still_recycles():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "down", ready=False, gpu_class="B200", gpu_workers=1),
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=1000.0,
        remainder_fill_max_mult=5.0,
    )
    assert scores.weights == {0: 1.0}
    assert scores.paid_usd == {}


def test_remainder_fill_rejects_multiplier_below_one():
    with pytest.raises(ValueError):
        _one_h200(100.0, 0.5)


def test_default_is_uncapped_fill_nothing_recycled():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(1, "a", ready=True, gpu_class="H100", gpu_workers=1),  # 24
        MinerInput(2, "b", ready=True, gpu_class="H200", gpu_workers=1),  # 28
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=1000.0,
    )
    assert scores.owner_weight == 0.0
    assert scores.weights.get(0, 0.0) == 0.0
    assert scores.weights[1] == pytest.approx(24.0 / 52.0)
    assert scores.weights[2] == pytest.approx(28.0 / 52.0)
    assert scores.fill_scale == pytest.approx(1000.0 / 52.0)
    assert sum(scores.paid_usd.values()) == pytest.approx(1000.0)
    assert _sum(scores.weights) == pytest.approx(1.0)


def test_default_tenure_still_ranks_but_pot_is_filled():
    miners = [
        MinerInput(0, "owner-hk", ready=False, gpu_class=None, gpu_workers=0),
        MinerInput(
            1, "new", ready=True, gpu_class="H200", gpu_workers=1, tenure=0.5
        ),
        MinerInput(2, "old", ready=True, gpu_class="H200", gpu_workers=1),
    ]
    scores = compute_weights(
        miners,
        CARD,
        usd_per_alpha=1.0,
        window_hours=1.0,
        owner_uid=0,
        emission_pool_usd=100.0,
    )
    assert scores.weights[1] == pytest.approx(1.0 / 3.0)
    assert scores.weights[2] == pytest.approx(2.0 / 3.0)
    assert scores.owner_weight == 0.0
