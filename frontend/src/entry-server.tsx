/* eslint-disable react-refresh/only-export-components -- built for the server and run once by the build, never hot-reloaded */
import { StrictMode } from 'react';
import { renderToString } from 'react-dom/server';
import { StaticRouter } from 'react-router';
import { AppErrorBoundary } from '@/components/AppErrorBoundary';
import { AuthProvider } from '@/features/auth/AuthProvider';
import { AppRoutes } from '@/routes/AppRoutes';
import {
  landingStructuredData,
  NOT_FOUND_PAGE,
  publicPage,
  SHARE_IMAGE,
  SITE_URL,
  type PageSeo,
} from '@/routes/seo';
import { paths } from '@/routes/paths';

export { PUBLIC_PAGES } from '@/routes/seo';

/**
 * The build-time entry (`scripts/prerender.mjs`): one public page rendered to
 * HTML, plus the tags its `<head>` needs, so a crawler that runs no JavaScript
 * still reads the whole page. The browser then hydrates it with `main.tsx`.
 *
 * The same tree as `App.tsx` with the router swapped for one that is told the
 * address instead of reading it from a window there is none of. The session
 * check in `AuthProvider` runs in an effect, so here every page renders signed
 * out, which is also how the browser's first render sees it.
 */
export function render(url: string): { html: string; head: string } {
  const html = renderToString(
    <StrictMode>
      <AppErrorBoundary>
        <StaticRouter location={url}>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </StaticRouter>
      </AppErrorBoundary>
    </StrictMode>,
  );

  const page = publicPage(url);
  return { html, head: page ? headTags(page) : notFoundHeadTags() };
}

function headTags(page: PageSeo): string {
  const url = `${SITE_URL}${page.path === paths.landing ? '/' : page.path}`;
  const tags = [
    `<title>${escape(page.title)}</title>`,
    `<meta name="description" content="${escape(page.description)}" />`,
    `<link rel="canonical" href="${url}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="HR Mitra" />`,
    `<meta property="og:title" content="${escape(page.title)}" />`,
    `<meta property="og:description" content="${escape(page.description)}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${SHARE_IMAGE}" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta property="og:locale" content="en_IN" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${escape(page.title)}" />`,
    `<meta name="twitter:description" content="${escape(page.description)}" />`,
    `<meta name="twitter:image" content="${SHARE_IMAGE}" />`,
  ];
  // Data, not a script: a browser never runs `application/ld+json`, so the
  // `script-src 'self'` policy in nginx.conf neither blocks nor needs it.
  // `<` is escaped so no string in it can close the tag early.
  if (page.path === paths.landing) {
    for (const data of landingStructuredData()) {
      const json = JSON.stringify(data).replace(/</g, '\\u003c');
      tags.push(`<script type="application/ld+json">${json}</script>`);
    }
  }
  return tags.join('\n    ');
}

function notFoundHeadTags(): string {
  return [
    `<title>${escape(NOT_FOUND_PAGE.title)}</title>`,
    `<meta name="description" content="${escape(NOT_FOUND_PAGE.description)}" />`,
    `<meta name="robots" content="noindex" />`,
  ].join('\n    ');
}

function escape(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
