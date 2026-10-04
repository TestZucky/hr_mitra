import { describe, expect, it } from 'vitest';
import nginxConf from '../../nginx.conf?raw';
import { paths } from './paths';
import { PUBLIC_PAGES } from './seo';

/**
 * nginx serves the app's shell only for the routes it lists, and a 404 for
 * everything else (`nginx.conf`). A route added to `paths.ts` and not there
 * works when clicked to and is a 404 on reload, in prod only.
 */
describe('nginx.conf', () => {
  const appRoutes = new RegExp(nginxConf.match(/location ~ (\^\/\S+) \{/)![1]);
  const publicPaths = PUBLIC_PAGES.map((page) => page.path);

  it.each(Object.entries(paths))('serves the app for %s', (_, path) => {
    const url = typeof path === 'function' ? path('some-id') : path;
    if (publicPaths.includes(url)) return; // a prerendered page of its own
    if (url.startsWith('/interview/')) return; // its own location block

    expect(url).toMatch(appRoutes);
  });

  it('serves a 404 rather than the app for an address that is no route', () => {
    expect('/no-such-page').not.toMatch(appRoutes);
    expect('/jobsearch').not.toMatch(appRoutes);
  });
});
