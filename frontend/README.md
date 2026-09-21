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
| `npm run lint`         | ESLint                                 |
| `npm run format`       | Prettier (also sorts Tailwind classes) |
| `npm run format:check` | Verify formatting without writing      |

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
├── lib/                  Small helpers (cn, formatters)
├── mocks/                Fixture data standing in for the backend
└── types/                Shared domain types
```

Import from `src/` with the `@/` alias, e.g. `import { Button } from '@/components/ui/Button'`.

## Conventions

- **Styling** — Tailwind utilities only. Colours, radii and fonts are tokens in
  `src/index.css`; use `bg-surface`, `text-ink-muted`, `border-line` etc. rather
  than raw hex values. Merge conditional classes with `cn()`.
- **Features** own their pages, feature-specific components (`components/`),
  context and hooks. Anything reused across features moves to `components/ui`
  or `lib`.
- **Routing** — never hard-code URLs; use the builders in `routes/paths.ts`.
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

The one build-time variable is `VITE_API_BASE_URL` — the address the browser
uses for the API, empty meaning "same origin". It is compiled into the bundle
and therefore public: never pass a credential as a build argument.

## Connecting the backend

All data currently comes from `src/mocks`, and nothing reads `VITE_API_BASE_URL`
yet — the API client that will is part of T09a. The seams to replace:

- `features/auth/AuthProvider.tsx` — `login` / `logout` and session restore
- `features/jobs/JobsProvider.tsx` — job list and `addJob`
- direct `@/mocks` imports of `candidates` and `calls` in the jobs,
  candidates and calls features
- simulated actions: CV upload (`CvUploadCard`), scheduling a call
  (`PhoneScreenPanel`), HR decision (`CandidateDetailPage`, local state only)
