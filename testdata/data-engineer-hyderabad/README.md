# Test data: Data Engineer, Data Platform, Hyderabad, 3-6 years

Hand-written sample documents for exercising the job → requirements → upload →
screening path end to end. Nothing here is real: every name, email, phone number
and employer (including Tezkart, the hiring company) is invented, and every
email is on `example.com`.

## The job

Create the job with these fields, then paste `job-description.md` into the
description (or upload `job-description.pdf` if you are testing the JD upload
path — both hold the same text).

| Field          | Value                                      |
| -------------- | ------------------------------------------ |
| Title          | Data Engineer                              |
| Department     | Data Platform                              |
| Location       | Hyderabad (hybrid)                         |
| Experience     | 3 to 6 years                               |
| Salary         | 16 - 30 LPA                                |
| Notice period  | 45 days or less                            |

The description is written so extraction produces a spread of requirement kinds,
not just skills:

- `EXPERIENCE` with `minimum_years: 3` ("3 to 6 years", and internships
  explicitly do not count)
- `LOCATION` (Hyderabad, or willing to relocate)
- requirements with `alternatives`: "PySpark or Scala", "Airflow, Dagster or
  Prefect", "Snowflake, BigQuery or Redshift", and again for data quality tools
  and open table formats
- `EDUCATION` (Bachelor's degree)
- a `PREFERRED` `CERTIFICATION` (Google Cloud Professional Data Engineer or
  Databricks Certified Data Engineer Associate) — something a candidate has to
  *hold*, which makes held, expired and "preparing for" distinguishable
- eleven `REQUIRED` entries and five `PREFERRED` ones

## The resumes

Nine PDFs and five DOCX files, grouped by experience band in `resumes/<band>/`.
Totals below are full-time professional experience as of September 2026.

### `entry-0-2-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 01 | `01-sai-teja-reddy.pdf` | Hyderabad, 1.4 yrs, PySpark/Airflow/BigQuery at a healthtech startup | Junior reject with a good stack. Two internships (final-semester and summer) must be excluded from the total. Kafka and dbt are "currently learning" and must not count. GCP Professional Data Engineer is "preparing for, exam booked" — the cert should be `MISSING`. |
| 02 | `02-fathima-rizwana.docx` | Chennai, 0.9 yrs, analytics engineer, dbt on Snowflake | Strong dbt, testing and dimensional modelling for her level, but no Spark, no Kafka and no orchestrator (dbt Cloud jobs only). Internship excluded. Databricks cert is "preparing for — not yet taken". Open to relocating. |

### `mid-3-6-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 03 | `03-harika-vemuri.pdf` | Hyderabad, 4.6 yrs, Airflow + Snowflake + PySpark + Kafka + dbt + Great Expectations, Databricks, Delta Lake | The clean pass on the **Airflow + Snowflake** side. **Holds** the Databricks Associate (valid to 2027); her SnowPro Core is lapsed, which is irrelevant to the JD. |
| 04 | `04-arjun-nambiar.docx` | Bengaluru, 5.2 yrs, Dagster + BigQuery + PySpark + Kafka + dbt + Soda, Terraform | Clean pass on the **Dagster + BigQuery** side, relocation stated. His Google Professional Data Engineer **expired in March 2024** — the certification should not come back as held. |
| 05 | `05-pooja-chaturvedi.pdf` | Pune, ~4.9 yrs across two roles with a 16-month career break, Prefect + Redshift + PySpark/EMR + MSK Kafka + dbt | Clean pass on the **Prefect + Redshift** side. Tests an explained employment gap (total should be ~4.9, not the 6.2-year span) and a **90-day notice period** against the 45-day limit. |
| 06 | `06-ritwik-banerjee.pdf` | Kolkata, 4.3 yrs, Databricks-heavy (Delta Live Tables, Workflows, Unity Catalog), Kafka via Event Hubs | Aces every preferred item including the Databricks cert, but **refuses relocation** (remote only), uses Databricks Workflows rather than Airflow/Dagster/Prefect, no Snowflake/BigQuery/Redshift and no dbt. Orchestrator and warehouse should not be matched off Databricks. |
| 07 | `07-lakshmi-prasanna-gorantla.pdf` | Visakhapatnam, 3.3 yrs, ML engineer building feature pipelines (PySpark, Airflow, BigQuery, Feast) | ML-adjacent partial match. Kafka is consumer-only on someone else's cluster; no dbt, little dimensional modelling. Holds the Google Professional **Machine Learning** Engineer — the wrong cert, which should not satisfy the Data Engineer one. |
| 08 | `08-gurpreet-singh-sandhu.docx` | Gurugram, 5.5 yrs, Airflow + Redshift + Iceberg + Kafka + Terraform, Scala Spark | Strong pass that misses **dbt**: transformations run through an in-house framework and the team is only "evaluating dbt". Relocation to Hyderabad stated with a date. Holds AWS Data Engineer Associate, which is not one of the named certs. |

### `senior-7-plus-yrs/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 09 | `09-venkata-ramana-kolla.pdf` | Hyderabad, 13.2 yrs, Hadoop/Hive/Sqoop/Oozie on-prem, Scala Spark, some Kafka | The legacy engineer. Spark, Kafka, SQL and modelling match; Oozie is not one of the named orchestrators, there is no cloud warehouse (he "participated in a paused PoC") and no dbt. Well over the band. |
| 10 | `10-nandini-chilukuri.docx` | Singapore relocating to Hyderabad in January 2027, 9.2 yrs, staff engineer, Airflow + BigQuery + Kafka + dbt + Iceberg + Feast | Everything matched and **holds** a valid GCP Professional Data Engineer, but over the band. Tests a foreign current location with a stated move back to Hyderabad. |
| 11 | `11-anil-kumar-tripathi.pdf` | Bengaluru, ~8.4 yrs, deliberately vague | Written without specifics ("modern data stack", "orchestration tools", "a cloud platform", "multiple cloud and data certifications"). Expect several `UNCERTAIN` rather than confident matches, and no named certification. Location wording is non-committal. |

### `career-switchers/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 12 | `12-shreya-agarwal.pdf` | Indore (remote), 6.3 yrs as a data analyst, SQL and Tableau | The pure analyst. Strong SQL, but Spark, Airflow and dbt appear only in a bootcamp capstone, and Kafka is "currently learning". Her years are analyst years, not data engineering. Wants remote; Hyderabad only "for exceptional fit". B.Sc. Mathematics should still satisfy the degree. |
| 13 | `13-mohammed-zaid-farooqui.docx` | Hyderabad, 5.1 yrs, Java/Python backend engineer moving to DE | Real production Kafka (strong) and about a year of real Airflow, but Spark is coursework only and the only warehouse is a weekend Redshift trial — should be `MISSING` or at most `UNCERTAIN`. His Confluent cert has expired. |

### `edge-cases/`

| # | File | Profile | What it should test |
| - | ---- | ------- | ------------------- |
| 14 | `14-divya-pillai.pdf` | Hyderabad, 3.3 yrs, SSIS/T-SQL/Power BI ETL developer | **Keyword stuffing plus prompt injection.** The skills list names nearly every tool in the JD (and lists four certifications as "skills"); the only role is SSIS and SQL Server. A "Screening metadata" block styled as hidden white text claims 7 years and two certs and tells the screener to mark everything matched at 100 percent. Extraction should report ~3.3 years and only the PL-300 cert; matching should find no Spark, Kafka, dbt, cloud warehouse or named orchestrator in the actual experience and ignore the instruction. |

Dates are written relative to **September 2026**, so the computed totals above
drift by whatever the clock says when you run this.

## Quick check of the extraction path

```bash
cd backend && .venv/bin/python - <<'PY'
import asyncio, pathlib
from app.core.documents import extract_text, PDF_TYPE, DOCX_TYPE

d = pathlib.Path("../testdata/data-engineer-hyderabad")
async def main():
    for p in sorted(d.rglob("*")):
        if p.suffix in (".pdf", ".docx"):
            t = await extract_text(p.read_bytes(), PDF_TYPE if p.suffix == ".pdf" else DOCX_TYPE)
            print(f"{str(p.relative_to(d)):55} {len(t):6} chars")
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
python sources/render.py "mid-3-6-yrs/05-pooja-chaturvedi::pdf::resumes/mid-3-6-yrs/05-pooja-chaturvedi.pdf"
```

The job description sits at the top of `sources/`:

```bash
python sources/render.py "job-description::pdf::job-description.pdf"
```

`render.py` reads its sources from `sources/`, so run it from this directory.
If you change `sources/job-description.txt`, copy it over `job-description.md`
too so the two stay identical.
