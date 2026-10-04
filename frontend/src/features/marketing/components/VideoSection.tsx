import { cn } from '@/lib/cn';
import { isPublished, VIDEOS } from '../videos';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';
import { YouTubeVideo } from './YouTubeVideo';

/**
 * A real AI phone screen on the front page, so a buyer can see exactly what
 * their candidates will go through. Nothing until it is published
 * (`videos.ts`). The how-to video is at the top of the page (`HeroVideo`).
 */
export function VideoSection() {
  const videos = [VIDEOS.interview].filter(isPublished);
  if (videos.length === 0) return null;

  return (
    <section
      id="videos"
      className="scroll-mt-15 border-t border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            title="Watch a real AI phone screen"
            lead="See exactly what your candidates go through, and what you get back."
            center
            className="mb-10 md:mb-12"
          />
        </Reveal>
        <div
          className={cn(
            'grid gap-10',
            videos.length === 2 ? 'md:grid-cols-2' : 'mx-auto max-w-[860px]',
          )}
        >
          {videos.map((video) => (
            <Reveal key={video.youtubeId}>
              <YouTubeVideo video={video} />
              <h3 className="mt-4 text-[17px] font-semibold text-ink-strong">{video.title}</h3>
              <p className="mt-1.5 text-[15px] leading-[1.6] text-ink-muted">{video.description}</p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
