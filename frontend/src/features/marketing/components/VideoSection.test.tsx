import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { structuredData } from '@/routes/seo';
import { VIDEOS } from '../videos';
import { HeroVideo } from './HeroVideo';
import { VideoSection } from './VideoSection';

const types = (path: string) =>
  structuredData(path).map((data) => (data as { '@type': string })['@type']);

const PUBLISHED = (Object.keys(VIDEOS) as (keyof typeof VIDEOS)[]).map(
  (key) => [key, { ...VIDEOS[key] }] as const,
);

function unpublishAll() {
  for (const video of Object.values(VIDEOS)) {
    video.youtubeId = '';
    video.uploadDate = '';
  }
}

describe('product videos', () => {
  afterEach(() => {
    for (const [key, video] of PUBLISHED) Object.assign(VIDEOS[key], video);
  });

  it('show nothing, and tell search engines nothing, until a video is published', () => {
    unpublishAll();
    const { container } = render(
      <>
        <VideoSection />
        <HeroVideo />
      </>,
    );

    expect(container).toBeEmptyDOMElement();
    expect(types('/')).not.toContain('VideoObject');
    expect(types('/ai-phone-screening')).not.toContain('VideoObject');
  });

  it('show the demo and a real AI phone screen on the front page (2026-10-06)', () => {
    render(<VideoSection />);

    expect(screen.getByRole('heading', { name: 'See HR Mitra in action' })).toBeVisible();
    expect(screen.getByRole('button', { name: /play: hr mitra product demo/i })).toBeVisible();
    expect(screen.getByRole('button', { name: /play: a real ai phone screen/i })).toBeVisible();
    expect(types('/').filter((type) => type === 'VideoObject')).toHaveLength(2);
    expect(types('/ai-phone-screening')).toContain('VideoObject');
  });

  it('load YouTube only when a video is played', async () => {
    render(<VideoSection />);

    expect(document.querySelector('iframe')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /play: a real ai phone screen/i }));

    expect(document.querySelector('iframe')?.getAttribute('src')).toBe(
      'https://www.youtube-nocookie.com/embed/rNFvHsEO5yA?autoplay=1&rel=0',
    );
  });

  it('put a how-to, once there is one, between the hero and the next section', () => {
    VIDEOS.howTo.youtubeId = 'xyz789';
    VIDEOS.howTo.uploadDate = '2026-10-10';
    render(<HeroVideo />);

    expect(screen.getByRole('button', { name: /play: how to use hr mitra/i })).toBeVisible();
  });
});
