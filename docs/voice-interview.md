# The AI phone screen (voice interview)

How the telephonic round works end to end: the link, the call, how a call is
judged, what happens when the candidate is busy, when a link expires, and how
far it scales. It is a **voice** call in the candidate's browser. There is no
video and no telephone network.

Code: `backend/app/features/interviews/`, `backend/app/core/voice.py`,
`frontend/src/features/interview/`. Decision record: D21 (the call) and D23
(the telephonic round).

## The short answers

| Question | Answer |
| --- | --- |
| Does a strong candidate still need the HR to be shortlisted? | **No.** A PASS shortlists them by itself. Only an UNSURE result waits for the HR. A FAIL is rejected by itself. The HR is emailed every result. |
| How is a call judged good? | The candidate's own recording is transcribed on our server, one model call marks each answer 0 to 10 with a quote, and **code** turns the marks into PASS, UNSURE or FAIL. |
| How do we know the candidate is busy? | The interviewer asks "Is now a good time?" before any question. If they say no, the model ends the call with the reason `not_a_good_time`; nothing is uploaded and the link keeps working. |
| When does a link expire? | 10 days after it is sent (`INTERVIEW_LINK_DAYS`), or as soon as one interview is completed. The HR can send a new link at any time. |
| What carries the audio? | WebRTC, directly between the candidate's browser and OpenAI's realtime model. None of our servers is in the audio path. |

## The pieces

**During the call**, our server only hands out a short-lived key. The
audio goes straight between the browser and OpenAI.

```mermaid
flowchart LR
    Page["Candidate's browser<br/>interview page"]
    API["HR Mitra API"]
    RT["OpenAI<br/>realtime voice model"]

    Page -->|start| API
    API -->|mint a 2-minute key| RT
    API -->|key and questions| Page
    Page <-->|live audio over WebRTC| RT
```

**Before and after the call**, everything runs on our side: the invite goes
out from a queued task, and the recording is scored on the worker.

```mermaid
flowchart LR
    Page["Candidate's browser"]
    API["API"]
    Store[("Object storage")]
    Queue[["Redis queue"]]
    Worker["Worker"]
    OpenAI["OpenAI<br/>transcription + text model"]
    DB[("PostgreSQL")]
    Mail["Email"]

    Page -->|upload recordings| API
    API --> Store
    API -->|score task| Queue
    Queue --> Worker
    Worker -->|transcribe, mark answers| OpenAI
    Worker -->|result, move candidate| DB
    Worker -->|invite link, result to HR| Mail
```

## One interview, start to finish

```mermaid
sequenceDiagram
    autonumber
    participant HR
    participant API
    participant W as Worker
    participant C as Candidate page
    participant OAI as OpenAI realtime

    Note over API: Candidate reaches TELEPHONIC_ROUND<br/>(PASS screening, or the HR moves a REVIEW)
    API->>W: queue invite task
    W->>W: 32 random bytes, store only the SHA-256
    W-->>C: email: link, valid for 10 days
    C->>API: GET /interview/:token (what the page shows)
    C->>API: POST start (consent given)
    API->>API: rate limit, attempts under 5, link usable
    API-->>C: frozen questions, greeting, opening, closing (no key)
    C->>API: POST call with the page's WebRTC offer (once per start)
    API->>OAI: open the call with our key, instructions and tools
    OAI-->>API: answer and the call's id (never sent to the page)
    API-->>C: answer, then audio flows between page and OpenAI
    API->>OAI: the server's own line into the call (sideband)
    loop every turn, 10 minutes at most
        C->>OAI: response.create with the exact next line, tagged with its question
        OAI-->>C: speech, then its transcript
        OAI-->>API: the candidate's words as OpenAI heard them, the question tags
        C->>C: move on only if the line was really said
    end
    Note over API: hangs up at the time limit, or at once<br/>if the page changes the session
    API->>API: keep what was heard (HEARD, LOST or TAMPERED)
    C->>API: upload call + microphone recordings, question timings
    API->>API: status COMPLETED (link used up)
    API->>W: queue score task
    W->>W: take what the server heard (or, if it did not hear it all, the upload, and leave it to the HR)
    W->>OAI: one call: mark each answer 0 to 10, with quotes
    W->>W: code decides PASS / UNSURE / FAIL
    W->>W: PASS shortlisted, FAIL rejected, UNSURE stays
    W-->>HR: result email, every time
```

### The conversation

Maya (the interviewer) greets the candidate by name, then says she is an AI,
that the call is recorded, that it takes about ten minutes, and asks whether
now is a good time. Then up to nine questions, frozen when the link is made:

1. Their current role.
2. What they know of the company and why they would join.
3. Four technical questions written for this candidate when the link is made, by
   their own prompt (`interview_questions`): skills the job needs that their
   CV claims first ("you wrote Flask; this role needs Flask"), then what the
   screening left open. Each answer gets **one follow-up** on what they said,
   to show whether they did the work themselves. A resend asks the same ones
   again; if the model does not answer, the technical ones of the HR's
   pre-screen questions are used, and the link goes regardless.
4. Notice period.
5. Where the work is (on-site or hybrid, and the city) and relocation
   (skipped for a remote role).
6. Salary: current and expected. An expectation more than the opening's hike
   cap (`jobs.max_hike_percent`, 30% on the form by default) above the current
   salary is met once, politely, with the cap as a percentage, then one gentle
   counter; whatever they say is accepted. No cap, or no current salary (a
   fresher): the expectation is only noted. **The pay band never reaches the
   candidate's page** (2026-09-30): Maya never says it, and only the scoring,
   on the server, compares the expectation with it.

**Questions about the role.** When a candidate asks whether the role is
remote, hybrid or in the office, where it is, or what it is called, Maya
answers from the opening's own fields (title, work mode, location), handed to
her as `roleFacts`. Anything else about the role, the pay or the next steps
goes to "the hiring team will get back to you", so she never says what the HR
did not.

**The page drives every turn, not the model.** After each answer the page
sends the model one request with the exact next line, and reads back what the
model actually said. Only a line that was really spoken moves the interview
on, so the model cannot skip, reorder or invent a question.

## How a call is judged

```mermaid
flowchart TD
    H{"Did our server hear<br/>the whole call?"} -->|"yes (HEARD to the end)"| A["What OpenAI heard on the live call,<br/>each stretch under the question asked before it"]
    H -->|"no (LOST, TAMPERED, closed early)"| B["Transcribe the uploaded recording,<br/>for the HR to read only"]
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
  best it is UNSURE and the HR decides. How far the call got is the further of
  the page's question marks and the last question the server heard answered
  (`questions_reached` in `interviews/assessment.py`).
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

## Busy, silent, or cut off

A call ends one of three ways. Only a **completed** call uses the link up.

```mermaid
stateDiagram-v2
    [*] --> Connecting: candidate presses Start
    Connecting --> Live: audio connected, recording started
    Connecting --> Paused: microphone or connection failed
    Live --> Paused: not a good time
    Live --> Paused: left, or line dropped
    Live --> Closing: last question done, or 10 minutes up
    Closing --> Sending: goodbye said
    Sending --> Done: recordings saved (link used up)
    Sending --> Failed: upload failed
    Failed --> Sending: "Try again"
    Paused --> [*]: link still works, next attempt starts at question 1
    Done --> [*]
```

- **Busy.** The opening line ends with "Is now a good time?". If the candidate
  says no, the model is told to say they can open the same link later and to
  call `end_interview` with `not_a_good_time`. The page ends the call as
  *paused*: nothing is uploaded and nothing is scored.
- **Silence.** If the candidate says nothing for 12 seconds after Maya stops,
  she checks in, at most twice in a row.
- **Dropped line or closed tab.** Treated like busy: paused, link still valid.
- **A call that never reached a question** has nothing to score and is
  treated as paused.
- **A whole call whose recording never arrives** (the upload failed and the
  tab was closed, or every retry failed) is **our failure, not the
  candidate's**. If the server heard the call to its end (the last question
  answered, or the time ran out), a sweep every five minutes completes it
  once the upload is five minutes late and scores it from what the server
  heard, which is what it is scored from anyway. The HR has no recording to
  play and the summary says so. A call left before the end stays paused.
- **Limits.** 10 attempts per link, 20 starts and 60 look-ups per IP address
  per hour. Each attempt costs a realtime session, so these stop a link being
  leaned on.

**Known gap:** the HR sees "Started 2 time(s), not finished yet", but not
*why* a call stopped ("not a good time" and a dropped line look the same), and
there is no reminder email to the candidate.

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
| Look-up and start | API | Two small requests, one outbound HTTPS call to mint the secret |
| The call itself | Browser and OpenAI only | Nothing on our servers |
| Upload | API, then object storage | Two files at 24 kbit/s: about 1.8 MB each for 10 minutes (15 MB cap each) |
| Scoring | Worker | One transcription of up to 10 minutes, one text model call |

Because the audio never touches our infrastructure, the number of calls
running **at the same moment** is not limited by our servers. It is limited by:

1. **OpenAI's realtime limits and spend.** Concurrent sessions and requests
   per minute depend on the organisation's usage tier. This is the first
   ceiling to raise before a large hiring drive.
2. **Transcription and text model rate limits** on the worker, which only
   delay a result: a task that is refused is retried by the queue.
3. **Upload memory on the API.** The two files are read into memory before
   they are stored. At a few MB per upload this is fine for many uploads at
   once; at very high volume the fix is a signed URL straight to storage.
4. **Worker throughput.** One worker process per container, running several
   tasks at once. Scoring tasks are independent, so adding containers raises
   throughput roughly in proportion.

Nothing here has been load-tested yet. A realistic test needs the deployed
environment and a realtime quota to spend (D7).

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `INTERVIEW_LINK_DAYS` | 10 | How long a link works if nobody completes it |
| `INTERVIEW_MAX_SECONDS` | 600 | Length of one attempt; the page counts it down |
| `OPENAI_REALTIME_MODEL` | `gpt-realtime-2.1-mini` | The voice model the browser talks to |
| `OPENAI_REALTIME_VOICE` | `marin` | Maya's voice |
| `OPENAI_TRANSCRIPTION_MODEL` | `whisper-1` | Transcribes the candidate's track for scoring |
