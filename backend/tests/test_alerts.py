"""The alerts and the dashboard, checked against the metrics that exist (T28.3).

**An alert over a metric nobody publishes is green because nothing is
happening**, which is the worst way for a rule to be wrong: it looks like
health. A dashboard panel with the same mistake is an empty graph somebody
reads as "quiet".

Nothing here evaluates an expression — there is no monitoring backend yet (D7).
What it does is hold the operational files and the product to the same
vocabulary: every metric named in `ops/` is one this code registers, every alert
has a runbook, and every runbook belongs to an alert.
"""

import json
import re
from pathlib import Path

import pytest
import yaml
from prometheus_client import REGISTRY

# Imported for its side effect: the instruments register themselves when the
# module is loaded, and that registration is exactly what these rules are being
# checked against. Without this the registry holds only the interpreter's own
# metrics and every assertion below would fail for the wrong reason.
import app.core.metrics  # noqa: F401

OPS = Path(__file__).resolve().parents[2] / "ops"
ALERTS_FILE = OPS / "alerts.yaml"
DASHBOARD_FILE = OPS / "dashboard.md"
RUNBOOKS = OPS / "runbooks"

# Bare words in an expression that are not metric names: PromQL functions,
# keywords and aggregations. Spelled out rather than guessed at, so a metric
# that happens to be called `sum_of_things` is still checked.
PROMQL_WORDS = frozenset(
    {
        "sum",
        "rate",
        "max",
        "min",
        "avg",
        "count",
        "by",
        "without",
        "offset",
        "histogram_quantile",
        "le",
        "increase",
        "irate",
        "on",
        "group_left",
        "group_right",
        "and",
        "or",
        "unless",
        "bool",
        "topk",
        "bottomk",
    }
)

# Label values and matchers, which are not metrics either.
_METRIC = re.compile(r"\b([a-z_][a-z0-9_]*)\s*(?:\{|\[|\)|\s|$)")


# What each kind of metric is actually called once Prometheus has expanded it.
# **Per type, not every suffix on every name**: a counter has no `_count`
# series, and pretending it does is how a query for `http_requests_count`
# passes a check that exists to catch exactly that.
SERIES_SUFFIXES = {
    "counter": ("_total",),
    "gauge": ("",),
    "histogram": ("_bucket", "_sum", "_count"),
    "summary": ("_sum", "_count"),
    "info": ("_info",),
    "unknown": ("",),
}


def _published_metrics() -> set[str]:
    """Every series this product can actually produce.

    Built from the registry rather than from a list, so a metric added without
    a dashboard panel is fine and a panel without a metric is not.
    """
    names: set[str] = set()
    for metric in REGISTRY.collect():
        for suffix in SERIES_SUFFIXES.get(metric.type, ("",)):
            names.add(f"{metric.name}{suffix}")
        # A metric that has already been observed names its own series exactly.
        for sample in metric.samples:
            names.add(sample.name)
    return names


def _metrics_named_in(text: str) -> set[str]:
    """The metric names an expression mentions, as far as a regex can tell.

    Deliberately over-inclusive and then filtered: a name this misses is a name
    nobody checks, and the cost of a false positive is one word added to
    `PROMQL_WORDS` by whoever writes the rule.
    """
    inside_labels = re.sub(r"\{[^}]*\}", "", text)
    found = {word for word in _METRIC.findall(inside_labels)}
    return {
        name
        for name in found
        if name not in PROMQL_WORDS and ("_" in name or name.startswith("hr_"))
    }


def _alerts() -> list[dict[str, object]]:
    rules = yaml.safe_load(ALERTS_FILE.read_text())
    return [rule for group in rules["groups"] for rule in group["rules"] if "alert" in rule]


def test_the_alert_file_is_valid_and_has_rules_in_it() -> None:
    assert _alerts(), "no alerting rules — an empty file is not an absence of problems"


@pytest.mark.parametrize("alert", _alerts(), ids=lambda rule: str(rule["alert"]))
def test_every_alert_fires_on_a_metric_the_product_publishes(alert: dict[str, object]) -> None:
    """The check this file exists for. A renamed metric must break the build,
    not the pager."""
    published = _published_metrics()

    named = _metrics_named_in(str(alert["expr"]))

    assert named, f"{alert['alert']} names no metric at all"
    assert named <= published, (
        f"{alert['alert']} watches metrics nothing publishes: {sorted(named - published)}"
    )


@pytest.mark.parametrize("alert", _alerts(), ids=lambda rule: str(rule["alert"]))
def test_every_alert_says_where_to_start_reading(alert: dict[str, object]) -> None:
    """An alert without a runbook is a page that begins with "what is this?" at
    three in the morning."""
    annotations = alert.get("annotations")
    assert isinstance(annotations, dict)
    assert annotations.get("summary"), f"{alert['alert']} has no summary"

    runbook = annotations.get("runbook")
    assert runbook, f"{alert['alert']} has no runbook"
    assert (OPS.parent / str(runbook)).is_file(), f"{alert['alert']} points at a missing runbook"


def test_every_runbook_belongs_to_an_alert() -> None:
    """The other direction: a runbook for a rule that no longer exists reads as
    coverage of something that is not watched."""
    referenced = {
        Path(str(alert["annotations"]["runbook"])).name  # type: ignore[index]
        for alert in _alerts()
    }
    written = {path.name for path in RUNBOOKS.glob("*.md")} - {"README.md"}

    assert written == referenced


def test_every_query_on_the_dashboard_asks_for_something_that_exists() -> None:
    """An empty panel reads as "quiet", which is exactly the wrong thing for it
    to say when the metric was simply renamed."""
    published = _published_metrics()
    queries = re.findall(r"```promql\n(.*?)```", DASHBOARD_FILE.read_text(), re.DOTALL)

    assert queries, "a dashboard with no queries describes nothing"
    for query in queries:
        named = _metrics_named_in(query)
        assert named <= published, f"panel asks for {sorted(named - published)}"


def test_the_grafana_dashboard_asks_exactly_what_the_written_one_does() -> None:
    """The local Grafana dashboard is built from `dashboard.md`'s queries. Either
    one changing alone is a panel that disagrees with the page explaining it."""
    written = {
        " ".join(line.split())
        for block in re.findall(r"```promql\n(.*?)```", DASHBOARD_FILE.read_text(), re.DOTALL)
        for line in block.strip().splitlines()
    }
    dashboard = json.loads((OPS / "grafana" / "dashboards" / "hr-mitra.json").read_text())
    drawn = {
        " ".join(target["expr"].split())
        for panel in dashboard["panels"]
        for target in panel.get("targets", [])
    }

    assert drawn == written
