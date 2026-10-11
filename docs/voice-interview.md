# The AI phone screen (voice interview)

How the telephonic round works end to end: the link, the call, how a call is
judged, what happens when the candidate is busy, when a link expires, and how
far it scales. It is a **voice** call in the candidate's browser. There is no
telephone network.

Code: `backend/app/features/interviews/` (`script.py` the prompt,
`live_call.py` and `listener.py` the server's side of the call, `hearing.py`
what it heard), `backend/app/core/voice.py`, `frontend/src/features/interview/`.
Decision record: D21 (the call) and D23 (the telephonic round). The call has
been a **GPT-Live** session since 2026-10-03.

## The short answers

| Question | Answer |
| --- | --- |
| What runs the call? | OpenAI's `gpt-live-1`, a full-duplex voice model: it listens while it speaks, so pauses, interruptions and "mm-hm"s are handled the way a person on a phone call handles them. It runs the whole call from **one prompt** with the role and the candidate's questions. |
| Does a strong candidate still need the HR to be shortlisted? | **No.** A PASS shortlists them by itself. Only an UNSURE result waits for the HR. A FAIL is rejected by itself. The HR is emailed a PASS and an UNSURE, never a FAIL. |
| How is a call judged good? | What OpenAI heard on the call, on our server's own line into it, is filed under the questions; one model call marks each answer 0 to 10 with a quote, and **code** turns the marks into PASS, UNSURE or FAIL. |
| How do we know the candidate is busy? | Maya asks "Is this a good time to talk?" before any question. If they say no, she says goodbye; the server hears a goodbye before any question, ends the session, and the link keeps working. |
| When does a link expire? | 10 days after it is sent (`INTERVIEW_LINK_DAYS`), or as soon as one interview is completed. The HR can send a new link at any time. |
| What carries the audio? | WebRTC, directly between the candidate's browser and OpenAI. None of our servers is in the audio path. |
| How does Maya sound? | Like an HR recruiter in the HR's country (`hr_users.country`): a voice and a way of speaking per country (`script.VOICES`). India first: GPT-Live has no Indian voice yet, so the warm `gleam` voice with an Indian HR recruiter's phrasing from the prompt. |

## The pieces

**During the call**, our server opens the session and listens on its own line
into it. The audio goes straight between the browser and OpenAI.

```mermaid
flowchart LR
    Page["Candidate's browser<br/>interview page"]
    API["HR Mitra API"]
    Live["OpenAI GPT-Live<br/>gpt-live-1"]

    Page -->|"start, then the WebRTC offer"| API
    API -->|"open the session: prompt, voice, our key"| Live
    API -->|"the answer (no key, no prompt)"| Page
    Page <-->|"live audio over WebRTC"| Live
    API <-->|"its own line: both sides' words,<br/>and commands"| Live
```

**Before and after the call**, everything runs on our side: the invite goes
out from a queued task, and the call is scored on the worker.

```mermaid
flowchart LR
    Page["Candidate's browser"]
    API["API"]
    Store[("Object storage")]
    Queue[["Redis queue"]]
    Worker["Worker"]
    OpenAI["OpenAI<br/>text model"]
    DB[("PostgreSQL")]
    Mail["Email"]

    Page -->|upload recordings| API
    API --> Store
    API -->|score task| Queue
    Queue --> Worker
    Worker -->|mark answers| OpenAI
    Worker -->|result, move candidate| DB
    Worker -->|"invite link, and PASS or UNSURE to the HR"| Mail
```

## One interview, start to finish

```mermaid
sequenceDiagram
    autonumber
    participant HR
    participant M as Email
    participant C as Candidate page
    participant API
    participant L as OpenAI GPT-Live
    participant W as Worker
    participant T as OpenAI text model

    Note over API: Candidate reaches TELEPHONIC_ROUND<br/>(PASS screening, or the HR moves a REVIEW)
    API->>W: queue the invite task
    W->>W: new link token, only its SHA-256 stored
    W->>M: send the link, valid for 10 days
    M-->>C: email with the link
    C->>API: GET /interviews/:token
    API-->>C: what the page shows (no questions)
    C->>API: POST start (consent given)
    API-->>C: attempt, question count, length
    C->>API: POST photo (the first camera photo)
    C->>API: POST call with the page's WebRTC offer
    API->>L: open the session with the prompt, the voice and our key
    L-->>API: the WebRTC answer and the session id
    API-->>C: the WebRTC answer only (no key, no prompt)
    API->>L: attach the server's own line to the session
    Note over C,L: live audio over WebRTC, both ways
    L-->>API: session.started
    API->>L: commentary "greet the candidate now"
    loop the conversation, 10 minutes at most
        L-->>C: her voice, and her words as captions
        C-->>L: the candidate's voice
        L-->>API: both sides' words as they are said
        API->>API: file each answer under the question her words asked
    end
    opt she reaches the closing with a question never asked
        API->>L: commentary "ask this question first"
    end
    opt 8 minutes in
        API->>L: instruction "about two minutes are left"
    end
    L-->>API: her goodbye (or the 10 minutes are up)
    API->>API: store what was heard and why it ended
    API->>L: session.close
    L-->>C: session.closed
    C->>API: POST recording (whole call + microphone)
    alt goodbye after the questions, or time up
        API-->>C: 202 accepted, link used up (COMPLETED)
        API->>W: queue the score task
        W->>T: mark each answer 0 to 10 with a quote
        T-->>W: marks, summary, good signs, things to check
        W->>W: code decides PASS, UNSURE or FAIL and moves the candidate
        opt PASS or UNSURE
            W->>M: result email
            M-->>HR: result, good signs, things to check
        end
    else goodbye before any question (not a good time)
        API-->>C: 409 CALL_PAUSED, the link still works
    end
```

### The conversation

All of it is in **one prompt** (`script.instructions`), built per call from
the candidate, the opening and the HR's country:

1. **Who she is and how she speaks.** Maya, an HR executive at the HR's
   company; for India, a calm, warm, polite Indian HR recruiter: "Is this a
   good time to talk?", "Okay, noted.", "Please go ahead.", "Take your time.",
   no American slang, salaries per month or per year (in rupees or lakhs),
   notice in days.
2. **The greeting.** By name, that she is an AI assistant, that the call is
   recorded and takes about ten minutes, and whether now is a good time. The
   session waits for someone to speak, so the server tells her to start the
   moment the page is on the line.
3. **The questions, in order, every one**, frozen when the link is made: their
   current role; "Tell me about a piece of work you did recently, and what
   part of it was yours."; four questions about the work written for this
   candidate from the JD and their CV (`interview_questions.v5`); why they are
   looking for a change; notice period; "What is your current salary, and
   what are you expecting for this role?". **No follow-ups of her own**: each
   question carries points (`question_weights`), and the page shows only
   these.

   **Any line of work** (2026-10-05): the questions about the work are asked
   in the role's own craft, so a cook is asked about cooking, not projects and
   tools, and the fixed questions say "salary" and "work" rather than "CTC"
   and "project", words a cook or a driver may not know. The weights are saved
   with the link when it is made, so a link sent with the old wording still
   scores the same.

   **Where they can work** (2026-10-11): between notice period and salary,
   one more question, worth no points, for a candidate whose CV shows another
   country than the opening's, or who does not say where they live when the
   opening needs the right to work there (`jobs.needs_work_rights`). It asks
   whether they would relocate (a role in an office) and whether they may
   work there or need a visa (when the opening needs it). Never nationality.
4. **The closing**: "That's all my questions. Do you have any questions for
   the team?", then thanks and "Goodbye, have a nice day."

**Rules she follows:**

- **Pay.** She asks for current and expected salary and never says a salary
  figure, a budget or a range, and never negotiates. **The pay band never
  reaches her**: lines of the JD about pay are taken out in code
  (`without_pay`). The most hike the role offers is in the prompt **only when
  the HR put one on the opening** (`jobs.max_hike_percent`, optional): then
  she may say "up to N% over your current salary"; otherwise the hiring team
  discusses it.
- **Questions about the role** are answered from the JD and the form's facts:
  title, where and how (on-site, hybrid, remote), experience asked for, and
  the notice period accepted. Anything else (the team, next steps): the
  hiring team will get back to them.
- **Off topic.** A harmless question ("is smoking harmful?", "what is 2+2?")
  gets one short sentence, then "I'm here for the interview" and the question
  again. She never helps with a task, teaches, or writes code.
- **Repeats and pauses.** "Sorry?" gets the question again, more simply. A
  pause mid-answer is waited out; an interruption stops her and she listens.

## What the server does on the call

The server's line into the session (`listener.py`, `live_call.py`) hears both
sides' words as OpenAI heard them and sends nothing on an ordinary turn. It
steps in only for what she must not get wrong:

```mermaid
flowchart TD
    S["session started"] --> G["tell her to greet the candidate"]
    W["a line of hers ends"] --> Q{"says most of a question?"}
    Q -->|yes| F["file what the candidate says next<br/>under that question"]
    W --> C{"the closing, with a question<br/>never asked, and a minute left?"}
    C -->|yes| M["tell her to ask it first<br/>(once per question)"]
    W --> B{"goodbye?"}
    B -->|"after a question"| E1["ended: completed"]
    B -->|"before any question"| E2["ended: not a good time<br/>(the link stays theirs)"]
    E1 --> K["keep what was heard, then end the session"]
    E2 --> K
    T["8 minutes in"] --> N["quiet instruction: two minutes left"]
    U["10 minutes"] --> Y["tell her to say goodbye now, then end the session"]
```

- **What was heard** is stored as it always was: the candidate's lines, each
  under the question asked before it, her lines, and why the call ended. The
  scoring and the pages read calls from before and after the change alike.
- **Only the server can send commands.** The browser's data channel receives
  the call's events (captions, who is speaking, the end) and sends nothing.

## How a call ends

A call ends one of three ways. Only a **completed** call uses the link up.

```mermaid
stateDiagram-v2
    [*] --> Connecting: candidate presses Start
    Connecting --> Live: audio connected, recording started
    Connecting --> Paused: microphone or connection failed
    Live --> Sending: the server ended the session
    Live --> Paused: left, or line dropped
    Sending --> Done: recordings saved (link used up)
    Sending --> Paused: 409 CALL_PAUSED (asked to talk later)
    Sending --> Failed: upload failed
    Failed --> Sending: "Try again"
    Paused --> [*]: link still works, next attempt starts at question 1
    Done --> [*]
```

- **Busy.** "Is this a good time to talk?" No: she says they can open the same
  link later and says goodbye. The server hears a goodbye before any question,
  keeps that, and ends the session. The page uploads as it always does, and
  the server answers `409 CALL_PAUSED`: nothing is completed or scored, and
  the link still works.
- **Dropped line or closed tab.** Paused, link still valid.
- **A whole call whose recording never arrives** (the upload failed and the
  tab was closed, or every retry failed) is **our failure, not the
  candidate's**. If the server heard the call to its end (the last question
  answered, or the time ran out), a sweep every five minutes completes it
  once the upload is five minutes late and scores it from what the server
  heard, which is what it is scored from anyway. The HR has no recording to
  play and the summary says so. A call left before the end stays paused.
- **Limits.** 10 attempts per link, 20 starts and 60 look-ups per IP address
  per hour. Each attempt opens a paid session, so these stop a link being
  leaned on.

## How a call is judged

```mermaid
flowchart TD
    H{"Did our server hear<br/>the whole call?"} -->|"yes (HEARD to the end)"| A["What OpenAI heard on the live call,<br/>each stretch under the question asked before it"]
    H -->|"no (LOST, or closed early)"| B["Transcribe the uploaded recording,<br/>for the HR to read only"]
    B --> D2["One model call: marks for the HR"]
    D2 --> U2["UNSURE, always<br/>HR decides, told why"]
    A --> D["One model call: per question<br/>answered?, score 0-10, reason, quote"]
    D --> E["Drop any quote the candidate never said"]
    E --> F{"Every question reached and answered,<br/>and average at least 7?"}
    F -->|yes| P["PASS<br/>shortlisted"]
    F -->|no| G{"Of the questions reached: average<br/>under 4, or fewer than half answered?"}
    G -->|yes| R["FAIL<br/>rejected"]
    G -->|no| U["UNSURE<br/>HR decides"]
```

- The average is the total of the marks over **every question asked**, so an
  unanswered question counts as zero.
- **A question the call never reached counts neither way.** Ten minutes can
  run out with questions left. Counting those as unanswered used to reject a
  candidate who answered three of seven well. Now the FAIL test looks only at
  the questions asked, and a call with questions left can never PASS, so at
  best it is UNSURE and the HR decides. How far the call got is the last
  question the server heard answered (`questions_reached` in
  `interviews/assessment.py`).
- **The model reads, code decides.** The thresholds (`PASS_AVERAGE = 7`,
  `FAIL_AVERAGE = 4` in `interviews/assessment.py`) are code, so the same marks
  always give the same result and nothing the candidate says can argue with it.
- **Why the transcript is ours:** a page can be made to upload anything. A
  forged transcript would otherwise move a candidate on by itself.
- After scoring, the microphone-only file is deleted. The whole-call recording
  stays for the HR to listen to (every play is audit-logged) until the
  retention purge.
- The move only happens **from the telephonic round**: if the HR has already
  moved the candidate, the result is recorded and nothing else changes.
- While a result is still to come (a call started on the link, or a call being
  scored), the HR's own move out of the telephonic round is refused with
  `409 INTERVIEW_PENDING`. On a link nobody has started a call on, the HR may
  decide straight away (2026-09-29): the link is cancelled, nobody is emailed,
  and the candidate who opens it is told the interview is no longer needed.
- **Pay is read in the opening's own period** (`assess_interview.v9`,
  2026-10-05). The marking prompt gets the band as the opening states it
  ("₹25,000 to ₹32,000 a month" or "12 to 15 LPA", `app/core/pay.py`), and a
  figure said with no period is read in that period: for a monthly band,
  "twenty-two thousand" is ₹22,000 a month. The salary line the HR reads
  (current, expected, the hike against `max_hike_percent`) is written back in
  the same period.
- **Salary in the currency it was said in** (`assess_interview.v11`,
  2026-10-11): never converted. An Indian candidate's "twelve lakhs" on a role
  in dollars reads "12 LPA now, expects USD 90,000 a year", with no hike
  between two currencies.
- **Not eligible** (2026-10-11): an opening that needs the right to work
  there, sponsors no visa, and a candidate who said they need one is never a
  PASS: UNSURE, with "Not eligible: ..." first in what the HR checks. Would
  not relocate to an office role is the same. Lives there, would relocate,
  or is allowed to work there are facts beside the salary.

What is **not** judged: network quality, accent, or how the candidate sounds.
Only what they said, against the question it answered.

## Who took the call: photos (2026-09-29)

Nothing else shows the HR that the person on the call is the candidate, so
the page takes **three camera photos** during each attempt: as it starts,
at a random moment in the middle (1 to 3 minutes in), and as the call closes.
The consent line says so, and the candidate confirms they are the person named.

```mermaid
sequenceDiagram
    actor C as Candidate
    participant Page
    participant API
    C->>Page: Start (consent given)
    Page->>C: asks for the camera
    alt camera refused or missing
        Page-->>C: "The interview needs your camera", no attempt used
    else camera on
        Page->>API: POST /start (an attempt)
        Page->>API: POST /photo (the first)
        Page->>API: POST /call
        API-->>Page: the call opens, only because the first photo is in
        Page->>API: POST /photo (middle, then as it closes)
    end
```

- **Required** (2026-09-29, reversing "optional" the same day, so nobody
  answers for the candidate off camera). The page asks for the camera before
  the attempt starts, so turning it down costs no attempt; the server opens no
  call (`409 CAMERA_REQUIRED`) until the attempt's first photo is in, so a
  page that skips the camera gets no interview.
- **Small**: 320 pixels wide, JPEG quality 0.6, about 10 KB each.
- **Shown to the HR** on the candidate's overview beside the CV details, and
  on the telephonic round tab. Calls from before this have none.
- **No face matching.** The HR looks at the photos and compares them with the
  person they meet later. No model sees them.
- **Checked on the way in**: only during a started attempt (up to its length
  plus three minutes), at most three per attempt, and only a JPEG by its
  bytes, at most 100 KB.
- **Kept like the recording**: in our bucket, each view audit-logged
  (`interview.photo_viewed`), deleted on erasure and by the retention purge.

## Expiry

```mermaid
stateDiagram-v2
    [*] --> INVITED: link emailed (expires_at = now + 10 days)
    INVITED --> COMPLETED: recording uploaded
    INVITED --> COMPLETED: heard to its end, no upload after 5 minutes
    INVITED --> CANCELLED: HR sends a new link
    INVITED --> CANCELLED: HR decides before the call
    INVITED --> CANCELLED: opening closed (not a call under way)
    INVITED --> EXPIRED: expires_at passes (worked out when read)
    EXPIRED --> [*]: HR can resend or decide
    CANCELLED --> [*]
    COMPLETED --> [*]: scored on the worker
```

- `expires_at` is set when the link is made: `INTERVIEW_LINK_DAYS`, default
  10, allowed 1 to 60.
- **EXPIRED is not stored.** It is `INVITED` with `expires_at` in the past,
  worked out whenever the row is read, so no scheduled job has to run for a
  link to stop working.
- **One live link per candidate**, enforced by a unique index. A resend
  cancels the old link first; the old one then says "replaced by a newer one".
- Once a link has expired, nothing is waiting, so the HR can move the
  candidate themselves or send a new link with another 10 days.
- The candidate is never moved automatically for not taking the call. They
  stay in the telephonic round until the HR acts.

## When the opening changes

Candidates are never emailed about any of this. The link's page says why it
cannot be used.

| The HR | Links not used yet | The candidate who opens one sees |
|---|---|---|
| Pauses the opening | Kept, with their own expiry | "Hiring for this role is paused" |
| Archives it | Kept, with their own expiry | "Hiring for this role is paused" |
| Resumes or restores it | Work again | The interview, as before |
| Closes it | Cancelled | "This role has been filled" |

- **A call under way when the HR closes is left to finish** and its recording
  is scored; that link cannot start another attempt.
- **No new link is sent while the opening is not recruiting**, by the worker or
  by a resend (`409 JOB_NOT_RECRUITING`). On resume or restore, each candidate
  who reached the telephonic round in the meantime and never had a link is sent
  one.
- Pause, Close and Archive each say this in their confirmation, with the number
  of unused links.

## Scale

**What each interview costs us**, not OpenAI:

| Step | Where | Size |
| --- | --- | --- |
| Look-up and start | API | Two small requests |
| Opening the call | API | One HTTPS call to OpenAI, then one WebSocket held for the call |
| The call itself | Browser and OpenAI | No audio on our servers; the API holds one idle WebSocket per call |
| Upload | API, then object storage | Two files at 24 kbit/s: about 1.8 MB each for 10 minutes (15 MB cap each) |
| Scoring | Worker | One text model call |

**Cost:** `gpt-live-1` is $0.05 a minute, billed per second, plus 15 seconds
when a session opens: about $0.51 for a full 10-minute call.

The number of calls at the same moment is limited by:

1. **GPT-Live's concurrent sessions**, by usage tier (25 to 500). The first
   ceiling to raise before a large hiring drive.
2. **The API's WebSockets**, one per call in progress, in the process that
   opened it. Idle, so a few hundred per process is comfortable.
3. **Upload memory on the API.** The two files are read into memory before
   they are stored. At very high volume the fix is a signed URL straight to
   storage.
4. **Worker throughput** for scoring, which only delays a result.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `INTERVIEW_LINK_DAYS` | 10 | How long a link works if nobody completes it |
| `INTERVIEW_MAX_SECONDS` | 600 | Length of one attempt; the page counts it down and the server ends it |
| `OPENAI_LIVE_MODEL` | `gpt-live-1` | The voice model the browser talks to |
| `OPENAI_TRANSCRIPTION_MODEL` | `whisper-1` | Transcribes an uploaded recording, for a call the server did not hear |

Maya's voice is not a setting: it follows the HR's country (`script.VOICES`).
