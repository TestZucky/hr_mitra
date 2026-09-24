"""Run the screening engine over the evaluation set (T18.2).

    cd backend && uv run python -m app.evaluate

**This is the only thing in the repository that says whether screening works.**
Every test written since T15 runs against a scripted client: they prove the
plumbing and are silent about quality. Run this before and after any change to
a prompt, a rule or the decision policy, and compare against the committed
baseline.

**The number that matters is wrongly rejected candidates** — an expected PASS
that came back REJECT. A missed PASS that came back REVIEW costs an HR a
minute; a wrong REJECT costs somebody a job they should have had, and the whole
product promises it does not do that. So the report leads with that count and
lists every one of them in full.

**It calls the engine, not a copy of it.** `candidates.read` and
`cv_screenings.decide_about` are exactly what the worker calls (T16.1, T17.3),
minus the database row — so a change to the order of the layers moves this
number too. A runner that reassembled the three calls itself would drift from
the product and report a score for something nobody ships.

Nothing is written: no rows, no bucket, no queue. It needs `LLM_PROVIDER`,
`OPENAI_API_KEY` and `OPENAI_MODEL`, and nothing else — read from the
**repo-root** `.env`, which is where the key already lives for compose.
"""

import asyncio
import logging
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import AppEnv, ConfigurationError, Settings
from app.core.llm import LlmClient, LlmError, create_llm_client
from app.features.applications import candidates
from app.features.cv_screenings import service as cv_screenings
from app.features.cv_screenings.evaluation import (
    BASELINE_FILE,
    Case,
    MalformedEvaluationSet,
    load,
    missed_highlights,
)
from app.features.cv_screenings.model import ScreeningDecision

logger = logging.getLogger(__name__)

# The log event the OpenAI client writes per call. Read back here so the report
# can say what a run cost, which is the number a per-resume price is set from
# (D10) — and reading the product's own line beats a second tally that could
# disagree with it.
USAGE_EVENT = "llm.call"

# The repo-root `.env`, named absolutely rather than left to the working
# directory. This runs from `backend/` like `app.seed` does, and the key is
# at the root where compose reads it — so a relative `.env` would silently
# find nothing and the run would refuse for the wrong reason.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


@dataclass(frozen=True, slots=True)
class Result:
    """One case, run."""

    case: Case
    actual: ScreeningDecision
    reason: str
    model_name: str | None
    # Why the engine could not be run at all, for a case that failed outright.
    error: str | None = None
    # Where the highlights differ from the case's (T38.2). `None` when the case
    # expects none or the CV could not be read; empty when they matched.
    highlights_missed: list[str] | None = None

    @property
    def agreed(self) -> bool:
        return self.error is None and self.actual == self.case.expected

    @property
    def wrongly_rejected(self) -> bool:
        """**The one that matters.** An expected PASS that came back REJECT."""
        return (
            self.error is None
            and self.case.expected == ScreeningDecision.PASS
            and self.actual == ScreeningDecision.REJECT
        )

    @property
    def wrongly_passed(self) -> bool:
        """An expected REJECT that came back PASS. Cheaper than the above — an
        HR reads it and disagrees — but it is the engine claiming certainty it
        did not have."""
        return (
            self.error is None
            and self.case.expected == ScreeningDecision.REJECT
            and self.actual == ScreeningDecision.PASS
        )


@dataclass
class Usage:
    """What a run spent, read off the client's own log lines."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    models: set[str] = field(default_factory=set)


class UsageWatcher(logging.Handler):
    """Counts the model calls the engine made while this ran.

    A handler rather than a counter threaded through the client: the client
    already logs exactly this, and a second tally would be a number that can
    disagree with the one in production's logs. The cost is a coupling to a log
    event name, which is why that name is a constant in both places.
    """

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.usage = Usage()

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(record, "event", None) != USAGE_EVENT:
            return
        self.usage.calls += 1
        self.usage.input_tokens += getattr(record, "input_tokens", 0) or 0
        self.usage.output_tokens += getattr(record, "output_tokens", 0) or 0
        model = getattr(record, "model", None)
        if isinstance(model, str):
            self.usage.models.add(model)
        cost = getattr(record, "cost_usd", None)
        if isinstance(cost, int | float):
            self.usage.cost_usd = (self.usage.cost_usd or 0.0) + float(cost)


async def run_case(llm: LlmClient, case: Case) -> Result:
    """One case, through the same two calls the worker makes.

    A model that cannot answer is recorded as an error rather than as a
    disagreement: a run against a provider that was down would otherwise report
    a terrible score for an engine nobody had asked anything.
    """
    try:
        read = await candidates.read(llm, case.cv)
    except LlmError as exc:
        return Result(case, ScreeningDecision.REVIEW, "", None, error=f"parsing: {exc}")

    decided, model_name, _ = await cv_screenings.decide_about(
        llm, requirements=case.requirements, parsed_data=read.parsed, cv_text=case.cv
    )
    return Result(
        case,
        decided.decision,
        decided.reason,
        model_name or read.model_name,
        # Off the same read the decision used: highlights cost no call of
        # their own in the product, so they cost none here either.
        highlights_missed=(
            missed_highlights(case.highlights, read.parsed) if case.highlights else None
        ),
    )


async def run(llm: LlmClient, cases: list[Case]) -> list[Result]:
    """Every case, one at a time.

    Sequential on purpose. The set is small, a run is not a load test, and
    twenty concurrent calls into a rate limit would turn a quality measurement
    into a measurement of somebody's throttling.
    """
    results = []
    for index, case in enumerate(cases, start=1):
        print(f"  [{index}/{len(cases)}] {case.id} … ", end="", flush=True)
        result = await run_case(llm, case)
        print(f"{result.actual}{'' if result.agreed else f'  (expected {case.expected})'}")
        results.append(result)
    return results


def report(results: list[Result], usage: Usage) -> str:
    """The baseline, in markdown, for committing beside the set.

    Written to be read by somebody comparing two runs months apart, so it
    records what produced it — the model the provider actually resolved to, not
    the alias asked for — before it records how it did.
    """
    total = len(results)
    agreed = [result for result in results if result.agreed]
    wrongly_rejected = [result for result in results if result.wrongly_rejected]
    wrongly_passed = [result for result in results if result.wrongly_passed]
    errors = [result for result in results if result.error]

    lines = [
        "# Screening evaluation baseline",
        "",
        f"Run at {datetime.now(UTC).replace(microsecond=0).isoformat()}",
        "",
        f"- **Model:** {', '.join(sorted(usage.models)) or 'none — no model was called'}",
        f"- **Cases:** {total}",
        f"- **Exact agreement:** {len(agreed)}/{total} ({_percent(len(agreed), total)})",
        "",
        "## The number that matters",
        "",
        f"**Wrongly rejected: {len(wrongly_rejected)}** — an expected PASS that came back REJECT.",
        "",
        "A missed PASS that came back REVIEW costs an HR a minute. A wrong REJECT",
        "costs somebody a job they should have had, and the product's whole promise",
        "is that it does not do that.",
        "",
    ]

    if wrongly_rejected:
        lines.append("Every one of them:")
        lines.append("")
        for result in wrongly_rejected:
            lines.append(f"- **{result.case.id}** — {result.reason}")
        lines.append("")

    if wrongly_passed:
        lines += [
            f"**Wrongly passed: {len(wrongly_passed)}** — an expected REJECT that came",
            "back PASS. Cheaper, because an HR reads it and disagrees, but it is the",
            "engine claiming a certainty it did not have.",
            "",
        ]
        for result in wrongly_passed:
            lines.append(f"- **{result.case.id}** — {result.reason}")
        lines.append("")

    lines += [
        "## Every case",
        "",
        "| case | expected | got | agreed |",
        "| --- | --- | --- | --- |",
    ]
    for result in results:
        got = result.error or result.actual
        lines.append(
            f"| `{result.case.id}` | {result.case.expected} | {got} | "
            f"{'yes' if result.agreed else '**no**'} |"
        )

    lines += _highlights_section(results)

    counted = Counter(result.actual for result in results if result.error is None)
    lines += [
        "",
        "## What it cost",
        "",
        f"- Model calls: {usage.calls}",
        f"- Tokens: {usage.input_tokens} in, {usage.output_tokens} out",
        f"- Cost: {_cost(usage)}",
        "- Decisions returned: "
        + ", ".join(f"{count} {decision}" for decision, count in sorted(counted.items())),
    ]
    if errors:
        lines += [
            "",
            f"**{len(errors)} case(s) could not be run at all** — the engine was never",
            "asked, so these are not disagreements:",
            "",
        ]
        lines += [f"- `{result.case.id}`: {result.error}" for result in errors]
    return "\n".join(lines) + "\n"


def _highlights_section(results: list[Result]) -> list[str]:
    """How the highlights were read, beside the decisions rather than inside
    them: a highlight decides nothing, so it has no place in the agreement
    figure, and folding it in would let a parsing change hide a decision one."""
    checked = [result for result in results if result.highlights_missed is not None]
    if not checked:
        return []
    right = [result for result in checked if not result.highlights_missed]
    lines = [
        "",
        "## Highlights",
        "",
        f"**Read as expected: {len(right)}/{len(checked)}** — projects, achievements, and",
        "nothing that should not be one (T38).",
        "",
    ]
    for result in checked:
        for miss in result.highlights_missed or []:
            lines.append(f"- `{result.case.id}`: {miss}")
    return lines


def _percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%" if whole else "n/a"


def _cost(usage: Usage) -> str:
    if usage.cost_usd is None:
        # Prices are configuration and nobody has set them (D10). The tokens
        # above are the raw material; a price applied here would be a guess
        # that looked like a measurement.
        return (
            "not priced — set `OPENAI_INPUT_PRICE_PER_MTOK` and "
            "`OPENAI_OUTPUT_PRICE_PER_MTOK` to have this filled in"
        )
    each = usage.cost_usd / max(usage.calls, 1)
    return f"${usage.cost_usd:.4f} for the whole set, ${each:.6f} a call"


def main() -> int:
    """Run the set and write the baseline beside it."""
    logging.basicConfig(level=logging.WARNING)
    watcher = UsageWatcher()
    logging.getLogger("app").addHandler(watcher)
    logging.getLogger("app").setLevel(logging.INFO)

    try:
        cases = load()
    except MalformedEvaluationSet as exc:
        print(f"the evaluation set cannot be run: {exc}", file=sys.stderr)
        return 1

    try:
        # Only the model settings are real. **The evaluation touches no
        # database, no Redis and no bucket**, and these values are deliberately
        # unreachable so that anything which did try to use one fails loudly
        # rather than reaching something real.
        settings = Settings(
            _env_file=ENV_FILE,
            app_env=AppEnv.DEV,
            database_url="postgresql+asyncpg://unused:unused@127.0.0.1:1/unused",
            redis_url="redis://127.0.0.1:1/0",
            # Required by `Settings` and signs nothing here; ruff reads any
            # literal on this field as a credential left in the source.
            secret_key="evaluation-runner-signs-nothing-at-all",  # noqa: S106
            public_base_url="http://unused.invalid",
            storage_bucket="unused",
        )
        llm = create_llm_client(settings)
    except ConfigurationError as exc:
        print(
            f"{exc}\n\nThe evaluation needs a real model; the fake proves nothing.", file=sys.stderr
        )
        return 1

    if settings.llm_provider == "fake":
        print(
            "LLM_PROVIDER is `fake`, which answers from a script and would measure\n"
            "nothing. Set LLM_PROVIDER=openai, OPENAI_API_KEY and OPENAI_MODEL.",
            file=sys.stderr,
        )
        return 1

    print(f"Running {len(cases)} cases against {settings.openai_model}…\n")
    results = asyncio.run(run(llm, cases))

    written = report(results, watcher.usage)
    BASELINE_FILE.write_text(written)
    print(f"\nBaseline written to {BASELINE_FILE}\n")

    wrongly_rejected = sum(1 for result in results if result.wrongly_rejected)
    agreed = sum(1 for result in results if result.agreed)
    print(f"Agreement: {agreed}/{len(results)} ({_percent(agreed, len(results))})")
    print(f"Wrongly rejected: {wrongly_rejected}")
    # The acceptance criterion is zero, so the exit status says so — which is
    # what lets this be run from CI later without anybody reading the output.
    return 1 if wrongly_rejected else 0


if __name__ == "__main__":
    raise SystemExit(main())
