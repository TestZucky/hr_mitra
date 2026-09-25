# Signing up and signing in

How an HR gets an account and a session, and why it keeps working as the
product grows. Two emailed codes do the proving (D4, revised 2026-09-25, and
D22): one confirms an address at signup, and one is an owner's second step on
every sign-in. Both are six digits, typed on the page the person is already on.

## The pieces

```mermaid
flowchart LR
    browser(["Browser"])

    subgraph edge["Front door"]
        web["web<br/>nginx: the app, and /api proxied"]
    end

    subgraph apis["API — any number of instances, none holding state"]
        api1["api"]
        api2["api"]
    end

    subgraph state["Where the state is"]
        pg[("PostgreSQL<br/>hr_users · sessions · audit_logs")]
        redis[("Redis<br/>codes · rate limits · lockouts")]
    end

    mail["Resend (prod)<br/>API log (dev)"]

    browser --> web --> api1 & api2
    api1 & api2 --> pg
    api1 & api2 --> redis
    api1 & api2 --> mail
    mail -.->|the code| browser
```

- **The API keeps nothing in memory between requests.** A session is a row in
  PostgreSQL, looked up from an `HttpOnly` cookie; a code is a key in Redis.
  Any instance can serve any step, which is what lets there be more than one.
- **Redis holds only what is short-lived and safe to lose**: codes (minutes),
  rate-limit counters and lockouts. If it were wiped, nobody would lose an
  account or a session — at worst they would ask for a new code.
- **PostgreSQL holds what must last**: the account, whether its address is
  confirmed, the sessions, and the audit trail of every step below.

## Signing up

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant R as Redis
    participant DB as PostgreSQL
    participant M as Resend / log

    HR->>API: POST /auth/register (name, email, password)
    API->>R: rate limit for this address
    API->>DB: create the account, unconfirmed
    API->>R: store the code, hashed, 30 minutes
    API->>M: send the code
    API-->>HR: 202 — same answer whether or not the email was already taken
    M-->>HR: "Your confirmation code is 042917"
    HR->>API: POST /auth/verify (email, code)
    API->>R: rate limit, then check and delete the code
    API->>DB: mark confirmed, record in the audit trail
    API-->>HR: 204
    HR->>API: POST /auth/login — straight in with the password just chosen
```

- **"Send a new code"** (`POST /auth/resend-verification`) replaces the old
  code rather than adding one; it is limited per account and per caller.
- An email that is already taken gets the same `202` and **no code**, so the
  form cannot be used to find out who has an account.
- A send that fails **keeps the account** — the person asks for a new code from
  the same screen.

## Signing in as an owner

Everybody else signs in with the password alone. An address on `OWNER_EMAILS`
(D19) can read across every HR, so it takes a second step, every time.

```mermaid
sequenceDiagram
    actor O as Owner
    participant API as api
    participant R as Redis
    participant DB as PostgreSQL
    participant M as Resend / log

    O->>API: POST /auth/login (email, password)
    API->>R: rate limit, lockout
    API->>DB: check the password (Argon2)
    API->>R: store the code under a random challenge id, 10 minutes
    API->>M: send the code
    API-->>O: 202 {challengeId} — no cookie yet
    M-->>O: "Your sign-in code is 381204"
    O->>API: POST /auth/login/code (challengeId, code)
    API->>R: rate limit, then check and delete the code
    API->>DB: start the session, record it
    API-->>O: 204 + session cookie
```

## The life of a code

```mermaid
stateDiagram-v2
    [*] --> Live: issued (hashed in Redis)
    Live --> Used: the right code — the key is deleted, once
    Live --> Live: a wrong code (attempts + 1)
    Live --> Burned: the 5th wrong code
    Live --> Expired: 30 min (confirm) / 10 min (sign-in)
    Live --> Replaced: a new code asked for
    Used --> [*]
    Burned --> [*]
    Expired --> [*]
    Replaced --> [*]
```

Wrong, expired, used and unknown are **one answer** in one sentence: telling
them apart would say whether an account exists.

## Why it holds at scale

| Concern | What happens | Why it is fine |
| --- | --- | --- |
| More traffic | Add API instances | Nothing is in an instance's memory; every step reads the shared Redis and PostgreSQL |
| Two instances, one code | Both try to accept it | Acceptance is Redis deleting the key; only the request whose delete removed it wins, so a code opens one session, never two |
| Codes piling up | They expire on their own | Every key carries a TTL; there is no sweep job and nothing to clean. At well under a kilobyte a code, a hundred thousand live at once is a few tens of megabytes (an estimate) |
| Cost per request | A handful of Redis commands and one or two indexed queries | No step scans a table; the expensive one — Argon2 on the password — happens once per sign-in and is rate-limited before it runs |
| Guessing a code | 5 tries per code, and every wrong one counts against the caller's address | Six digits and five tries is a one-in-two-hundred-thousand chance; getting another code costs a password (sign-in) or a rate-limited resend (signup) |
| Guessing which emails exist | Same status, same message, about the same time | An unknown address still costs the same Redis round trip as a known one |
| Redis down | Sign-in, codes and resends answer **503** | Fails closed: nothing is let in unchecked. Sessions already open keep working — they are in PostgreSQL |
| The email provider down | Signup keeps the account; resend and owner sign-in say 503 | Nobody is told a code is coming when none is; `emails_total{outcome!="sent"}` pages (`ops/alerts.yaml`) |
| The email provider's own limits | Resend's per-second and daily caps (D15) | The per-address and per-account limits keep one caller from spending them; a pilot's volume is far below either |

**What to watch as it grows**: prod's Redis should be a replicated tier
(Memorystore Standard), since an outage there stops sign-ins even though it
loses nothing; and the Resend plan's daily cap, which is the first hard limit
signups would meet.
