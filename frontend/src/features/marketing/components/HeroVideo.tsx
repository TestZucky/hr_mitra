import { isPublished, VIDEOS } from '../videos';
import { YouTubeVideo } from './YouTubeVideo';

/**
 * The product demo, on the seam between the hero and the dark section under
 * it: half over each (2026-10-04, the user's design; the demo since
 * 2026-10-06, so it is the first thing every visitor sees). It takes no
 * height of its own, its negative margins are half its height on either side,
 * so the sections around it make room instead (`roomForVideo`). The sizes are
 * the custom properties `LandingPage` sets, so all three agree.
 *
 * Nothing until the video is published (`videos.ts`).
 */
export function HeroVideo() {
  const video = VIDEOS.demo;
  if (!isPublished(video)) return null;

  return (
    <div className="relative z-10 -my-[var(--video-half)] px-5 md:px-8">
      <YouTubeVideo video={video} className="mx-auto w-[var(--video-width)]" />
    </div>
  );
}
