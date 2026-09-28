# VerificationEmailsFailing

**Three or more verification emails have failed to send in the last half hour.**

## What it means

**Nobody new can finish signing up.** An HR who registers gets an account and a
202, and then no link — so they cannot create a job, upload a JD, upload CVs or
retry a screening, all of which answer 403 `EMAIL_NOT_VERIFIED` until the
address is confirmed.

**Nothing else reports this.** No error reaches the HR, no task fails, the API
answers 202 exactly as it does on a good day, and every HR who verified before
today carries on working normally. This alert is the only thing that says the
front door is shut.

**No account has been lost**, and nothing needs replaying by hand. The signup is
committed before the send is attempted, precisely so that a provider outage
costs a click rather than an account: once sending works again, each person can
press **Send a new code** on the confirmation screen themselves. Owners, whose
every sign-in needs an emailed code (D22), cannot sign in until it works — and
`emails_total` carries a `kind` label saying which email is failing.

## What to look at

1. **`sum by (outcome) (rate(emails_total[30m]))`** — `refused` is Resend
   answering with an HTTP error, `unreachable` is a timeout or a connection
   that never opened.
2. **The status on `auth.verification_email_failed`** in the API log. That one
   number is the whole diagnosis:
   - **429 — the daily cap.** The most likely cause by some distance. The free
     tier allows **100 emails a day**, and a launch day of more than about
     fifty signups reaches it.
   - **401** — the key has been rolled, revoked, or was deployed wrong.
   - **403 or 422** — the sender is not authorised for the domain, which
     normally means the domain has stopped verifying.
   - **5xx** — Resend's problem, not ours.
3. **The Resend dashboard**, which is also where delivery and bounces are read.
   A send this product counts as `sent` was *accepted*, not delivered.
4. **The DNS**, if the status was 403 or 422:
   ```bash
   dig +short TXT   resend._domainkey.send.hrmitra.online
   dig +short CNAME send.send.hrmitra.online
   ```

## What to do

- **429 / the cap.** Nothing restores today's allowance — it resets on its own.
  The fix is **a billing change, not a deploy**: moving to a paid plan raises
  the cap and needs no release. Until then, people who signed up today can
  click resend tomorrow and it will work; their accounts are intact.
- **401.** Replace `RESEND_API_KEY` in the prod env file on the VM and restart the api. Everyone who
  signed up meanwhile recovers through the resend banner.
- **403 or 422.** The sending domain has stopped verifying — check the records
  above against what Resend shows, then re-verify in the dashboard. A registrar
  edit or a lapsed domain is the usual cause.
- **5xx or unreachable.** Wait. Nobody is losing anything, and the retry is a
  button the affected people already have.

In every case, the recovery for a real person is the same and they can do it
themselves. If somebody has been waiting a long time, telling them to sign in
and press "Send a new code" is the whole of it.

## What not to do

- **Do not set `EMAIL_PROVIDER=log` to stop the alert.** It delivers nothing, so
  it converts "nobody can sign up and we know" into "nobody can sign up". Prod
  refuses to boot on it for exactly this reason.
- **Do not set `email_verified_at` by hand in the database.** The point of the
  flow is proof that somebody read mail at that address. Setting the column
  verifies whichever address was typed — including a stranger's, and including
  a typo — which is the one thing verification exists to prevent.
- **Do not script a bulk resend.** There is a per-account limit on
  `/auth/resend-verification`, and against a provider that is still refusing, a
  loop just fails once per account instead of once.
