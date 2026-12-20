"""v1.6.1: the publisher survives an upgrade or restart with Lium down.

2026-12-13: v1.6.0 started on a fresh pod (no Lium cache), Lium answered
HTTP 403, and the previous ``market.json`` had been written by v1.5.0 (it
names Hopper, so v1.6.0 does not accept it). The Lium fallback then read
``previous["source_epochs"]["lium"]`` of an empty dict and the cycle died.
The fixture is that published object, unchanged.
"""

import copy
import json
import logging
import os
import urllib.error
from unittest.mock import patch

import pytest

import validator_metrics as metrics
from market_snapshot import (
    GPU_TYPES,
    LIUM_MAX_AGE_EPOCHS,
    STALE_WARN_EPOCHS,
    carried_lium,
    market_price,
    parse_market_snapshot,
    provider_rates,
    source_ages,
)
from test_v140_pricing import _publisher, chutes

FIXTURE = os.path.join(
    os.path.dirname(__file__), "fixtures", "market_v150_epoch26974.json"
)
EPOCH = 26975
TEMPO = 360
FLOORS = {"B200": 5.0, "B300": 6.0, "RTX6000": 1.2}


def v150_object():
    with open(FIXTURE, encoding="utf-8") as handle:
        return json.load(handle)


def lium_403(*_args, **_kwargs):
    raise urllib.error.HTTPError(
        "https://grafana.lium.io/api/ds/query", 403, "Forbidden", {}, None
    )


def run_publisher(published, tmp_path, epoch=EPOCH, env=None):
    """One epoch-opening read on a fresh v1.6.1 publisher pod."""
    obj = _publisher()
    obj.config.usd_floor_override = dict(FLOORS)
    raw = v150_object()

    def get_public(key):
        if published is None:
            raise OSError("store unreachable")
        return copy.deepcopy(published)

    fresh_chutes = chutes(
        {"B200": 5.8264716802786785, "RTX6000": 1.3041353179349524}, epoch
    )
    with (
        patch("hippius_store._get_public", side_effect=get_public),
        patch(
            "validator.fetch_targon_snapshot_rows",
            return_value=raw["targon_raw"],
        ),
        patch("validator.fetch_lium_per_card_usd", side_effect=lium_403),
        patch.object(obj.chutes_feed, "snapshot", return_value=fresh_chutes),
        patch.object(obj, "_publisher_floors", return_value=dict(FLOORS)),
        patch.dict(
            "os.environ",
            {"KUBETEE_LIUM_CACHE": str(tmp_path / "none.json"), **(env or {})},
        ),
    ):
        shared = obj.market_for_epoch(epoch, epoch * TEMPO, TEMPO, 148.0)
    return obj, shared


def test_v150_object_is_what_v160_rejected():
    raw = v150_object()
    assert set(raw["providers"]["lium"]) - set(GPU_TYPES) == {"H100", "H200"}
    assert raw["source_epochs"]["lium"] == 26923
    assert parse_market_snapshot(raw, raw["epoch"]) is None


def test_upgrade_with_lium_403_and_no_cache_publishes(tmp_path, caplog):
    """Today exactly: v1.5.0 previous, no Lium cache, Lium 403."""
    raw = v150_object()
    with caplog.at_level(logging.WARNING):
        obj, shared = run_publisher(raw, tmp_path)
    # Lium rows of the rewarded classes, with their true source epoch.
    assert provider_rates(shared, "lium") == {
        klass: raw["providers"]["lium"][klass]["maxPrice"]
        for klass in ("B200", "B300", "RTX6000")
    }
    assert shared["source_epochs"] == {
        "targon": EPOCH,
        "lium": 26923,
        "chutes": EPOCH,
    }
    # No retired class anywhere a v1.4.x/v1.5.0 reader looks: it rebuilds
    # the Targon rows from targon_raw and rejects the object on a mismatch.
    for rows in (*shared["providers"].values(), shared["targon_raw"]):
        assert rows and not set(rows) - set(GPU_TYPES)
    assert set(shared["targon_raw"]) == set(shared["providers"]["targon"])
    assert parse_market_snapshot(shared, EPOCH) is not None
    written = [call.args for call in obj.hippius.put_json.call_args_list]
    assert [args for args in written if args[0] == "market.json"] == [
        ("market.json", shared)
    ]
    # Average of Targon 1.20, carried Lium 1.3425 and Chutes 1.3041.
    assert market_price("RTX6000", shared) == pytest.approx(
        (1.2 + 1.342502792680975 + 1.3041353179349524) / 3
    )
    assert "carrying rates of epoch 26923 (52 epochs old)" in caplog.text
    assert "market source lium is stale" in caplog.text
    assert metrics.MARKET_SOURCE_AGE.labels(provider="lium")._value.get() == 52
    assert (
        metrics.MARKET_SOURCE_STALE.labels(provider="lium")._value.get() == 1
    )
    assert (
        metrics.MARKET_SOURCE_STALE.labels(provider="targon")._value.get() == 0
    )


def test_no_retained_lium_anywhere_publishes_without_lium(tmp_path, caplog):
    """No cache, no previous, store unreachable: Lium is left out."""
    with caplog.at_level(logging.WARNING):
        obj, shared = run_publisher(None, tmp_path)
    assert shared["providers"]["lium"] == {}
    assert shared["source_epochs"]["lium"] == EPOCH
    assert parse_market_snapshot(shared, EPOCH) is not None
    # Targon Target 1.20, Chutes 1.3041, floor 1.20.
    assert market_price("RTX6000", shared) == pytest.approx(
        (1.2 + 1.3041353179349524) / 2
    )
    # B300: Targon alone. B200: average of Targon 4.6351 and Chutes 5.8265.
    assert market_price("B300", shared) == pytest.approx(6.952704936750611)
    assert market_price("B200", shared) == pytest.approx(
        (4.635136624500407 + 5.8264716802786785) / 2
    )
    assert "publishing without Lium" in caplog.text
    assert "market source lium is absent" in caplog.text
    assert (
        metrics.MARKET_SOURCE_CLASSES.labels(provider="lium")._value.get() == 0
    )
    assert (
        metrics.MARKET_SOURCE_STALE.labels(provider="lium")._value.get() == 1
    )
    # An empty observation is not written to the local cache.
    assert not (tmp_path / "none.json").exists()


def test_lium_older_than_the_limit_is_not_carried(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        _obj, shared = run_publisher(
            v150_object(), tmp_path, env={"KUBETEE_LIUM_MAX_AGE_EPOCHS": "51"}
        )
    assert shared["providers"]["lium"] == {}
    assert "over the limit of 51" in caplog.text
    _obj, shared = run_publisher(
        v150_object(), tmp_path, epoch=26923 + LIUM_MAX_AGE_EPOCHS
    )
    assert shared["source_epochs"]["lium"] == 26923
    _obj, shared = run_publisher(
        v150_object(), tmp_path, epoch=26923 + LIUM_MAX_AGE_EPOCHS + 1
    )
    assert shared["providers"]["lium"] == {}


def test_long_outage_same_version_carries_from_published(tmp_path):
    """A pod down for more than one epoch has no accepted previous either."""
    _obj, first = run_publisher(v150_object(), tmp_path)
    _obj, later = run_publisher(first, tmp_path, epoch=EPOCH + 5)
    assert later["source_epochs"]["lium"] == 26923
    assert provider_rates(later, "lium") == provider_rates(first, "lium")


def test_cache_without_source_epoch_is_ignored_not_fatal(tmp_path):
    obj = _publisher()
    with patch("validator.fetch_published_raw", return_value=None):
        rates, source = obj._lium_fallback(
            EPOCH, {}, {"B300": 5.0}, -1, OSError("down")
        )
    assert (rates, source) == ({}, EPOCH)


def test_newest_retained_lium_wins_and_hopper_is_dropped():
    obj = _publisher()
    previous = {
        "providers": {"lium": {"B300": {"maxPrice": 6.0}}},
        "source_epochs": {"lium": EPOCH - 3},
    }
    with patch("validator.fetch_published_raw") as published:
        rates, source = obj._lium_fallback(
            EPOCH,
            previous,
            {"B300": 7.0, "H200": 3.0},
            EPOCH - 1,
            OSError("down"),
        )
    published.assert_not_called()
    assert (rates, source) == ({"B300": 7.0}, EPOCH - 1)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda raw: raw.update(version=2),
        lambda raw: raw["source_epochs"].update(lium=EPOCH + 1),
        lambda raw: raw["source_epochs"].update(lium="26923"),
        lambda raw: raw["source_epochs"].pop("lium"),
        lambda raw: raw.update(epoch=EPOCH + 1),
        lambda raw: raw["providers"].update(lium=[1, 2]),
        lambda raw: raw["providers"].update(lium={"H200": {"maxPrice": 3}}),
        lambda raw: raw["providers"].update(lium={"B300": {"maxPrice": 0}}),
    ],
)
def test_carried_lium_rejects_unusable_objects(mutate):
    raw = v150_object()
    assert carried_lium(raw, EPOCH) is not None
    mutate(raw)
    assert carried_lium(raw, EPOCH) is None


def test_carried_lium_rejects_non_objects():
    for raw in (None, [], "x", {}, {"version": 3}):
        assert carried_lium(raw, EPOCH) is None


def test_fresh_sources_are_not_stale():
    snapshot = {
        "epoch": 10,
        "source_epochs": {
            "targon": 10,
            "lium": 10 - STALE_WARN_EPOCHS,
            "chutes": 9,
        },
    }
    assert source_ages(snapshot) == {
        "targon": 0,
        "lium": STALE_WARN_EPOCHS,
        "chutes": 1,
    }
    classes = {"targon": 3, "lium": 3, "chutes": 2}
    assert (
        metrics.record_market_sources(
            source_ages(snapshot), classes, STALE_WARN_EPOCHS
        )
        == []
    )
    snapshot["source_epochs"]["lium"] -= 1
    assert metrics.record_market_sources(
        source_ages(snapshot), classes, STALE_WARN_EPOCHS
    ) == ["lium"]
