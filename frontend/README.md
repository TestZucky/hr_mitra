# HR Mitra — Frontend

React 19 + TypeScript + Vite + Tailwind CSS v4.

## Getting started

Requires Node 22+.

```bash
npm install
npm run dev        # http://localhost:5173
```

Sign-in is mocked for now: any password works.

## Scripts

| Script                 | What it does                           |
| ---------------------- | -------------------------------------- |
| `npm run dev`          | Start the dev server with HMR          |
| `npm run build`        | Type-check, then build to `dist/`      |
| `npm run preview`      | Serve the production build locally     |
| `npm run typecheck`    | Type-check only                        |
| `npm test`             | Run the tests once                     |
| `npm run test:watch`   | Re-run the tests as files change       |
| `npm run lint`         | ESLint                                 |
| `npm run format`       | Prettier (also sorts Tailwind classes) |
| `npm run format:check` | Verify formatting without writing      |

## Environments

`VITE_APP_ENV` says which environment a bundle was built for — `dev` or `prod`,
mirroring the backend's `APP_ENV`. Values live in
[`.env.development`](.env.development) (used by `npm run dev`) and
[`.env.production`](.env.production) (used by `npm run build`, so by every
built image). Both are committed: everything a `VITE_` variable holds is
compiled into the bundle and is public by definition, so a URL or a flag
belongs there and a credential never does.

**Not `import.meta.env.PROD`.** Every deployed environment is a production
_build_, dev included, so Vite's own flag is true in both and cannot tell them
apart. A build for the dev environment passes `VITE_APP_ENV=dev` as a Docker
build argument, which beats the `.env.production` entry.

It defaults to `prod`, and anything that is not exactly `dev` counts as prod —
a missing DEV badge is a puzzle, while a DEV badge on the real product is
something a user reports.

**The DEV badge** sits in `BrandMark`, so it reaches the sidebar, the mobile top
bar and the login page at once and a new surface cannot forget it. `lib/env.ts`
resolves to a build-time constant, so a production bundle does not contain the
markup at all — not hidden with CSS, absent.

| Variable            | `npm run dev` | Built image                          |
| ------------------- | ------------- | ------------------------------------ |
| `VITE_APP_ENV`      | `dev`         | `prod` unless the build overrides it |
| `VITE_API_BASE_URL` | the local API | empty — the page's own origin        |

`VITE_API_BASE_URL` has no reader yet; T09a wires the app to the real API.

[`docs/environments.md`](../docs/environments.md) is the runbook for both
environments, front and back.

## Project structure

```
src/
├── main.tsx              Entry point
├── App.tsx               Router + global providers
├── index.css             Tailwind import and design tokens (@theme)
├── routes/               Route table and URL builders (paths.ts)
├── layouts/              App shell: sidebar + page outlet
├── features/             One folder per product area
│   ├── auth/             Login page, auth provider, route guard
│   ├── jobs/             Jobs list, create opening, job detail
│   ├── candidates/       Candidate detail and its panels
│   ├── calls/            AI call list and transcript panel
│   └── settings/
├── components/ui/        Reusable, feature-agnostic primitives
├── lib/                  Small helpers (cn, formatters, env)
├── mocks/                Fixture data standing in for the backend
└── types/                Shared domain types
```

Import from `src/` with the `@/` alias, e.g. `import { Button } from '@/components/ui/Button'`.

## Tests

```bash
npm test                          # once
npm run test:watch                # while working
npm test -- src/lib/api           # one directory, one file, or -t <name>
```

Vitest with React Testing Library, in jsdom. Tests sit **beside the module they
cover** — `client.ts` and `client.test.ts` — so the two move together and a
module without one is visible in the directory listing.

- `describe`, `it` and `expect` are **imported**, not global. One line per file,
  and neither ESLint nor TypeScript needs to be told about names that exist only
  while tests run.
- What is worth a test here is logic with a decision in it: parsing what the API
  sent, choosing which message a failure shows, an ownership or permission rule.
  "Renders without crashing" is the framework's problem and catches nothing.
- A component test **queries the way a person finds things** — by label, by role,
  by text — so it keeps working through a restyle and fails when the thing
  stops being reachable.
- **These do not replace driving the real thing.** Whether the app works against
  a real API is proved in a browser against the running stack; these cover the
  parts that should not need one.

## Conventions

- **Styling** — Tailwind utilities only. Colours, radii and fonts are tokens in
  `src/index.css`; use `bg-surface`, `text-ink-muted`, `border-line` etc. rather
  than raw hex values. Merge conditional classes with `cn()`.
- **Features** own their pages, feature-specific components (`components/`),
  context and hooks. Anything reused across features moves to `components/ui`
  or `lib`.
- **Routing** — never hard-code URLs; use the builders in `routes/paths.ts`.
  `/` is the public landing page (`features/marketing`); it, `/login` and
  `/signup` are the screens outside `RequireAuth`.
- **Links vs buttons** — navigation is a `<Link>` (style it with
  `buttonStyles()` when it should look like a button); actions are `<Button>`.
- **Responsive** — every screen must work from 360px up. `lg` (1024px) is the
  desktop design: below it the sidebar becomes a drawer and side panels open as
  sheets (`Dialog`, `useIsDesktop`). Give each `<TableCell>` a `label` so rows
  can stack into cards below `md`. Use the `touch:` variant (coarse pointer or
  below `lg`) to grow hit areas to 44px instead of changing desktop sizes.

## Container

`Dockerfile` builds the bundle with Node and serves it with nginx as a non-root
user; `nginx.conf` holds the server block (client-side routes fall back to
`index.html`, hashed assets under `assets/` are cached for a year, `index.html`
never is). It listens on `$PORT`, default 8080. `make up` runs it as the `web`
service; `docker build -t hr-mitra-frontend frontend` builds it on its own.

Two build-time arguments: `VITE_API_BASE_URL` — the address the browser uses
for the API, empty meaning "same origin" — and `VITE_APP_ENV`, which defaults
to `prod` and which a dev build overrides (compose does, for the `web`
service). Both are compiled into the bundle and therefore public: never pass a
credential as a build argument.

## Connecting the backend

All data currently comes from `src/mocks`, and nothing reads `VITE_API_BASE_URL`
yet — the API client that will is part of T09a. The seams to replace:

- `features/auth/AuthProvider.tsx` — `login` / `logout` and session restore
- `features/jobs/JobsProvider.tsx` — job list and `addJob`
- direct `@/mocks` imports of `candidates` and `calls` in the jobs,
  candidates and calls features
- simulated actions: CV upload (`CvUploadCard`), scheduling a call
  (`PhoneScreenPanel`), HR decision (`CandidateDetailPage`, local state only)
