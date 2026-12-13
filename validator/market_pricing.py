"""Lium marketplace pricing feed — selected by the price card (v1.3.3).

When the published price card's ``pricing.lium`` switch is on the effective
per-class price becomes

    max(static floor, (1 + MARKET_MARKUP_FRAC) * highest(Lium, Targon))

with NO card ceiling (owner decision 2026-10-29: an above-card market pays
market + 10%). The static floor always holds: when both feeds price a
class below the floor — or both are dark for it — the class pays the floor.

Lium input (owner decision 2026-11-07):
- field: **Earned p75** from "Utilisation and earnings by GPU type, last
  7 days" (panel 7 of grafana.lium.io's "Price your GPUs" dashboard),
  with its GPU type variable set to All. This is estimated rental earnings
  per listed GPU-hour: 95% of asking price while rented; idle pay excluded.
- SKU rule: B300 uses ONLY `NVIDIA B300 SXM6 AC`; every B300 PC row is
  ineligible, independent of its price. Other multi-SKU classes take their
  highest type value.
- source: Lium's public Grafana (`grafana.lium.io`), anonymous read. Since
  v1.6.2 the validator sends the panel's own saved query (read from the
  dashboard definition `provider-pricing-v1`), never SQL of its own: Lium
  refuses ad-hoc queries without signing in.

The legacy `TargonPayoutFeed` uses Maximum (`maxPrice`) only. The shared
snapshot uses /targets PAYOUT/h (`unitRate`) and, when hourly is missing or
<= 0, the TDX VM row's Target price (`targetPrice`); never Maximum.

v1.3.3 ships this DORMANT (card switch ``pricing.lium`` defaults to false):
no Lium request is ever made, and `TargonPayoutFeed.effective_card()` stays
byte-identical to v1.3.0 (floor-clamped, card-capped) until the owner flips
the switch on the published card (`scripts/set_pricing_flags.py --lium on`)
— every v1.3.3+ validator then adopts market + 10% on its next epoch read.
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.request

# The markup over the winning market price (the "+10%").
MARKET_MARKUP_FRAC = 0.10
CACHE_METRIC = "lium-earned-p75-7d"

_LIUM_QUERY_URL = "https://grafana.lium.io/api/ds/query"
# Lium runs, without signing in, only the saved queries of its public
# dashboards (ad-hoc SQL is refused with HTTP 403 since 2026-12). The
# validator therefore sends no SQL of its own: it reads the saved query of
# the "Utilisation and earnings by GPU type, last 7 days" panel from the
# dashboard definition and sends that back unchanged, with the dashboard's
# two variables set to All.
_LIUM_DASHBOARD_URL = (
    "https://grafana.lium.io/api/dashboards/uid/provider-pricing-v1"
)
_LIUM_PANEL_ID = 7
_LIUM_DATASOURCE = {
    "type": "grafana-postgresql-datasource",
    "uid": "eflbe16w0qigwd",
}
_USER_AGENT = "kubetee-validator/0.1"
_TIMEOUT_SECONDS = 30
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_SQL_CHARS = 8192
_SEVEN_DAYS_MS = 7 * 24 * 3600 * 1000

# The only substitution ever made in Lium's SQL: these two variable tokens,
# each replaced by the SQL string literal 'All'. Nothing from a response is
# interpolated or executed.
_PANEL_VARIABLES = ("${gpu_type:sqlstring}", "${tier:sqlstring}")
_ALL = "'All'"

# What the saved query must still say, compared with whitespace collapsed.
# These fragments ARE the statistic the price rule uses: each node's 7-day
# earned average (95% of the asking price while rented, idle time as zero),
# nodes listed for at least 96 snapshots, the 75th percentile over nodes of
# a GPU type, types with at least 3 nodes. If Lium edits any of them the
# feed stops and the last rates are carried, so the statistic cannot change
# without a validator release.
_REQUIRED_SQL = (
    "FROM executor_price_history",
    "snapshot_time > now() - interval '7 days'",
    "0.95 * avg(CASE WHEN rented THEN asking_price_per_gpu ELSE 0 END)"
    "::float8 AS earned",
    "(${gpu_type:sqlstring} = 'All' OR gpu_type = ${gpu_type:sqlstring})",
    "(${tier:sqlstring} = 'All' OR tier = ${tier:sqlstring})",
    "GROUP BY 1, 2 HAVING count(*) >= 96",
    'SELECT gpu_type AS "GPU type", count(*) AS "Nodes",',
    'percentile_cont(0.75) WITHIN GROUP (ORDER BY earned) AS "Earned p75"',
    "FROM node7 GROUP BY 1 HAVING count(*) >= 3",
)
_REQUIRED_FIELDS = ("GPU type", "Nodes", "Earned p75")
# Lium's own display minimum (the saved query's HAVING count(*) >= 3). A
# row with fewer nodes means the query no longer applies it.
MIN_NODES_PER_TYPE = 3
# Sanity bound on a $/GPU/hour figure; above it the unit or the column is
# not what the rule expects.
MAX_PLAUSIBLE_USD = 100.0


class MarketFeedError(RuntimeError):
    """A Lium market snapshot could not be produced."""


def _class_of_type(raw_type: str) -> str | None:
    """Map a Lium `gpu_type` name to a KubeTEE card class, or None.

    Only B300 SXM6 AC participates in the B300 rate; B300 PC must never
    displace it. A generic B300 row remains eligible when offered because
    it is not a PC variant. "RTX 6000" must not match "RTX A6000" (Ampere),
    and RTX PRO 5000 must not match at all.
    """
    text = str(raw_type).upper()
    if "B300" in text and " PC" in text:
        return None
    if "RTX PRO 6000" in text or "RTX 6000" in text:
        return "RTX6000"
    for klass in ("H100", "H200", "B200", "B300"):
        if klass in text:
            return klass
    return None


def _per_class_from_rows(rows: list[dict]) -> dict[str, float]:
    """Use B300 AC only; otherwise select the highest SKU per class."""
    per_class: dict[str, float] = {}
    for row in rows:
        klass = _class_of_type(row.get("GPU type", ""))
        if klass is None:
            continue
        value = row.get("Earned p75")
        try:
            value = float(value)
        except (TypeError, ValueError):
            continue
        if value <= 0:
            continue
        if value > per_class.get(klass, 0.0):
            per_class[klass] = value
    return per_class


def parse_market_response(payload: dict) -> dict[str, float]:
    """Extract per-class $/card from a Grafana /api/ds/query response."""
    result = (payload.get("results") or {}).get("A")
    if not isinstance(result, dict):
        raise MarketFeedError("lium grafana: no query result")
    if result.get("status") not in (None, 200):
        raise MarketFeedError(
            f"lium grafana: query status {result.get('status')}"
        )
    frames = result.get("frames") or []
    for frame in frames:
        if not isinstance(frame, dict):
            continue
        fields = [
            (f or {}).get("name")
            for f in (frame.get("schema") or {}).get("fields") or []
        ]
        columns = (frame.get("data") or {}).get("values") or []
        if not fields or len(columns) != len(fields):
            continue
        rows = [dict(zip(fields, values)) for values in zip(*columns)]
        per_class = _per_class_from_rows(rows)
        if not per_class:
            raise MarketFeedError("lium grafana: no usable per-class data")
        return per_class
    raise MarketFeedError("lium grafana: no data frame")


def _get_json(request: urllib.request.Request) -> dict:
    with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
        raw = response.read(_MAX_RESPONSE_BYTES + 1)
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise MarketFeedError("lium grafana: response too large")
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise MarketFeedError("lium grafana: response is not JSON") from exc
    if not isinstance(payload, dict):
        raise MarketFeedError("lium grafana: unexpected payload")
    return payload


def _walk_panels(panels):
    for panel in panels if isinstance(panels, list) else []:
        if isinstance(panel, dict):
            yield panel
            yield from _walk_panels(panel.get("panels"))


def _collapse(text: str) -> str:
    return " ".join(text.split())


def saved_panel_query(dashboard: dict) -> dict:
    """The one query to send, built from Lium's dashboard definition.

    Raises MarketFeedError unless the panel is there and its saved SQL still
    computes the statistic the price rule uses. The SQL is sent back as
    saved; only the two variable tokens are replaced, by 'All'.
    """
    definition = dashboard.get("dashboard")
    if not isinstance(definition, dict):
        raise MarketFeedError("lium grafana: no dashboard definition")
    panels = [
        panel
        for panel in _walk_panels(definition.get("panels"))
        if panel.get("id") == _LIUM_PANEL_ID
    ]
    if len(panels) != 1:
        raise MarketFeedError("lium grafana: earnings panel not found")
    targets = panels[0].get("targets")
    if (
        not isinstance(targets, list)
        or len(targets) != 1
        or not isinstance(targets[0], dict)
    ):
        raise MarketFeedError("lium grafana: panel has no single query")
    target = targets[0]
    if target.get("datasource") != _LIUM_DATASOURCE:
        raise MarketFeedError("lium grafana: panel datasource changed")
    if target.get("format") != "table" or target.get("refId") != "A":
        raise MarketFeedError("lium grafana: panel query shape changed")
    sql = target.get("rawSql")
    if not isinstance(sql, str) or not 0 < len(sql) <= _MAX_SQL_CHARS:
        raise MarketFeedError("lium grafana: panel has no saved SQL")
    collapsed = _collapse(sql)
    for fragment in _REQUIRED_SQL:
        if _collapse(fragment) not in collapsed:
            raise MarketFeedError(
                "lium grafana: saved query changed (missing: "
                + fragment[:48]
                + ")"
            )
    if not collapsed.upper().startswith("WITH NODE7 AS (") or ";" in sql:
        raise MarketFeedError("lium grafana: saved query is not one SELECT")
    for token in _PANEL_VARIABLES:
        sql = sql.replace(token, _ALL)
    if "$" in sql:
        # Another dashboard variable or macro: its value is not ours to set.
        raise MarketFeedError("lium grafana: saved query has a new variable")
    return {
        "refId": "A",
        "datasource": dict(_LIUM_DATASOURCE),
        "rawSql": sql,
        "format": "table",
    }


def parse_panel_response(payload: dict) -> dict[str, float]:
    """Per-class Earned p75 from the saved panel's frame, checked strictly.

    Same class rules as before (``_per_class_from_rows``). The frame must
    carry the three expected columns, and every row of a priced GPU type
    must have at least ``MIN_NODES_PER_TYPE`` nodes and a finite,
    non-negative rate under ``MAX_PLAUSIBLE_USD``; otherwise the whole read
    fails and the publisher carries the last rates. A rate of exactly 0 (a
    type nobody rented in 7 days) is skipped as before.
    """
    result = (payload.get("results") or {}).get("A")
    if not isinstance(result, dict) or result.get("status") not in (None, 200):
        raise MarketFeedError("lium grafana: no query result")
    frames = result.get("frames")
    if not isinstance(frames, list) or len(frames) != 1:
        raise MarketFeedError("lium grafana: expected one data frame")
    try:
        fields = [field["name"] for field in frames[0]["schema"]["fields"]]
        columns = frames[0]["data"]["values"]
    except (KeyError, TypeError) as exc:
        raise MarketFeedError("lium grafana: malformed data frame") from exc
    if (
        not isinstance(columns, list)
        or len(columns) != len(fields)
        or any(name not in fields for name in _REQUIRED_FIELDS)
        or any(not isinstance(column, list) for column in columns)
        or len({len(column) for column in columns}) != 1
    ):
        raise MarketFeedError("lium grafana: frame lacks the expected columns")
    rows = [dict(zip(fields, values)) for values in zip(*columns)]
    for row in rows:
        if _class_of_type(row.get("GPU type", "")) is None:
            continue
        nodes, value = row.get("Nodes"), row.get("Earned p75")
        if type(nodes) is not int or nodes < MIN_NODES_PER_TYPE:
            raise MarketFeedError("lium grafana: implausible node count")
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 <= value < MAX_PLAUSIBLE_USD
        ):
            raise MarketFeedError("lium grafana: implausible earned rate")
    per_class = _per_class_from_rows(rows)
    if not per_class:
        raise MarketFeedError("lium grafana: no usable per-class data")
    return per_class


def fetch_lium_per_card_usd() -> dict[str, float]:
    """Live per-class seven-day Earned p75 ($/card/hr) from Lium.

    Two anonymous requests: the dashboard definition, then its saved
    earnings query. Any failure raises; the publisher then carries the last
    rates (see ``Validator._lium_fallback``).
    """
    headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
    query = saved_panel_query(
        _get_json(
            urllib.request.Request(
                _LIUM_DASHBOARD_URL, headers=headers, method="GET"
            )
        )
    )
    now_ms = int(time.time() * 1000)
    body = json.dumps(
        {
            "queries": [query],
            "from": str(now_ms - _SEVEN_DAYS_MS),
            "to": str(now_ms),
        }
    ).encode("utf-8")
    return parse_panel_response(
        _get_json(
            urllib.request.Request(
                _LIUM_QUERY_URL,
                data=body,
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
        )
    )


def _cache_path() -> str:
    # Read lazily (not at import) so tests can redirect it per-run.
    return os.environ.get("KUBETEE_LIUM_CACHE") or os.path.expanduser(
        "~/.kubetee/lium_market_cache.json"
    )


def load_lium_cache() -> dict[str, float] | None:
    """Return last known seven-day Earned p75 rates; the epoch is separate.

    v1.3.3-compatible callers receive the original {class: rate} map only.
    The v1.4.0 publisher loads the source epoch separately, so an old cache
    without that epoch cannot become a falsely current observation.
    """
    try:
        with open(_cache_path(), "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("metric") != CACHE_METRIC:
        return None
    per_card = payload.get("per_card_usd")
    if not isinstance(per_card, dict):
        return None
    rates = {
        str(k).upper(): float(v)
        for k, v in per_card.items()
        if isinstance(v, (int, float)) and float(v) > 0
    }
    return rates or None


def load_lium_cache_epoch() -> int:
    """Return -1 when no usable pricing epoch has been recorded."""
    try:
        with open(_cache_path(), "r", encoding="utf-8") as handle:
            epoch = json.load(handle).get("source_epoch", -1)
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return -1
    return epoch if type(epoch) is int and epoch > 0 else -1


def save_lium_cache(
    per_card: dict[str, float], epoch: int | None = None
) -> None:
    """Best-effort cache write; ``source_epoch`` preserves legacy calls."""
    try:
        os.makedirs(os.path.dirname(_cache_path()), exist_ok=True)
        with open(_cache_path(), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "metric": CACHE_METRIC,
                    "source_epoch": epoch,
                    "per_card_usd": per_card,
                },
                handle,
            )
    except OSError:
        pass


def market_price(
    klass: str,
    lium: dict[str, float] | None,
    targon: dict[str, float] | None,
) -> float | None:
    """(1 + MARKET_MARKUP_FRAC) x the market's best $/card for one class.

    The market is the HIGHEST of the Lium seven-day Earned p75 and the
    Targon live payout for that class. Returns None when neither feed has a
    value
    (the caller then pays the static floor).
    """
    values: list[float] = []
    for feed in (lium, targon):
        value = (feed or {}).get(klass)
        if value is not None and float(value) > 0:
            values.append(float(value))
    if not values:
        return None
    return (1.0 + MARKET_MARKUP_FRAC) * max(values)
