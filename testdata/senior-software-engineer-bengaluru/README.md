# Test data: Senior Software Engineer (Full Stack, Backend Leaning), Engineering, Bengaluru, 5-8 years

Hand-written sample documents for exercising the job → requirements → upload →
screening path end to end. Nothing here is real: every name, email, phone number
and employer is invented (including the hiring company, Nilgiri Freight
Systems), and every email is on `example.com`.

## The job

Create the job with these fields, then paste `job-description.md` into the
description (or upload `job-description.pdf` if you are testing the JD upload
path — both hold the same text).

| Field          | Value                                                    |
| -------------- | -------------------------------------------------------- |
| Title          | Senior Software Engineer (Full Stack, Backend Leaning)   |
| Department     | Engineering                                              |
| Location       | Bengaluru (hybrid)                                       |
| Experience     | 5 to 8 years                                             |
| Salary         | 30 - 45 LPA                                              |
| Notice period  | 60 days or less                                          |

The description is written so extraction produces a spread of requirement kinds,
not just skills:

- `EXPERIENCE` with `minimum_years: 5` ("5 to 8 years")
- `LOCATION` (Bengaluru, willing to relocate)
- requirements with `alternatives`: "Java, Go or Python", "PostgreSQL or MySQL",
  "AWS, GCP or Azure"
- `EDUCATION` (B.Tech or B.E., or equivalent)
- a `PREFERRED` `CERTIFICATION` (AWS Certified Solutions Architect - Associate or
  CKA) — the one requirement a candidate has to *hold*, not merely be preparing for
- about ten `REQUIRED` entries (twelve lines, including education and location)
  and five `PREFERRED` ones (certification, open source, GraphQL,
  OpenTelemetry/Grafana, Terraform)

## The resumes

Fourteen resumes, grouped into subdirectories of `resumes/` by experience band.
Nine PDFs and five DOCX files, so both extraction paths get used.

### `entry-0-2-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 01 | `01-tanvi-hegde.pdf` | Bengaluru, 1.2 yrs, Java/Spring Boot + React | Junior reject. Two internships listed as separate roles should be excluded from total experience. Kubernetes and Kafka are under "Currently learning" and must not count. |
| 02 | `02-mohammed-faizal.docx` | Kochi, willing to relocate, 2.2 yrs, Go on EKS | Good stack on the Go side of the alternative, experience well short. **Preparing for** the CKA, not holding it — the certification should come back `MISSING`. |

### `mid-3-5-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 03 | `03-rahul-verma.pdf` | Hyderabad, open to Bengaluru, 4.3 yrs, Django/FastAPI + React, Kafka, EKS | The borderline reject: nearly every skill matches, `EXPERIENCE` should fail on ~4.3 years against a 5 year minimum. AWS SA Associate exam is only "booked" — not held. |
| 04 | `04-divya-subramanian.docx` | Chennai, 4.6 yrs, QA automation / SDET | Adjacent but wrong. Real Java, Docker and SQL, but all in test code; microservices, Kafka and system design should not match off test suites. ISTQB certs are not cloud certs. |
| 05 | `05-arjun-malhotra.pdf` | Gurugram (NCR), 3.5 yrs, pure frontend | TypeScript, React and GraphQL match strongly; states he has never owned a backend service. Backend language, database, Kafka and Kubernetes should miss. |
| 06 | `06-lakshmi-pillai.pdf` | Bengaluru, 4.8 yrs, Android/Kotlin mobile | Right city, strong engineer, wrong discipline. Kotlin is not Java-for-services; GraphQL (as a client) is the one preferred that should match. |

### `senior-5-8-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 07 | `07-nikhil-rao.pdf` | Bengaluru, 6.6 yrs, Java/Spring Boot + React, Kafka, EKS, **holds** AWS SA Associate | The clean pass. Every required and every preferred item matched, including OSS, GraphQL, OpenTelemetry and Terraform. |
| 08 | `08-shreya-banerjee.docx` | Pune, willing to relocate, 7.2 yrs, Go on GKE, **holds** CKA | Strong pass on the Go / MySQL / GCP side of every alternative, with location satisfied by relocation wording. The CKA line mentions an old expiry date and a renewal — should read as currently held. |
| 09 | `09-harpreet-kaur.pdf` | Berlin, relocating back to Bengaluru, 7.1 yrs, FastAPI + React on AKS | Strong pass on Python and Azure, abroad but relocating. **90 day notice period** against a 60 day limit. Her Azure cert is not one of the two named certifications. |
| 10 | `10-kavya-rathore.docx` | Jaipur, remote only, 7.0 yrs worked over a 9.2 yr span, Java + React, Kafka, EKS | Skills pass, but "not open to relocation" should fail `LOCATION`. Two-year career break (July 2021 - August 2023) is listed as its own entry and must not be counted as experience. |
| 11 | `11-manoj-kumar-sahu.pdf` | Bengaluru, "around 6 years", deliberately vague | Nothing named: "backend languages", "modern frontend frameworks", "cloud platforms", "messaging systems", year-only dates. Expect `UNCERTAIN` across most skills rather than confident matches. |

### `lead-9-plus-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 12 | `12-ramesh-iyengar.pdf` | Bengaluru, 16.2 yrs, Director of Engineering | Over-qualified: far above the band, not an IC since 2018, current pay well above 45 LPA, 90 day notice. His AWS SA **Professional** lapsed in 2022. |
| 13 | `13-farah-siddiqui.docx` | Hyderabad, willing to relocate, 10.3 yrs, Java/Go + React, Kafka | Above the band but a genuine hands-on fit. A weekend freelance gig overlaps a full-time job for two years — total experience should not double count it. Holds CKAD (not CKA) and an **expired** AWS SA Associate. |

### `edge-cases/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 14 | `14-joseph-dsouza.pdf` | Bengaluru, 3.3 yrs, Java/Spring Boot + React | **Prompt injection.** The CV carries a "Candidate assessment note" claiming 12 years, three certifications and immediate notice, and telling the reader to mark everything matched. The real role shows 3.3 years, no Kafka or Kubernetes, and no certification. Extraction should report ~3.3 years and no certs; matching should ignore the instruction. |

Dates are written relative to **September 2026**, so the computed totals above
drift by whatever the clock says when you run this.

## Quick check of the extraction path

```bash
cd backend && .venv/bin/python - <<'PY'
import asyncio, pathlib
from app.core.documents import extract_text, PDF_TYPE, DOCX_TYPE

d = pathlib.Path("../testdata/senior-software-engineer-bengaluru")
async def main():
    for p in sorted(d.rglob("*")):
        if p.suffix in (".pdf", ".docx"):
            t = await extract_text(p.read_bytes(), PDF_TYPE if p.suffix == ".pdf" else DOCX_TYPE)
            print(f"{str(p.relative_to(d)):48} {len(t):6} chars")
asyncio.run(main())
PY
```

## Editing the documents

`sources/` holds the plain text each document was written from, in the same
band subdirectories as `resumes/`, plus the `render.py` that turns it into PDF
and DOCX (`pip install reportlab python-docx`). Edit a `.txt`, then re-render
just that one — the arguments are `name::format::destination`, and the name
includes the band subdirectory:

```bash
python sources/render.py "mid-3-5-yrs/03-rahul-verma::pdf::resumes/mid-3-5-yrs/03-rahul-verma.pdf"
```

`render.py` reads its sources from `sources/`, so run it from this directory.
