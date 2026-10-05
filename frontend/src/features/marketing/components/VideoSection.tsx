import { cn } from '@/lib/cn';
import { isPublished, VIDEOS } from '../videos';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';
import { YouTubeVideo } from './YouTubeVideo';

/**
 * The product on video (2026-10-06): the demo, and a real AI phone screen so
 * a buyer can see exactly what their candidates will go through. It replaced
 * a slideshow of screenshots, which the guides still show. Only the videos
 * that are published (`videos.ts`). A short how-to, when there is one, goes
 * at the top of the page (`HeroVideo`).
 */
export function VideoSection() {
  const videos = [VIDEOS.demo, VIDEOS.interview].filter(isPublished);
  if (videos.length === 0) return null;

  return (
    <section id="videos" className="scroll-mt-15 px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            title="See HR Mitra in action"
            lead="The whole product in one demo, and a real AI phone screen from the candidate's side."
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
