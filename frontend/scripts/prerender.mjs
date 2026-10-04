// Renders the public pages to HTML at build time, the last step of
// `npm run build`, so a search engine or a link preview reads the whole page
// without running any JavaScript. The browser then hydrates it (`main.tsx`).
//
// Reads the client build in dist/ and the server build of
// `src/entry-server.tsx` in dist-ssr/, and writes:
//
//   dist/index.html            the front page
//   dist/<page>.html           each other public page, e.g. privacy.html
//   dist/guides/<slug>.html    each guide, beside dist/guides.html
//   dist/404.html              what nginx answers an unknown address with
//   dist/app.html              the empty shell every app route is served
//
// nginx.conf decides which of these a request gets. A missing marker in the
// template fails the build: a page that quietly shipped without its content
// or its tags is exactly what this script exists to prevent.
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const dist = fileURLToPath(new URL('../dist/', import.meta.url));
const ssrDir = fileURLToPath(new URL('../dist-ssr/', import.meta.url));

const { render, PUBLIC_PAGES } = await import(`${ssrDir}entry-server.js`);
const template = await readFile(`${dist}index.html`, 'utf8');

const ROOT = '<div id="root"></div>';

// Cloudflare Web Analytics, on these pages only and only when the build is
// given a token (prod, compose.prod.yaml): visits to the public pages are
// counted, and nothing else. Never in app.html, which also serves a
// candidate's /interview/<token> link, whose token is a credential, and
// `spa: false` so moving into the app from here reports nothing either.
// Cookieless, so no consent banner (privacy policy, "Who else handles it").
const analyticsToken = process.env.CF_ANALYTICS_TOKEN ?? '';
const ANALYTICS = analyticsToken
  ? `<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='${JSON.stringify({ token: analyticsToken, spa: false })}'></script>`
  : '';
// The shell's own title and description, replaced by each page's.
const SHELL_HEAD = [/<title>[^<]*<\/title>/, /<meta\s+name="description"\s+content="[^"]*"\s*\/>/];

function page(url) {
  const { html, head } = render(url);
  let out = template;
  for (const pattern of SHELL_HEAD) {
    if (!pattern.test(out)) throw new Error(`index.html has no ${pattern}`);
    out = out.replace(pattern, '');
  }
  if (!out.includes(ROOT)) throw new Error(`index.html has no ${ROOT}`);
  if (!html) throw new Error(`${url} rendered nothing`);
  return out
    .replace('</head>', () => `  ${head}\n  </head>`)
    .replace(ROOT, () => `<div id="root">${html}</div>`)
    .replace('</body>', () => `  ${ANALYTICS}\n  </body>`);
}

// Before index.html is overwritten by the front page below.
await writeFile(`${dist}app.html`, template);

for (const { path } of PUBLIC_PAGES) {
  const file = path === '/' ? 'index.html' : `${path.slice(1)}.html`;
  // A guide is /guides/<slug>, so guides/<slug>.html beside guides.html.
  await mkdir(dirname(`${dist}${file}`), { recursive: true });
  await writeFile(`${dist}${file}`, page(path));
  console.log(`prerendered ${path} -> dist/${file}`);
}
await writeFile(`${dist}404.html`, page('/404'));
console.log('prerendered 404 -> dist/404.html');

await rm(ssrDir, { recursive: true, force: true });
