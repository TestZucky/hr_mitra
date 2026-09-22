# The screening evaluation set

What this is for: **run it before and after any change to a prompt, a rule or
the decision policy, and see whether screening got better or worse.** Nothing
else in the repository can answer that. The unit tests run against a scripted
model client, which proves the plumbing and says nothing at all about quality.

The number that matters most is **wrongly rejected candidates** — an expected
PASS that came back REJECT. A missed PASS that came back REVIEW costs an HR a
minute; a wrong REJECT costs somebody a job they should have had, and the
product's whole promise is that it does not do that.

## Running it

```
uv run --project backend python -m app.evaluate          # from the repo root
```

It needs `LLM_PROVIDER=openai`, `OPENAI_API_KEY` and `OPENAI_MODEL` — the
repo-root `.env` is read automatically. It writes no database rows and needs no
stack: the runner calls the engine's own layers directly.

## The cases

`cases.json`, and **every one of them is invented**. Real CVs are real people's
employment histories, addresses and phone numbers; a set of them committed here
would outlive every person in it. What is real is the *shapes* — the wording
variations, the ambiguities and the near misses that a screening engine
actually has to get right — and each case says which shape it is there for.

Each case is a pair of what an opening asks for and what a CV says, plus the
answer a careful recruiter would give:

```json
{
  "id": "pass-different-wording",
  "shape": "The matcher's whole reason for existing...",
  "expected": "PASS",
  "requirements": [{ "kind": "SKILL", "label": "PostgreSQL" }],
  "cv": "..."
}
```

`necessity` defaults to `REQUIRED`, `alternatives` to none and `minimum_years`
to null, so a case spells out only what it is about. The loader puts each
requirement through the same funnel a real one goes through
(`jobs.requirements.usable`), so a case cannot describe a requirement the
product could not store.

## The baseline

`baseline.md`, written by the runner and committed beside the set. It records
the model, the prompt versions and the result — so a later run can be compared
against a claim somebody actually made rather than against a memory of one.
