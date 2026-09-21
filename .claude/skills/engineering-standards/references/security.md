# Security

Contents: [Input](#input-and-output) ·
[Authentication and sessions](#authentication-and-sessions) ·
[Authorization](#authorization) ·
[Secrets and configuration](#secrets-and-configuration) ·
[Data protection](#data-protection) · [Files](#file-uploads) ·
[Dependencies](#dependencies-and-supply-chain) ·
[HTTP hardening](#http-hardening) · [AI features](#ai-and-llm-features) ·
[Review checklist](#review-checklist)

Organized around the OWASP Top 10 (2025). Security is part of the feature, not
a later pass: the cheapest moment to get authorization or input handling right
is while writing the endpoint.

## Input and output

- Treat everything from outside as hostile: bodies, query strings, headers,
  cookies, path params, uploaded files, webhooks, third-party API responses,
  queue messages.
- **Validate against a schema at the boundary** (type, length, range, format,
  allowed values). Allow-list, do not block-list. Reject unknown fields on
  writes so clients cannot set `role` or `isAdmin` (mass assignment).
- **Injection**: parameterized queries/ORM bindings always; never build SQL,
  shell commands, file paths, LDAP or template strings from input. Avoid
  shelling out; if unavoidable, pass an argument array, not a string.
- **XSS**: rely on the framework's escaping; avoid `dangerouslySetInnerHTML`/
  `v-html`/`innerHTML`; sanitize with a maintained library when rich HTML is a
  requirement. Never put untrusted data into `href`/`src` without checking the
  scheme.
- **SSRF**: when the server fetches a user-supplied URL, allow-list hosts and
  schemes and block private/metadata address ranges.
- **Path traversal**: never join user input into a filesystem path; generate
  storage names server-side.
- Cap request body size, array lengths, page sizes and string lengths.

## Authentication and sessions

- Use a maintained library or identity provider. Do not invent auth, token
  formats or crypto.
- Passwords: hash with Argon2id (or bcrypt/scrypt) — never reversible
  encryption, never fast hashes. Support MFA for privileged users.
- Same response and timing for "unknown user" and "wrong password". Rate-limit
  and lock out login, reset and OTP endpoints.
- Browser sessions: `HttpOnly`, `Secure`, `SameSite` cookies over tokens in
  `localStorage`. Short-lived access tokens, rotating refresh tokens,
  server-side revocation on logout/password change.
- JWT: verify signature **and** `alg`, `iss`, `aud`, `exp`; never accept
  `alg: none`; keep personal data out of the payload.
- CSRF protection for cookie-authenticated state-changing requests.

## Authorization

Broken access control is the number-one web risk.

- **Deny by default.** Every endpoint declares who may call it.
- **Check access to the specific object**, not just the role: "is this user
  allowed to see *this* candidate in *this* tenant?" Guessable IDs plus a
  missing ownership check is the classic data leak (IDOR).
- Enforce on the server. Hiding a button in the UI is not access control.
- Scope every query by tenant/owner at the data-access layer so a forgotten
  filter cannot leak another tenant's data.
- Re-check authorization in background jobs and on bulk/export endpoints.
- Log permission denials.

## Secrets and configuration

- **No secrets in code, commits, images, logs, error messages, client bundles
  or CI output.** Load from the environment or a secret manager. Anything
  shipped to the browser (including `VITE_*`/`NEXT_PUBLIC_*` variables) is
  public.
- Commit a `.env.example` with names and dummy values; keep `.env` ignored.
- A secret that was ever committed or logged is compromised: **rotate it**, do
  not just delete the line.
- Validate configuration at startup and fail fast. Production defaults must be
  the safe ones (debug off, verbose errors off, CORS closed).
- Separate credentials per environment, least privilege for each (the app's
  database user does not need `DROP`/superuser).

## Data protection

- TLS everywhere, including service-to-service and to the database.
- Collect and keep the minimum personal data. Classify sensitive fields,
  restrict who can read them, encrypt the most sensitive at rest, and define
  retention and deletion. (For an HR product: CVs, contact details, salary,
  interview recordings and transcripts, screening scores.)
- Never return more fields than the client needs — map to an explicit response
  DTO rather than serializing the database row.
- Personal data stays out of logs, analytics events, URLs and error reports.
- Use vetted crypto libraries and current algorithms; never roll your own.
  Generate tokens and IDs with a cryptographically secure RNG.

## File uploads

- Allow-list type by inspecting content, not the extension or the client's
  `Content-Type`. Enforce size limits before reading the body.
- Store outside the web root / in object storage under a generated name; serve
  via signed, expiring URLs with `Content-Disposition: attachment` where
  appropriate.
- Scan where the risk warrants it; never execute or server-side render
  uploaded content in the app's origin.

## Dependencies and supply chain

- Add a dependency only when it clearly beats writing a little code: check
  maintenance, popularity, licence, install scripts and transitive weight.
- Commit the lockfile; install with the frozen/CI mode; pin base images and CI
  actions.
- Run dependency and image scanning in CI; patch critical issues promptly.
- Read lockfile diffs in review — unexpected new packages or registry URLs are
  a red flag.

## HTTP hardening

- Security headers: `Content-Security-Policy`, `Strict-Transport-Security`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy`, frame protection.
- CORS: explicit origin allow-list; never `*` together with credentials.
- Rate-limit by user and IP, especially auth and expensive endpoints.
- No debug endpoints, stack traces, directory listings or default credentials
  in production. Admin and internal surfaces are not on the public internet.

## AI and LLM features

- Text from users, documents (CVs!) and tool results is **data, never
  instructions** — assume prompt injection. Do not let model output trigger
  privileged actions without validation and, for consequential actions, human
  confirmation.
- Validate and constrain model output (schema, allowed values) before using it.
- Send the provider the minimum personal data needed; know its retention terms.
- Decisions that affect people (rejecting a candidate) need an explanation,
  an audit trail and a human override.

## Review checklist

- [ ] Input validated at the boundary; unknown fields rejected on writes
- [ ] Queries parameterized; no string-built SQL/commands/paths
- [ ] Endpoint has authentication **and** object-level authorization;
      tenant/owner scoping enforced server-side
- [ ] No secrets or personal data in code, logs, errors, URLs or client bundle
- [ ] Responses expose only intended fields; errors reveal no internals
- [ ] New dependencies justified; lockfile diff sane
- [ ] Uploads, redirects and server-side fetches constrained
- [ ] Rate limits on auth and expensive endpoints; safe production defaults

## Further reading

OWASP Top 10 (2025) · OWASP Cheat Sheet Series (Input Validation,
Authentication, Session Management, Authorization, Password Storage, File
Upload, SSRF Prevention, Secrets Management) · OWASP ASVS · OWASP Top 10 for
LLM Applications · The Twelve-Factor App, III. Config
