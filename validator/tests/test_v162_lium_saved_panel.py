"""v1.6.2: Lium is read through the saved query of its public dashboard.

Lium refuses ad-hoc SQL without signing in (HTTP 403 since 2026-12) and
runs only the saved queries of its public dashboards. Fixtures, trimmed:
the dashboard definition and the panel 7 response of 2026-12-13.
"""

import copy
import io
import json
import os
import urllib.error

import pytest

import market_pricing as mp
from market_pricing import (
    MarketFeedError,
    fetch_lium_per_card_usd,
    parse_panel_response,
    saved_panel_query,
)

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "lium")


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as handle:
        return json.load(handle)


def dashboard():
    return load("dashboard_provider_pricing_v1.json")


def response():
    return load("panel7_response_2026-12-13.json")


def panel7(dash):
    return [p for p in dash["dashboard"]["panels"] if p["id"] == 7][0]


def set_cell(payload, gpu_type, column, value):
    frame = payload["results"]["A"]["frames"][0]
    names = [f["name"] for f in frame["schema"]["fields"]]
    row = frame["data"]["values"][0].index(gpu_type)
    frame["data"]["values"][names.index(column)][row] = value


class _Http:
    """urlopen stand-in: records requests, serves the two fixtures."""

    def __init__(self, dash=None, resp=None, query_error=None):
        self.dash = dashboard() if dash is None else dash
        self.resp = response() if resp is None else resp
        self.query_error = query_error
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        if request.get_method() == "GET":
            return io.BytesIO(json.dumps(self.dash).encode())
        if self.query_error is not None:
            raise self.query_error
        return io.BytesIO(json.dumps(self.resp).encode())


# --- the query ---------------------------------------------------------------


def test_query_is_lium_saved_sql_with_only_the_two_variables_set():
    saved = panel7(dashboard())["targets"][0]["rawSql"]
    query = saved_panel_query(dashboard())
    assert query["rawSql"] == saved.replace(
        "${gpu_type:sqlstring}", "'All'"
    ).replace("${tier:sqlstring}", "'All'")
    # Byte for byte what Lium reported as executed on 2026-12-13.
    executed = response()["results"]["A"]["frames"][0]["schema"]["meta"][
        "executedQueryString"
    ]
    assert query["rawSql"] == executed
    assert "$" not in query["rawSql"]
    assert set(query) == {"refId", "datasource", "rawSql", "format"}
    assert query["datasource"] == mp._LIUM_DATASOURCE


def test_fetch_sends_two_anonymous_requests_and_no_sql_of_its_own(
    monkeypatch,
):
    http = _Http()
    monkeypatch.setattr(mp.urllib.request, "urlopen", http)
    monkeypatch.setattr(mp.time, "time", lambda: 1_797_000_000.0)
    rates = fetch_lium_per_card_usd()
    (get, t1), (post, t2) = http.requests
    assert get.full_url == mp._LIUM_DASHBOARD_URL and get.data is None
    assert post.full_url == "https://grafana.lium.io/api/ds/query"
    assert t1 == t2 == 30
    body = json.loads(post.data)
    assert body == {
        "queries": [saved_panel_query(dashboard())],
        "from": str(1_797_000_000_000 - 7 * 86_400_000),
        "to": "1797000000000",
    }
    for request in (get, post):
        sent = {k.lower() for k in request.headers}
        assert not sent & {"cookie", "authorization"}
    # Same statistic and class rules as before: Earned p75; B300 from the
    # SXM6 AC row only (PC is 7.1672); other classes their highest SKU.
    assert rates == pytest.approx(
        {
            "B300": 6.607286518396485,
            "B200": 5.794999999999995,
            "RTX6000": 1.4357954545454557,
            "H200": 3.277073447893568,
            "H100": 1.8886904761904761,
        }
    )


# --- fail closed: the dashboard definition -----------------------------------


def _no_panel(dash):
    dash["dashboard"]["panels"] = [
        p for p in dash["dashboard"]["panels"] if p["id"] != 7
    ]


def _two_panels(dash):
    dash["dashboard"]["panels"].append(copy.deepcopy(panel7(dash)))


def _sql(old, new):
    def mutate(dash):
        target = panel7(dash)["targets"][0]
        assert old in target["rawSql"]
        target["rawSql"] = target["rawSql"].replace(old, new)

    return mutate


def _target(**changes):
    def mutate(dash):
        panel7(dash)["targets"][0].update(changes)

    return mutate


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda dash: dash.pop("dashboard"), "no dashboard definition"),
        (_no_panel, "earnings panel not found"),
        (_two_panels, "earnings panel not found"),
        (lambda dash: panel7(dash).update(targets=[]), "no single query"),
        (
            lambda dash: panel7(dash)["targets"].append({"refId": "B"}),
            "no single query",
        ),
        (
            _target(datasource={"type": "x", "uid": "other"}),
            "datasource changed",
        ),
        (_target(format="time_series"), "query shape changed"),
        (_target(rawSql=None), "no saved SQL"),
        (_target(rawSql="x" * 9000), "no saved SQL"),
        # The statistic itself: any of these edits stops the feed.
        (_sql("percentile_cont(0.75)", "percentile_cont(0.90)"), "changed"),
        (_sql("0.95 * avg(", "0.90 * avg("), "changed"),
        (_sql("interval '7 days'", "interval '30 days'"), "changed"),
        (_sql("count(*) >= 96", "count(*) >= 1"), "changed"),
        (_sql("HAVING count(*) >= 3", "HAVING count(*) >= 1"), "changed"),
        (_sql('AS "Earned p75"', 'AS "Earned"'), "changed"),
        (_sql("${tier:sqlstring} = 'All' OR ", ""), "changed"),
        (_sql("${gpu_type:sqlstring}", "$gpu_type"), "changed"),
        (_sql("ORDER BY sum(gpu_count) DESC", "LIMIT $__limit"), "variable"),
        (
            _sql(
                "ORDER BY sum(gpu_count) DESC",
                "AND ${region:sqlstring} = 'x'",
            ),
            "variable",
        ),
        (_sql("ORDER BY sum(gpu_count) DESC", "; SELECT 1"), "one SELECT"),
        (_sql("WITH node7 AS (", "SELECT 1; WITH node7 AS ("), "one SELECT"),
    ],
)
def test_changed_dashboard_fails_closed_before_any_query(
    monkeypatch, mutate, message
):
    dash = dashboard()
    mutate(dash)
    http = _Http(dash=dash)
    monkeypatch.setattr(mp.urllib.request, "urlopen", http)
    with pytest.raises(MarketFeedError, match=message):
        fetch_lium_per_card_usd()
    assert [r.get_method() for r, _ in http.requests] == ["GET"]


def test_whitespace_only_edit_of_the_saved_query_is_accepted():
    dash = dashboard()
    target = panel7(dash)["targets"][0]
    target["rawSql"] = target["rawSql"].replace("\n", "\n  ")
    assert saved_panel_query(dash)["rawSql"].count("'All'") >= 4


# --- fail closed: the response ------------------------------------------------


def _drop_field(name):
    def mutate(payload):
        frame = payload["results"]["A"]["frames"][0]
        names = [f["name"] for f in frame["schema"]["fields"]]
        index = names.index(name)
        del frame["schema"]["fields"][index]
        del frame["data"]["values"][index]

    return mutate


def _cell(gpu_type, column, value):
    return lambda payload: set_cell(payload, gpu_type, column, value)


B300 = "NVIDIA B300 SXM6 AC"
RTX = "NVIDIA RTX PRO 6000 Blackwell Server Edition"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda p: p.update(results={}), "no query result"),
        (lambda p: p["results"]["A"].update(status=500), "no query result"),
        (lambda p: p["results"]["A"].update(frames=[]), "one data frame"),
        (
            lambda p: p["results"]["A"]["frames"].append({}),
            "one data frame",
        ),
        (
            lambda p: p["results"]["A"]["frames"][0].pop("data"),
            "malformed",
        ),
        (_drop_field("GPU type"), "expected columns"),
        (_drop_field("Earned p75"), "expected columns"),
        (_drop_field("Nodes"), "expected columns"),
        (
            lambda p: p["results"]["A"]["frames"][0]["data"]["values"][
                0
            ].pop(),
            "expected columns",
        ),
        (_cell(B300, "Earned p75", None), "implausible earned rate"),
        (_cell(B300, "Earned p75", "6.6"), "implausible earned rate"),
        (_cell(B300, "Earned p75", -1.0), "implausible earned rate"),
        (_cell(B300, "Earned p75", float("nan")), "implausible earned rate"),
        (_cell(B300, "Earned p75", float("inf")), "implausible earned rate"),
        (_cell(B300, "Earned p75", 660.7), "implausible earned rate"),
        (_cell(RTX, "Earned p75", True), "implausible earned rate"),
        (_cell(B300, "Nodes", 2), "implausible node count"),
        (_cell(RTX, "Nodes", None), "implausible node count"),
        (_cell("NVIDIA B200", "Nodes", 55.0), "implausible node count"),
    ],
)
def test_bad_response_fails_closed(mutate, message):
    payload = response()
    mutate(payload)
    with pytest.raises(MarketFeedError, match=message):
        parse_panel_response(payload)


def test_unpriced_gpu_types_are_not_checked_and_zero_is_skipped():
    payload = response()
    set_cell(payload, "NVIDIA L40S", "Earned p75", None)
    set_cell(payload, "NVIDIA GeForce RTX 5090", "Nodes", 1)
    # A type nobody rented in 7 days earns exactly 0: skipped, as before.
    set_cell(payload, "NVIDIA RTX 6000 Ada Generation", "Earned p75", 0)
    assert parse_panel_response(payload)["RTX6000"] == pytest.approx(
        1.4357954545454557
    )


def test_oversized_or_non_json_answers_fail_closed(monkeypatch):
    monkeypatch.setattr(
        mp.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(b" " * (2 * 1024 * 1024 + 1)),
    )
    with pytest.raises(MarketFeedError, match="too large"):
        fetch_lium_per_card_usd()
    monkeypatch.setattr(
        mp.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(b"<html>"),
    )
    with pytest.raises(MarketFeedError, match="not JSON"):
        fetch_lium_per_card_usd()


def test_http_403_on_the_query_propagates_to_the_carry_path(monkeypatch):
    error = urllib.error.HTTPError(
        "https://grafana.lium.io/api/ds/query", 403, "Forbidden", {}, None
    )
    http = _Http(query_error=error)
    monkeypatch.setattr(mp.urllib.request, "urlopen", http)
    with pytest.raises(urllib.error.HTTPError):
        fetch_lium_per_card_usd()


# --- the publisher -------------------------------------------------------------


def _publish(monkeypatch, tmp_path, http, epoch=26980):
    from unittest.mock import patch

    from test_v140_pricing import _publisher, chutes
    from test_v161_publisher_feed_down import FLOORS, TEMPO, v150_object

    obj = _publisher()
    monkeypatch.setattr(mp.urllib.request, "urlopen", http)
    monkeypatch.setenv("KUBETEE_LIUM_CACHE", str(tmp_path / "lium.json"))
    published = v150_object()
    with (
        patch("hippius_store._get_public", return_value=published),
        patch(
            "validator.fetch_targon_snapshot_rows",
            return_value=published["targon_raw"],
        ),
        patch.object(
            obj.chutes_feed,
            "snapshot",
            return_value=chutes({"B200": 5.8265, "RTX6000": 1.3041}, epoch),
        ),
        patch.object(obj, "_publisher_floors", return_value=dict(FLOORS)),
    ):
        return obj.market_for_epoch(epoch, epoch * TEMPO, TEMPO, 148.0)


def test_publisher_reads_lium_fresh_again(monkeypatch, tmp_path):
    from market_snapshot import (
        GPU_TYPES,
        parse_market_snapshot,
        provider_rates,
    )

    shared = _publish(monkeypatch, tmp_path, _Http())
    assert shared["source_epochs"]["lium"] == shared["epoch"] == 26980
    assert provider_rates(shared, "lium") == pytest.approx(
        {
            "B300": 6.607286518396485,
            "B200": 5.794999999999995,
            "RTX6000": 1.4357954545454557,
        }
    )
    assert not set(shared["providers"]["lium"]) - set(GPU_TYPES)
    assert parse_market_snapshot(shared, 26980) is not None
    assert mp.load_lium_cache_epoch() == 26980


def test_publisher_carries_lium_when_the_saved_query_changed(
    monkeypatch, tmp_path
):
    """A changed dashboard or a 403 lands in the v1.6.1 carry path."""
    dash = dashboard()
    _sql("percentile_cont(0.75)", "percentile_cont(0.50)")(dash)
    refused = urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
    for http in (_Http(dash=dash), _Http(query_error=refused)):
        shared = _publish(monkeypatch, tmp_path, http)
        assert shared["source_epochs"]["lium"] == 26923
        assert shared["providers"]["lium"]["B300"] == {
            "maxPrice": 6.466026711185308
        }
