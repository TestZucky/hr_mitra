import { describe, expect, it } from 'vitest';
import sitemap from '../../public/sitemap.xml?raw';
import { PUBLIC_PAGES, SITE_URL } from './seo';

describe('sitemap.xml', () => {
  it('lists exactly the pages the build renders for search', () => {
    const listed = [...sitemap.matchAll(/<loc>(.*?)<\/loc>/g)].map((match) => match[1]);
    const pages = PUBLIC_PAGES.map((page) => `${SITE_URL}${page.path === '/' ? '/' : page.path}`);

    expect(listed.sort()).toEqual(pages.sort());
  });

  it('dates every page with the day its words last changed', () => {
    const listed = Object.fromEntries(
      [...sitemap.matchAll(/<loc>(.*?)<\/loc><lastmod>(.*?)<\/lastmod>/g)].map((match) => [
        match[1],
        match[2],
      ]),
    );
    const pages = Object.fromEntries(
      PUBLIC_PAGES.map((page) => [
        `${SITE_URL}${page.path === '/' ? '/' : page.path}`,
        page.lastmod,
      ]),
    );

    expect(listed).toEqual(pages);
  });

  it('gives every page its own title and description', () => {
    expect(new Set(PUBLIC_PAGES.map((page) => page.title)).size).toBe(PUBLIC_PAGES.length);
    expect(new Set(PUBLIC_PAGES.map((page) => page.description)).size).toBe(PUBLIC_PAGES.length);
  });
});
