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

    subgraph apis["API: any number of instances, none holding state"]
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
  account or a session; at worst they would ask for a new code.
- **PostgreSQL holds what must last**: the account, whether its address is
  confirmed, the sessions, and the audit trail of every step below.

## Signing up

**No account exists until the code comes back** (D4, revised 2026-09-27). The
code proves who reads the address, so the password is sent with the code, and
only that person ever sets it. Before this, the account was made at signup
with whatever password the form held, so somebody could sign up with an
address that was not theirs, and its real owner confirming the address handed
the account to them.

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant R as Redis
    participant DB as PostgreSQL
    participant M as Resend / log

    HR->>API: POST /auth/register (name, email, password, country)
    API->>R: rate limit for this caller
    API->>DB: does the address have a confirmed account?
    alt no account yet
        API->>R: store the code, hashed, 30 minutes, and remember the signup for a day
        API-->>HR: 202
        API->>M: send the code (after the response)
    else already has an account
        API->>DB: record the attempt against that account
        API-->>HR: 202, the same answer as above
        API->>M: "you already have an account" (after the response)
    end
    M-->>HR: "Your confirmation code is 042917"
    HR->>API: POST /auth/verify (email, code, password, name, company, country)
    API->>R: rate limit, then check and delete the code
    API->>DB: create the account with this password, confirmed
    API-->>HR: 204
    HR->>API: POST /auth/login, straight in with the same password
```

- **Nothing is stored at signup.** The form's fields are checked there, so a
  weak password is caught before the code step, and sent again with the code.
- **Emails go after the response**, so how long a request takes cannot say
  which kind of email was sent. The cost: a failed send is not shown to the
  person. It is logged, counted (`emails_total`) and paged on, and "Send a new
  code" is on their screen.
- **"Send a new code"** (`POST /auth/resend-verification`) replaces the old
  code. It answers 202 for every address, and sends only to a signup waiting
  on its code, or to an old account that was never confirmed.
- **Per-address limit**: one address is sent at most five codes or notices an
  hour, whoever asks. Past it, the answer is still 202 and nothing is sent.
- **Accounts made before this change and never confirmed** go to whoever
  confirms them: the password sent with the code replaces the one they were
  made with.

## Forgot password, and changing it

```mermaid
sequenceDiagram
    actor HR
    participant API as api
    participant R as Redis
    participant DB as PostgreSQL
    participant M as Resend / log

    HR->>API: POST /auth/password-reset (email)
    API->>R: rate limit for this caller
    API->>DB: does the address have an account?
    API->>R: if so, store a reset code, hashed, 15 minutes
    API-->>HR: 202, or 404 NO_ACCOUNT for an address nobody has
    API->>M: send the code (after the response)
    HR->>API: POST /auth/password-reset/confirm (email, code, new password)
    API->>R: rate limit, then check and delete the code
    API->>R: lift this address's lock on the account
    API->>DB: new password, address confirmed, every session ended
    API-->>HR: 204
    API->>M: "your password was changed" (after the response)
    HR->>API: POST /auth/login with the new password
```

- **An address with no account is told so** (404 `NO_ACCOUNT`, decided
  2026-09-28), as signing in does. The code goes after the response.
- **A reset ends every session** the account had: whoever knew the old
  password may have one open. It also lifts the account's lock for the
  address it came from, so an HR who locked themselves out by mistyping can
  always get back in.
- **A lockout is per account and address.** Five wrong passwords for one
  account from one address keep that address out of it for fifteen minutes;
  the HR signing in from anywhere else is not affected, so a stranger who
  knows the address cannot keep its HR out.
- Reset codes live in their own key space: a signup code can never reset a
  password, or the other way round.
- **Changing a password** (`POST /auth/password`, signed in) needs the current
  one, so a session left open on somebody else's screen is not enough. A wrong
  one counts like a wrong sign-in (2026-10-03): against the address, **and
  against the account from it**, so five lock that address out of changing it
  for fifteen minutes (429), and each is in the audit trail as
  `auth.password_change_failed`. The same password as before is refused. Every
  other session is ended; this one stays.
- **The HR is emailed after every change and every reset** (2026-10-03), with
  the "Forgot password" page as the way back, so a password changed by
  somebody else on an open session does not go unnoticed.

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
    API-->>O: 202 {challengeId}, no cookie yet
    M-->>O: "Your sign-in code is 381204"
    O->>API: POST /auth/login/code (challengeId, code)
    API->>R: rate limit, then check and delete the code
    API->>DB: start the session, marked as through the code, record it
    API-->>O: 204 + session cookie
```

**`/admin` asks the session, not just the address.** A session is marked when
it is opened through the code (`sessions.second_factor`), and `/admin` answers
only a session so marked, so a password alone never reads across HRs, whatever
way the session came about. An owner whose session predates the mark signs in
again.

## The life of a code

```mermaid
stateDiagram-v2
    [*] --> Live: issued (hashed in Redis)
    Live --> Used: the right code: the key is deleted, once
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
| Two instances, one code | Both try to accept it | Checking, comparing, counting and deleting are one Redis script, so a code opens one session, never two |
| Guesses sent all at once | A burst of wrong codes or passwords | Each is counted as it is checked, in one Redis step, so a burst gets no more tries than the same guesses one at a time |
| Codes piling up | They expire on their own | Every key carries a TTL; there is no sweep job and nothing to clean. At well under a kilobyte a code, a hundred thousand live at once is a few tens of megabytes (an estimate) |
| Cost per request | A handful of Redis commands and one or two indexed queries | No step scans a table; the expensive one, Argon2 on the password, happens once per sign-in and is rate-limited before it runs |
| Guessing a code | 5 tries per code, and every wrong one counts against the caller's address | Six digits and five tries is a one-in-two-hundred-thousand chance; getting another code costs a password (sign-in) or a resend limited per caller and per address (signup) |
| Guessing which emails exist | Same status, same message, about the same time | An unknown address still costs the same Redis round trip as a known one |
| Redis down | Sign-in, codes and resends answer **503** | Fails closed: nothing is let in unchecked. Sessions already open keep working, because they are in PostgreSQL |
| The email provider down | Signup and resend still answer 202, the send is logged as failed; owner sign-in says 503 | The signup emails go after the response so their timing says nothing; `emails_total{outcome!="sent"}` pages (`ops/alerts.yaml`) |
| The email provider's own limits | Resend's per-second and daily caps (D15) | The per-address and per-account limits keep one caller from spending them; a pilot's volume is far below either |

**What to watch as it grows**: prod's Redis is one container on the VM, and
should move to a replicated tier (Memorystore Standard) when revenue allows,
since an outage there stops sign-ins even though it loses nothing; and the Resend plan's daily cap, which is the first hard limit
signups would meet.
