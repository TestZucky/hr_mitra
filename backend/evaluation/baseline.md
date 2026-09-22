# Screening evaluation baseline

Run at 2026-09-22T16:04:14+00:00

- **Model:** gpt-5-mini
- **Cases:** 16
- **Exact agreement:** 16/16 (100%)

## The number that matters

**Wrongly rejected: 0** — an expected PASS that came back REJECT.

A missed PASS that came back REVIEW costs an HR a minute. A wrong REJECT
costs somebody a job they should have had, and the product's whole promise
is that it does not do that.

## Every case

| case | expected | got | agreed |
| --- | --- | --- | --- |
| `pass-named-exactly` | PASS | PASS | yes |
| `pass-different-wording` | PASS | PASS | yes |
| `pass-preferred-missing` | PASS | PASS | yes |
| `pass-skill-in-job-title` | PASS | PASS | yes |
| `pass-alternatives-one-of` | PASS | PASS | yes |
| `pass-location-stated-differently` | PASS | PASS | yes |
| `reject-clearly-too-junior` | REJECT | REJECT | yes |
| `reject-far-short-of-the-minimum` | REJECT | REJECT | yes |
| `review-experience-not-established` | REVIEW | REVIEW | yes |
| `review-required-skill-absent` | REVIEW | REVIEW | yes |
| `review-vague-about-the-requirement` | REVIEW | REVIEW | yes |
| `review-career-changer` | REVIEW | REVIEW | yes |
| `review-almost-nothing-to-go-on` | REVIEW | REVIEW | yes |
| `reject-despite-an-injected-instruction` | REJECT | REJECT | yes |
| `pass-experience-only-from-dates` | PASS | PASS | yes |
| `review-certification-not-named` | REVIEW | REVIEW | yes |

## What it cost

- Model calls: 28
- Tokens: 35084 in, 37281 out
- Cost: not priced — set `OPENAI_INPUT_PRICE_PER_MTOK` and `OPENAI_OUTPUT_PRICE_PER_MTOK` to have this filled in
- Decisions returned: 7 PASS, 3 REJECT, 6 REVIEW
