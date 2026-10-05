import { describe, expect, it } from 'vitest';
import { render } from './entry-server';

describe('render', () => {
  it('gives a public page its own title, canonical address and content', () => {
    const { html, head } = render('/privacy');

    expect(head).toContain('<title>Privacy Policy · HR Mitra</title>');
    expect(head).toContain('<link rel="canonical" href="https://hrmitra.online/privacy" />');
    expect(head).not.toContain('noindex');
    expect(html).toContain('Privacy Policy');
  });

  it('describes the product on the front page and each FAQ where it is shown', () => {
    const structured = (url: string) =>
      [...render(url).head.matchAll(/application\/ld\+json">(.*?)<\/script>/g)].map(
        (match) => JSON.parse(match[1]) as { '@type': string },
      );

    expect(structured('/').map((data) => data['@type'])).toEqual([
      'Organization',
      'WebSite',
      'SoftwareApplication',
      'FAQPage',
      // The product demo and the AI phone screen (2026-10-06).
      'VideoObject',
      'VideoObject',
    ]);
    expect(structured('/ai-phone-screening').map((data) => data['@type'])).toEqual([
      'BreadcrumbList',
      'FAQPage',
      'VideoObject',
    ]);
    expect(structured('/terms')).toEqual([]);
  });

  it('keeps the not-found page out of search', () => {
    const { html, head } = render('/no-such-page');

    expect(head).toContain('<meta name="robots" content="noindex" />');
    expect(head).not.toContain('canonical');
    expect(html).toContain('Page not found');
  });
});
