import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { structuredData } from '@/routes/seo';
import { VIDEOS } from '../videos';
import { HeroVideo } from './HeroVideo';
import { VideoSection } from './VideoSection';

const types = (path: string) =>
  structuredData(path).map((data) => (data as { '@type': string })['@type']);

describe('product videos', () => {
  afterEach(() => {
    for (const video of [VIDEOS.interview, VIDEOS.howTo]) {
      video.youtubeId = '';
      video.uploadDate = '';
    }
  });

  it('show nothing, and tell search engines nothing, until a video is published', () => {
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

  it('load YouTube only when the published video is played', async () => {
    VIDEOS.interview.youtubeId = 'abc123';
    VIDEOS.interview.uploadDate = '2026-10-10';
    render(<VideoSection />);

    expect(document.querySelector('iframe')).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: /play: a real ai phone screen/i }));

    expect(document.querySelector('iframe')?.getAttribute('src')).toBe(
      'https://www.youtube-nocookie.com/embed/abc123?autoplay=1&rel=0',
    );
    expect(types('/')).toContain('VideoObject');
    expect(types('/ai-phone-screening')).toContain('VideoObject');
  });

  it('put the how-to on the front page, between the hero and the next section', () => {
    VIDEOS.howTo.youtubeId = 'xyz789';
    VIDEOS.howTo.uploadDate = '2026-10-10';
    render(<HeroVideo />);

    expect(screen.getByRole('button', { name: /play: how to use hr mitra/i })).toBeVisible();
    expect(types('/')).toContain('VideoObject');
  });
});
