# Is the product working right now?

One screen: eight cards at a glance, then seven panels in the order somebody
actually asks the question (T28.3). Each panel names the query behind it, so
this is buildable against any Prometheus-compatible backend and checkable
against the metrics the product publishes — `backend/tests/test_alerts.py`
asserts every metric named here exists.

**Built, locally, as `ops/grafana/dashboards/hr-mitra.json`** — `make up` starts
Prometheus and Grafana with the stack, and the dashboard is at
http://localhost:13001/d/hr-mitra. This page stays
the explanation; the JSON is the same queries drawn, and
`backend/tests/test_alerts.py` fails if the two stop matching. Where a question
pairs two measures in different units (a count and an age, a rate and a p95),
they are two panels side by side rather than one chart with two y-axes. Prod on
the one VM leaves Prometheus and Grafana out at first (cost reduction plan);
when they are added back, prod's panels come from the same queries.

## At a glance

```promql
sum(increase(llm_cost_usd_total[$__range]))
sum(increase(llm_cost_usd_total[$__range])) / sum(increase(worker_tasks_total{task="screen_application",outcome="succeeded"}[$__range]))
sum(increase(worker_tasks_total{task="screen_application",outcome="succeeded"}[$__range])) or vector(0)
sum(increase(worker_task_duration_seconds_sum{task="screen_application"}[$__range])) / sum(increase(worker_task_duration_seconds_count{task="screen_application"}[$__range]))
sum(increase(llm_call_duration_seconds_sum[$__range])) / sum(increase(llm_call_duration_seconds_count[$__range]))
sum(increase(http_request_duration_seconds_sum[$__range])) / sum(increase(http_request_duration_seconds_count[$__range]))
sum(increase(http_requests_total{status=~"5.."}[$__range]) or vector(0)) / sum(increase(http_requests_total[$__range]))
sum(screening_backlog) or vector(0)
```

Eight cards across the top, in this order: model spend, cost per CV, CVs
screened, average time per CV, average model call, average API response, the
share of API errors, and CVs waiting now. Each is **over the time range picked
at the top of the dashboard** (`$__range`), except the last, which is this
moment. They answer "how is it going?" in one look; the sections below are
where to go when a card looks wrong.

Averages here, where the sections below use the p95: a card is a summary, and
the p95 is what finds the one slow request an average hides.

**Spend needs prices.** `llm_cost_usd_total` only counts calls with
`OPENAI_INPUT_PRICE_PER_MTOK` and `OPENAI_OUTPUT_PRICE_PER_MTOK` set; without
them the spend and cost-per-CV cards say so instead of showing $0, which would
read as free. Counters restart with the process, and `increase()` accounts
for that, so a restart inside the range does not lose the spend before it.

## 1. Are requests being answered?

```promql
sum by (status) (rate(http_requests_total[5m]))
```

Stacked by status. The shape to recognise: 5xx appearing at all, and 2xx falling
while 5xx does not rise — the second means requests are not arriving, which is a
different problem from requests failing.

## 2. How slow is it?

```promql
histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket[5m])))
```

p95 by route. An average hides the request that took four seconds behind ninety
that took twenty milliseconds, and it is the four-second one somebody noticed.

## 3. Is the pipeline moving?

```promql
screening_backlog
screening_backlog_oldest_seconds
```

Both, side by side. **The count alone cannot tell a busy afternoon from a dead
worker** — the age is what does, and it is the only number here that reports
work that is *not* happening.

## 4. Is the screening work succeeding?

```promql
sum by (outcome) (rate(worker_tasks_total[10m]))
histogram_quantile(0.95, sum by (le) (rate(worker_task_duration_seconds_bucket[10m])))
```

## 5. Is the model answering?

```promql
sum by (outcome) (rate(llm_calls_total[10m]))
histogram_quantile(0.95, sum by (le) (rate(llm_call_duration_seconds_bucket[10m])))
```

The engine **degrades rather than breaks** when the model is unreachable: every
CV comes back REVIEW, which is safe and useless. This panel is the only place
that shows it.

## 6. Can anybody new get in?

```promql
sum by (outcome) (rate(emails_total[30m]))
```

Verification emails, by outcome. **Half an hour, not five minutes**: this is the
one thing here that measures single-digit daily volume, and a five-minute window
on it is mostly an empty graph.

A flat zero is ambiguous and that is fine — it means either nobody signed up or
nothing sent, and on a pilot-sized product those look the same. What the panel
is for is the other shape: `refused` or `unreachable` appearing at all. Nothing
else shows it, because a failed send costs no error an HR sees and fails no
task.

## 7. What is it costing?

```promql
sum by (direction) (rate(llm_tokens_total[1h])) * 3600
```

Tokens an hour, in and out. This is the number a per-resume price is set from
(D10), and the one that makes a runaway loop visible before the invoice does.
