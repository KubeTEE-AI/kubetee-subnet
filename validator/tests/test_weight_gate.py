"""F1 and F4: weights wait for a fresh good emission vector read, and the
cycle wires the vector read and the miner pool metrics the right way round.
"""

from unittest.mock import MagicMock, call, patch

import pytest

import chain_state
import validator_metrics as metrics
from chain_state import ChainState, Miner
from test_emission_metrics import _MINER_33, _chain, _info_full, _GAMMA
from test_infrastructure_validation import _healthy_cluster
from test_no_uid_exception import _run, _validator

_BOUND = ChainState.EMISSION_VECTOR_MAX_AGE_SECONDS


def test_bound_is_three_sn90_tempos():
    assert _BOUND == 3 * 360 * 12 == 12960


def _skips(reason="emission_vector"):
    value = metrics.SKIP.labels(reason)._value.get()
    return value


def _gated_validator(fake_subtensor):
    """A validator whose vector read and gate run on a real ChainState."""
    clusters, nodes = _healthy_cluster("hk3")
    miners = [
        Miner(uid=0, hotkey="hk0", is_validator=True),
        Miner(uid=3, hotkey="hk3", is_validator=False),
    ]
    obj = _validator(clusters, nodes, miners)
    real, _ = _chain(fake_subtensor)
    obj.chain.refresh_miner_emission_share.side_effect = (
        real.refresh_miner_emission_share
    )
    obj.chain.emission_vector_usable.side_effect = real.emission_vector_usable
    obj.dry_run = False
    obj._set_weights_once_per_epoch = MagicMock()
    return obj, real


def test_restart_with_failing_first_read_sets_no_weights(caplog):
    fake = MagicMock()
    fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
    obj, real = _gated_validator(fake)
    before = _skips()
    with caplog.at_level("WARNING", logger="kubetee-validator"):
        recorded = _run(obj)
    obj._set_weights_once_per_epoch.assert_not_called()
    assert recorded == {}  # the cycle stops before record_cycle
    assert real.emission_vector is None
    assert real.miner_emission_share == 0.5
    assert _skips() == before + 1
    assert "skip cycle: no set_weights: no good emission vector read" in (
        caplog.text
    )
    assert "latest read: error" in caplog.text

    # The next read succeeds: weights are set from the live share.
    fake.subnets.subnet_emission_weights.side_effect = None
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    recorded = _run(obj)
    obj._set_weights_once_per_epoch.assert_called_once()
    assert (
        recorded["weights"] == obj._set_weights_once_per_epoch.call_args[0][0]
    )
    assert real.miner_emission_share == pytest.approx(0.4459, abs=1e-4)
    assert _skips() == before + 1


def test_unusable_first_read_also_blocks_weights():
    fake = MagicMock()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, extra=1
    )  # one part over u64::MAX
    obj, real = _gated_validator(fake)
    _run(obj)
    obj._set_weights_once_per_epoch.assert_not_called()
    assert real.last_emission_read == "unusable"
    assert real.emission_vector_usable() == (
        False,
        "no good emission vector read since start (latest read: unusable)",
    )


def test_last_good_read_older_than_the_bound_skips(caplog):
    clock = [1000.0]
    fake = MagicMock()
    fake.subnets.subnet_emission_weights.return_value = _info_full(
        _MINER_33, _GAMMA
    )
    with patch.object(chain_state.time, "monotonic", lambda: clock[0]):
        obj, real = _gated_validator(fake)
        _run(obj)
        assert obj._set_weights_once_per_epoch.call_count == 1

        # Reads fail from here on; the last good read ages.
        fake.subnets.subnet_emission_weights.side_effect = RuntimeError("rpc")
        clock[0] += _BOUND  # exactly at the bound: still usable
        _run(obj)
        assert obj._set_weights_once_per_epoch.call_count == 2
        assert real.emission_vector_age_seconds() == _BOUND

        clock[0] += 1  # one second past the bound
        before = _skips()
        with caplog.at_level("WARNING", logger="kubetee-validator"):
            _run(obj)
        assert obj._set_weights_once_per_epoch.call_count == 2
        assert _skips() == before + 1
        assert "last good emission vector read is 12961s old" in caplog.text
        assert "bound 12960s, latest read: error" in caplog.text

        # A good read resets the age.
        fake.subnets.subnet_emission_weights.side_effect = None
        _run(obj)
        assert obj._set_weights_once_per_epoch.call_count == 3
        assert real.emission_vector_age_seconds() == 0


def test_run_cycle_refreshes_the_vector_and_passes_pool_then_owed():
    clusters, nodes = _healthy_cluster("hk3")
    miners = [
        Miner(uid=0, hotkey="hk0", is_validator=True),
        Miner(uid=3, hotkey="hk3", is_validator=False),
    ]
    obj = _validator(clusters, nodes, miners)
    obj.chain.emission_pool_usd.return_value = 1000.0
    with patch.object(metrics, "record_miner_pool") as record:
        _run(obj)
    names = [c[0] for c in obj.chain.mock_calls]
    assert obj.chain.refresh_miner_emission_share.call_args == call(90)
    # The share is read before the pool is priced from it.
    assert names.index("refresh_miner_emission_share") < names.index(
        "emission_pool_usd"
    )
    record.assert_called_once()
    pool, owed, priced = record.call_args[0]
    assert pool == 1000.0
    assert 0.0 < owed < pool
    assert priced is True
