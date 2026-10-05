# HR Mitra — V1 TDD

> Working document, **tracked in git** since PR #10 — the "git-ignored, not
> pushed" note this file used to carry was wrong. Stored 2026-09-21. Wording is
> the author's original; only markdown structure was restored. The step-by-step
> build plan derived from this is in
> [`implementation-plan-v1.md`](implementation-plan-v1.md).
>
> **Superseded in part.** The `Database` section, the company / admin / HR /
> recruiter account model and the `company_phone_numbers` table were replaced on
> 2026-09-21 by decision **D10** in the plan: an HR registers independently,
> there are no roles and no quota, and pricing is per resume. The agreed data
> model is [`docs/database-schema.md`](../../docs/database-schema.md). Everything
> else here — the product idea, the user journey, the screening philosophy and
> the worked examples — still stands.
>
> **Phase 4 superseded, 2026-09-25 (D21).** There is no AI phone call.
> Candidates the HR selects are emailed a link that opens a 3–5
> minute voice interview with an AI agent in their browser; the transcript
> becomes answers, a summary and a recommendation, and the HR decides. The
> call's questions and consent rules carry over; telephony, caller ID and the
> HR's phone number do not. See Epic 4 in the plan.
>
> **Step 1 and pay revised, 2026-10-05 (D24 to D27, T49 in the plan).** An
> opening no longer starts from a title and a form: the HR gives only the JD
> (a file or a few typed lines), the one model call that reads its
> requirements also fills in the form, and the HR checks and saves it. Only
> then does the opening count against the free plan. Later form edits are
> written into the requirements by code; the form wins over the JD. Pay is
> whole rupees **per month or per year** (INR only), not LPA alone, and the
> call asks for "current salary", not "CTC", so it fits a cook or a driver as
> well as a developer. The CTC and LPA examples below are the original wording.

## What are we building?

**HR Mitra — Your AI hiring assistant**

The basic idea is simple:

HR uploads a JD → uploads CVs → HR Mitra screens them → shortlisted candidates
get an AI phone call → HR sees the result.

We're solving the boring part of recruitment, not trying to build another
LinkedIn or full ATS.

## The problem

Imagine an HR has 200 CVs for one Python developer opening.

Today they might have to:

- Open CV
- Check experience
- Check programming language
- Check frameworks
- Check location
- Decide whether it's worth calling
- Call the candidate
- Ask basic questions
- Write down answers

Most of this is repetitive.

HR Mitra handles the first layer.

## V1 user journey

### Step 1 — HR creates an opening

HR enters a Job Title:

```
Python Developer
```

Job Description:

```
4+ years experience
Python
REST APIs
SQL
FastAPI / Flask / Django
AWS preferred
Location: Pune
```

HR clicks: **Create Opening**

### Step 2 — HR uploads CVs

HR can upload:

```
candidate1.pdf
candidate2.pdf
candidate3.pdf
candidate4.docx
...
```

We shouldn't make HR upload candidates one by one.

Bulk upload should be supported from day one.

### Step 3 — HR Mitra screens them

For every CV:

```
Rahul Sharma       PASS
Amit Kumar         REJECT
Sneha Patil        REVIEW
```

But importantly, don't just show:

```
AI Score: 87%
```

That's not very useful.

Instead:

```
PASS

✓ 5.2 years experience
✓ Python
✓ REST APIs
✓ FastAPI
✓ SQL

Missing:
AWS

Reason:
Candidate meets the minimum experience and required
backend skills. AWS is preferred, not mandatory.
```

For rejection:

```
REJECT

Reason:
Candidate has 2.1 years of experience.
The job requires a minimum of 4 years.
```

And when the CV is unclear:

```
REVIEW

Reason:
CV mentions Python development but doesn't clearly
establish the candidate's total professional experience.
```

REVIEW is important.

We don't want AI confidently rejecting good candidates.

### What happens after PASS?

HR sees: Rahul Sharma

```
CV Screening
PASS

[ Start AI Screening Call ]
```

HR clicks it.

HR Mitra calls the candidate.

## AI phone screening

The call shouldn't be some crazy AI interview.

V1 should be around 3–5 minutes.

Something like:

> "Hi Rahul, I'm calling regarding the Python Developer opportunity. Is this a
> good time for a quick screening?"

Then:

- How many years of professional Python experience do you have?
- Which Python frameworks have you worked with?
- What is your current CTC?
- What are your expected salary expectations?
- What is your notice period?
- Are you interested in this opportunity?
- Is Pune/work arrangement acceptable?

That's enough for V1.

## Call dashboard

This is actually an important part of the product.

HR should immediately know what happened.

```
AI Calls

Completed       18
Pending         12
No Answer        5
Busy             2
Failed           1
```

Candidate level:

| Candidate | CV     | Call       | Status   |
| --------- | ------ | ---------- | -------- |
| Rahul     | PASS   | Completed  | Review   |
| Amit      | PASS   | No Answer  | Pending  |
| Sneha     | PASS   | Not Called | -        |
| Raj       | REJECT | -          | Rejected |

## Candidate page

Click Rahul:

```
Rahul Sharma
Python Developer

--------------------------------

CV SCREENING

✓ 5.2 years experience
✓ Python
✓ FastAPI
✓ REST APIs
✓ SQL

Missing:
AWS

Decision: PASS

--------------------------------

AI CALL

Status: COMPLETED
Duration: 04:12

Current CTC: ₹16 LPA
Expected CTC: ₹20 LPA
Notice Period: 30 days
Interested: Yes

--------------------------------

AI SUMMARY

Candidate has 5+ years of Python backend experience,
primarily working with FastAPI and REST APIs.

Currently earning ₹16 LPA and expecting ₹20 LPA.
Available with a 30-day notice period.

[ View Transcript ]

[ Move to Interview ]   [ Reject ]
```

That's basically the product.

## Architecture

```mermaid
flowchart LR

    HR[HR / Recruiter]

    UI[React Web App]
    API[FastAPI]
    DB[(PostgreSQL)]
    STORAGE[(File Storage)]
    QUEUE[(Redis Queue)]
    WORKER[Background Worker]
    PARSER[CV Parser]
    AI[LLM]
    VOICE[Voice Provider]
    CAND[Candidate]

    HR --> UI
    UI --> API

    API --> DB
    API --> STORAGE
    API --> QUEUE

    QUEUE --> WORKER
    WORKER --> PARSER
    PARSER --> AI
    AI --> DB

    API --> VOICE
    VOICE --> CAND
    VOICE -. Call Status .-> API
```

## Database

Don't create 50 tables.

Start with these:

### companies

```
id
name
created_at
```

### users

```
id
company_id
name
email
password_hash
role
created_at
```

Roles:

```
ADMIN
HR
RECRUITER
```

### jobs

```
id
company_id
title
description
requirements
status
created_by
created_at
```

### candidates

```
id
name
email
phone
created_at
```

### applications

This connects a candidate to a particular job.

```
id
candidate_id
job_id
status
created_at
updated_at
```

### resumes

```
id
candidate_id
application_id
file_url
file_name
parsed_text
parsed_data
```

### screenings

```
id
application_id
decision
matched_requirements
missing_requirements
uncertain_requirements
reason
model_name
prompt_version
created_at
```

### calls

```
id
application_id
provider
provider_call_id
from_number
to_number
status
started_at
answered_at
ended_at
duration
recording_url
transcript
summary
created_at
```

### audit_logs

```
id
company_id
user_id
action
entity_type
entity_id
metadata
created_at
```

## CV processing flow

When HR uploads 100 CVs:

```
Upload
  ↓
Store CV
  ↓
Create resume record
  ↓
Queue background job
  ↓
Extract text
  ↓
Extract candidate information
  ↓
Compare against JD
  ↓
PASS / REJECT / REVIEW
  ↓
Update dashboard
```

Don't make the HTTP request wait for all this.

HR uploads → API responds → processing happens in background.

## How AI should actually be used

This part matters.

Don't let the LLM make every decision.

For example:

```
JD requires minimum 4 years

CV says 2.5 years
```

That's a straightforward rule.

Code can handle it.

But:

```
"Worked extensively with Python-based backend
systems for several years..."
```

Now AI can help interpret the CV.

So:

### Deterministic logic

Use code for:

- minimum experience
- required location
- mandatory certifications
- explicit required skills

### LLM

Use AI for:

- extracting information
- understanding variations in CV wording
- mapping similar technologies
- explaining evidence
- handling ambiguous cases

This makes HR Mitra much more trustworthy.

## AI call flow

```
HR clicks Start Call
        ↓
Backend checks:
  ✓ Candidate has phone
  ✓ HR has permission
  ✓ Company has verified number
  ✓ Call is allowed
        ↓
Create call record
        ↓
Telephony provider
        ↓
Candidate's phone rings
        ↓
Webhook updates status
        ↓
AI conversation
        ↓
Call ends
        ↓
Transcript
        ↓
Extract answers
        ↓
Generate summary
        ↓
Dashboard updated
```

Call statuses:

```
REQUESTED
INITIATED
RINGING
ANSWERED
NO_ANSWER
BUSY
FAILED
COMPLETED
```

## Very important: HR's number

This is one thing I'd prove before building the entire calling system.

Your desired experience is:

```
HR/company number
        ↓
Candidate's phone
```

Not:

```
Random AI provider number
        ↓
Candidate
```

So we need a proper company-number setup.

Database:

### company_phone_numbers

```
id
company_id
phone_number
provider
provider_number_id
verification_status
is_active
```

The frontend should never simply accept:

```
from_number = "+91XXXXXXXXXX"
```

and trust it.

Backend should select only a verified/authorized number.

Also, before production in India, validate the telephony provider's current
requirements around caller ID, consent, recording, and applicable telecom
rules.

## Permissions

Simple initially:

### Admin

Can:

- manage company
- manage users
- manage phone numbers
- see everything

### HR

Can:

- create jobs
- upload CVs
- screen candidates
- initiate calls
- view transcripts

### Recruiter

Can:

- view assigned jobs
- upload CVs
- view candidates

## Security

Because we're handling CVs and phone calls, this can't be an afterthought.

Minimum:

- Tenant isolation
- Private CV storage
- Access-controlled downloads
- Role-based permissions
- Audit logs
- File size/type validation
- Rate limiting
- Data deletion
- Retention policy
- Protected transcripts/recordings
- Minimal candidate data sent to external AI providers

Most importantly:

**Company A must never be able to access Company B's candidates.**

## API

Initial API can stay small:

```
POST   /auth/login

POST   /jobs
GET    /jobs
GET    /jobs/{job_id}

POST   /jobs/{job_id}/applications

POST   /applications/{id}/resume
GET    /applications/{id}

POST   /applications/{id}/screening/retry

POST   /applications/{id}/calls
GET    /applications/{id}/calls

GET    /calls/{id}

POST   /webhooks/calls
```

That's enough to start.

## V1 development plan

### Phase 1 — Basic product

Build:

- Login
- Company
- Users
- Create opening
- JD upload/paste
- Jobs dashboard

### Phase 2 — CV screening

Build:

- Bulk CV upload
- PDF/DOCX extraction
- Candidate creation
- Screening
- PASS / REJECT / REVIEW
- Reason/evidence

### Phase 3 — HR dashboard

Build:

- Candidate list
- Filters
- Candidate detail
- Screening history
- Audit log

At this point you already have a usable product.

### Phase 4 — AI calling

Now do the telephony spike.

Prove:

> Can we reliably make the AI screening call using an authorized company/HR
> number?

Then build:

- Start call
- Call status
- Webhooks
- Transcript
- Summary
- Retry

### Phase 5 — Production

Add:

- Permissions
- Usage limits
- Billing
- Data retention
- Monitoring
- Error handling
- Security hardening

## What I'd build first

Honestly, I wouldn't start with the AI phone call.

I'd build this first:

```
JD
 ↓
100 CVs
 ↓
AI + rules
 ↓
PASS / REJECT / REVIEW
 ↓
HR dashboard
```

Then get a few HR/recruiter users to actually try it.

If they say:

> "Holy shit, this saved me 3 hours."

Then add the phone call.

Because the CV screening itself is already a useful product.

## Future

Once the basic loop works, HR Mitra can grow into:

```
JD
 ↓
CV Screening
 ↓
AI Phone Screening
 ↓
Technical Screening
 ↓
Interview Scheduling
 ↓
Candidate Pipeline
 ↓
Offer
```

Potential later features:

- Job portals integration
- LinkedIn sourcing
- WhatsApp
- Interview scheduling
- AI technical interviews
- Candidate ranking/filtering
- Interviewer feedback
- Automated candidate follow-ups
- Recruiter analytics
- Hiring funnel analytics
- Multi-language phone screening

But none of that belongs in V1.

## The actual V1

If I had to write the entire MVP on one sticky note:

```
                   HR MITRA

        "Your AI hiring assistant"

HR creates JD
       ↓
Uploads CVs
       ↓
HR Mitra screens them
       ↓
PASS / REJECT / REVIEW
       ↓
HR chooses candidate
       ↓
AI screening call
       ↓
Answers + transcript + summary
       ↓
HR decides what happens next
```

That's the product.

And I think the interesting part isn't "AI reads CVs" — there are already
plenty of products doing that.

The more differentiated workflow is:

**CV → AI screening → actual phone conversation → structured result → HR
dashboard.**

That gives HR one place to handle the repetitive first round instead of jumping
between CVs, spreadsheets, phone calls and notes.
