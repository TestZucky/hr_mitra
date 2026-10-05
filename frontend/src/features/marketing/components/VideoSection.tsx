import { isPublished, VIDEOS } from '../videos';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';
import { YouTubeVideo } from './YouTubeVideo';

/**
 * A real AI phone screen on the front page, so a buyer can see exactly what
 * their candidates will go through (2026-10-06): the words on one side, the
 * video on the other, and stacked on a phone with the words first. The
 * product demo is at the top of the page (`HeroVideo`). Nothing until the
 * video is published (`videos.ts`).
 */
export function VideoSection() {
  const video = VIDEOS.interview;
  if (!isPublished(video)) return null;

  return (
    <section id="videos" className="scroll-mt-15 px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto grid max-w-[1100px] items-center gap-8 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:gap-12">
        <Reveal>
          <SectionHeading
            label="For your candidates"
            title="Watch a real AI phone screen"
            lead="The candidate joins from a link in the browser, with no app to install. You get the score, a summary and every answer."
          />
        </Reveal>
        <Reveal>
          <YouTubeVideo video={video} />
        </Reveal>
      </div>
    </section>
  );
}
