"""One readiness and GPU policy for every miner: no exception by UID.

Until v1.5.0 UID 56 (the retired owner staging miner) was forced ready and
had CC-off TDX GPUs counted. Both special cases are gone.
"""

import dataclasses
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import config
import validator_metrics as metrics
from chain_state import Miner
from test_infrastructure_validation import _healthy_cluster, _node
import validator as validator_module
from validator import Validator

_TDX_CC_OFF = {
    "nvidia.com/gpu.model": "B200",
    "nvidia.com/gpu.count": "8",
    "intel.feature.node.kubernetes.io/tdx": "true",
    "feature.node.kubernetes.io/cpu-security.tdx.enabled": "true",
    "nvidia.com/cc.mode": "tdx-off",
    "katacontainers.io/kata-runtime": "true",
}


def _cc_off_cluster(cid, hotkey):
    """A cluster whose GPU nodes are TDX hosts with CC off (no VFIO)."""
    cluster = {"id": cid, "labels": {"kubetee.ai/hotkey": hotkey}}
    cp = [
        _node(96, "1500Gi", ["etcd", "control-plane", "worker"])
        for _ in range(5)
    ]
    gpu = [
        _node(96, "1500Gi", ["worker"], dict(_TDX_CC_OFF)) for _ in range(2)
    ]
    return cluster, cp + gpu


def _validator(clusters, nodes, miners):
    obj = object.__new__(Validator)
    obj.config = SimpleNamespace(
        netuid=90, owner_uid=0, supplier_usd_per_day={}
    )
    obj.dry_run = True
    obj.hippius = None
    chain = MagicMock()
    chain.metagraph.return_value = miners
    chain.emissions.return_value = {}
    chain.refresh_miner_emission_share.return_value = 0.5
    chain.emission_vector_usable.return_value = (True, "")
    chain.last_pool_priced = True
    chain.emission_pool_usd.return_value = 1_000_000.0
    chain.alpha_out_emission.return_value = 1.0
    chain.moving_price.return_value = 0.01
    obj.chain = chain
    rancher = MagicMock()
    rancher.list_clusters.return_value = clusters
    rancher.cluster_id.side_effect = lambda c: c["id"]
    rancher.list_nodes.side_effect = lambda cid: nodes.get(cid, [])
    obj.rancher = rancher
    price = MagicMock()
    price.usd_per_alpha.return_value = 1.5
    price.tao_usd.return_value = 150.0
    obj.price_feed = price
    obj.targon = MagicMock()
    obj.targon.card.return_value = {}
    obj.market_for_epoch = lambda *a: {
        "floors": {},
        "source_epochs": {},
        "chutes_snapshot": None,
    }
    obj.effective_market = lambda market: {"B200": 5.0}
    obj._current_epoch_from_chain = lambda: 1
    obj._epoch = lambda: 100
    obj._tempo_from_chain = lambda: 360
    return obj


def _run(obj):
    recorded = {}
    with (
        patch("validator.fetch_published_payout", return_value=None),
        patch.object(
            metrics,
            "record_cycle",
            side_effect=lambda **kw: recorded.update(kw),
        ),
    ):
        obj.run_cycle()
    return recorded


def test_config_has_no_owner_miner_uid():
    assert not hasattr(config, "OWNER_MINER_UID")
    assert "owner_miner_uid" not in config.Config.__dataclass_fields__
    # The UID 0 burn sink is a different setting and stays.
    assert "owner_uid" in config.Config.__dataclass_fields__


def test_not_ready_uid_56_stays_not_ready_and_gets_no_weight(caplog):
    good, good_nodes = _healthy_cluster("hk3")
    good[0]["id"] = "c-3"
    off, off_nodes = _cc_off_cluster("c-56", "hk56")
    miners = [
        Miner(uid=0, hotkey="hk0", is_validator=True),
        Miner(uid=3, hotkey="hk3", is_validator=False),
        Miner(uid=56, hotkey="hk56", is_validator=False),
    ]
    obj = _validator(
        good + [off], {"c-3": good_nodes["c-1"], "c-56": off_nodes}, miners
    )
    with caplog.at_level("INFO", logger="kubetee-validator"):
        recorded = _run(obj)
    assert "override" not in caplog.text
    assert "miner uid=56 NOT ready" in caplog.text
    assert "miner uid=3 ready" in caplog.text
    weights = recorded["weights"]
    assert weights[56] == 0.0
    assert weights[3] > 0.0
    assert sum(weights.values()) == pytest.approx(1.0)
    assert recorded["earning"] == 1


@pytest.mark.parametrize("uid", [3, 56, 97])
def test_cc_off_tdx_gpus_never_qualify(uid):
    _, nodes = _cc_off_cluster("c-x", f"hk{uid}")
    obj = object.__new__(Validator)
    obj.rancher = MagicMock()
    obj.rancher.cluster_id.side_effect = lambda c: c["id"]
    clusters = [{"id": "c-x", "labels": {"kubetee.ai/hotkey": f"hk{uid}"}}]
    breakdown = obj._miner_gpu_breakdown(f"hk{uid}", clusters, {"c-x": nodes})
    assert breakdown == {}
    assert obj._miner_gpu_posture(
        f"hk{uid}", clusters, {"c-x": nodes}, True
    ) == (None, 0, {})


def test_cc_on_gpus_still_qualify():
    clusters, nodes = _healthy_cluster("hk3")
    obj = object.__new__(Validator)
    obj.rancher = MagicMock()
    obj.rancher.cluster_id.side_effect = lambda c: c["id"]
    breakdown = obj._miner_gpu_breakdown("hk3", clusters, nodes)
    assert breakdown == {"B200": 16}


def test_hopper_gpus_are_never_counted():
    """v1.6.0: an H200/H100 node adds nothing to a miner's GPU count."""
    clusters, nodes = _healthy_cluster("hk3")
    obj = object.__new__(Validator)
    obj.rancher = MagicMock()
    obj.rancher.cluster_id.side_effect = lambda c: c["id"]
    gpu = [
        n
        for n in nodes[clusters[0]["id"]]
        if "nvidia.com/gpu.model" in n["labels"]
    ]
    gpu[0]["labels"]["nvidia.com/gpu.model"] = "H200"
    assert obj._miner_gpu_breakdown("hk3", clusters, nodes) == {"B200": 8}
    gpu[1]["labels"]["nvidia.com/gpu.model"] = "H100"
    assert obj._miner_gpu_breakdown("hk3", clusters, nodes) == {}
    assert obj._miner_gpu_posture("hk3", clusters, nodes, True) == (
        None,
        0,
        {},
    )


@pytest.mark.parametrize(
    "vm_passthrough, kata_cc",
    [(True, False), (False, True), (False, False)],
)
def test_gpus_need_both_vfio_and_kata_cc(vm_passthrough, kata_cc):
    clusters, nodes = _healthy_cluster("hk3")
    obj = object.__new__(Validator)
    obj.rancher = MagicMock()
    obj.rancher.cluster_id.side_effect = lambda c: c["id"]
    real = validator_module.node_posture

    def profile(node):
        p = real(node)
        if p.gpu_class:
            return dataclasses.replace(
                p,
                vm_passthrough=vm_passthrough,
                kata_confidential_runtime=kata_cc,
            )
        return p

    with patch.object(validator_module, "node_posture", profile):
        assert obj._miner_gpu_breakdown("hk3", clusters, nodes) == {}
    # The same nodes with both flags real still qualify.
    assert obj._miner_gpu_breakdown("hk3", clusters, nodes) == {"B200": 16}
