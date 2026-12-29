"""DRY_RUN: a full publisher cycle that reads everything and writes nothing.

A rehearsal runs beside the live validator with the owner's settings, so a
dry run must hold back every published object and set_weights. The tests
watch the requests that would leave the process, not calls to a mock.
"""

import re
import urllib.error
import urllib.request
from unittest.mock import MagicMock, patch

import pytest

import validator as validator_module
from chain_state import Miner
from test_infrastructure_validation import _healthy_cluster
from test_v140_pricing import chutes, raw_rows
from validator import Validator

BLOCK, TEMPO = 36_001, 360
EPOCH = BLOCK // TEMPO
PUBLISHED = {
    "market.json",
    "price-card.json",
    "payout.json",
    "dashboard.json",
    "index.html",
}


def _chain():
    chain = MagicMock()
    chain._subtensor.block = BLOCK
    chain.epoch_progress.return_value = (TEMPO, 1, 359)
    chain.weights_rate_limit.return_value = 100
    chain.metagraph.return_value = [
        Miner(uid=0, hotkey="hk0", is_validator=True),
        Miner(uid=3, hotkey="hk3", is_validator=False),
        Miner(uid=7, hotkey="hk7", is_validator=False),
    ]
    chain.emissions.return_value = {}
    chain.refresh_miner_emission_share.return_value = 0.5
    chain.emission_vector_usable.return_value = (True, "")
    chain.last_pool_priced = True
    chain.emission_pool_usd.return_value = 1_000_000.0
    chain.alpha_out_emission.return_value = 1.0
    chain.moving_price.return_value = 0.01
    chain.spot_price.return_value = 0.01
    chain.hyperparams.return_value = {}
    return chain


def _rancher():
    clusters, nodes = _healthy_cluster("hk3")
    rancher = MagicMock()
    rancher.list_clusters.return_value = clusters
    rancher.cluster_id.side_effect = lambda c: c["id"]
    rancher.list_nodes.side_effect = lambda cid: nodes.get(cid, [])
    return rancher


def _publisher_config(monkeypatch, tmp_path):
    for name, value in {
        "SUBNET_NETUID": "90",
        "VALIDATOR_HOTKEY_SEED": "seed",
        "RANCHER_URL": "https://rancher.example.com",
        "RANCHER_BEARER_TOKEN": "token",
        "TAOSTATS_API_KEY": "key",
        "KUBETEE_HIPPIUS_ACCESS_KEY": "ak",
        "KUBETEE_HIPPIUS_SECRET_KEY": "sk",
        "KUBETEE_LIUM_CACHE": str(tmp_path / "lium.json"),
    }.items():
        monkeypatch.setenv(name, value)
    return validator_module.load_config()


def _one_publisher_cycle(monkeypatch, tmp_path, dry_run):
    """Start a publisher, run one cycle; return (written keys, chain)."""
    written = []

    def urlopen(request, *args, **kwargs):
        if request.get_method() == "GET":
            raise urllib.error.URLError("nothing is published yet")
        written.append(request.full_url.rsplit("/", 1)[1])
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b""
        return response

    config = _publisher_config(monkeypatch, tmp_path)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    chain, targon, price = _chain(), MagicMock(), MagicMock()
    targon.card.return_value = {"B300": 12.0, "B200": 8.0}
    targon.resolve_per_card_usd.return_value = ({"B300": 6.0}, "live")
    price.usd_per_alpha.return_value = 1.5
    price.tao_usd.return_value = price.last_tao_usd = 150.0
    with (
        patch("validator.ChainState", return_value=chain),
        patch("validator.RancherClient", return_value=_rancher()),
        patch("validator.PriceFeed", return_value=price),
        patch("validator.TargonPayoutFeed", return_value=targon),
        patch("validator.fetch_targon_snapshot_rows", return_value=raw_rows()),
        patch(
            "validator.fetch_lium_per_card_usd",
            return_value={"B300": 5.0, "B200": 3.0},
        ),
        patch(
            "validator.ChutesEarningsFeed.snapshot",
            return_value=chutes({"B300": 8, "B200": 7}, EPOCH),
        ),
    ):
        Validator(config, dry_run=dry_run, once=True).run_forever()
    return written, chain


def test_live_cycle_publishes_and_sets_weights(monkeypatch, tmp_path):
    """The control: the same cycle writes everything when it is not dry."""
    written, chain = _one_publisher_cycle(monkeypatch, tmp_path, False)
    assert set(written) == PUBLISHED
    chain.set_weights.assert_called_once()


def test_dry_run_publishes_nothing_and_sets_no_weights(monkeypatch, tmp_path):
    written, chain = _one_publisher_cycle(monkeypatch, tmp_path, True)
    assert written == []
    chain.set_weights.assert_not_called()


def test_dry_run_logs_the_weights_the_live_run_sets(
    monkeypatch, tmp_path, caplog
):
    _, chain = _one_publisher_cycle(monkeypatch, tmp_path, False)
    live = {u: w for u, w in chain.set_weights.call_args.args[1].items() if w}
    assert set(live) == {0, 3}
    with caplog.at_level("INFO", logger="kubetee-validator"):
        _one_publisher_cycle(monkeypatch, tmp_path, True)
    line = re.search(r"dry-run: .*would set_weights.*", caplog.text).group()
    assert f"epoch {EPOCH} " in line
    assert f"block={BLOCK}" in line
    # Full precision, and only the weights that are not zero.
    assert line.endswith(repr(live))


def _started_with(monkeypatch, tmp_path, value):
    """Run main() with DRY_RUN=value; return (exit code, Validator)."""
    _publisher_config(monkeypatch, tmp_path)
    monkeypatch.delenv("RANCHER_BEARER_TOKEN")
    monkeypatch.delenv("ONCE", raising=False)
    if value is None:
        monkeypatch.delenv("DRY_RUN", raising=False)
    else:
        monkeypatch.setenv("DRY_RUN", value)
    with (
        patch("validator.metrics.start_metrics_server"),
        patch("validator.Validator") as started,
    ):
        return validator_module.main(), started


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", " ON "])
def test_dry_run_is_on(monkeypatch, tmp_path, value):
    code, started = _started_with(monkeypatch, tmp_path, value)
    assert code == 0
    assert started.call_args.kwargs["dry_run"] is True


@pytest.mark.parametrize("value", [None, "", "0", "false", "no", "off"])
def test_dry_run_is_off(monkeypatch, tmp_path, value):
    code, started = _started_with(monkeypatch, tmp_path, value)
    assert code == 0
    assert started.call_args.kwargs["dry_run"] is False


def test_a_dry_run_value_we_do_not_know_stops_the_start(
    monkeypatch, tmp_path, capsys
):
    """A typo must not start a second live validator."""
    code, started = _started_with(monkeypatch, tmp_path, "ture")
    assert code == 2
    started.assert_not_called()
    assert "DRY_RUN" in capsys.readouterr().err
