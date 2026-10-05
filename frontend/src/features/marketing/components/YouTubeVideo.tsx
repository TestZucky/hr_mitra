import { Play } from 'lucide-react';
import { useState } from 'react';
import { cn } from '@/lib/cn';
import { playerOf, thumbnailOf, type Video } from '../videos';

/**
 * A YouTube video that costs the page nothing until it is played: YouTube's
 * still and a play button, swapped for the real player on a click. Loading
 * the player up front would add YouTube's scripts to every visit, and its
 * cookies, whether anybody watched or not.
 */
export function YouTubeVideo({ video, className }: { video: Video; className?: string }) {
  const [playing, setPlaying] = useState(false);

  return (
    <div
      className={cn(
        'relative aspect-video overflow-hidden rounded-xl border border-line bg-ink shadow-[0_12px_40px_-12px_rgba(0,0,0,0.25)]',
        className,
      )}
    >
      {playing ? (
        <iframe
          src={`${playerOf(video)}?autoplay=1&rel=0`}
          title={video.title}
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
          allowFullScreen
          className="absolute inset-0 size-full"
        />
      ) : (
        <button
          type="button"
          onClick={() => setPlaying(true)}
          className="group absolute inset-0 cursor-pointer"
        >
          <img
            src={thumbnailOf(video)}
            alt=""
            width={1280}
            height={720}
            loading="lazy"
            decoding="async"
            className="absolute inset-0 size-full object-cover opacity-90 transition-opacity group-hover:opacity-100"
          />
          <span className="absolute inset-0 bg-gradient-to-t from-black/60 via-black/10 to-transparent" />
          <span className="absolute top-1/2 left-1/2 flex size-16 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-primary text-white shadow-lg transition-transform group-hover:scale-105">
            <Play size={26} className="translate-x-0.5" fill="currentColor" aria-hidden />
          </span>
          <span className="absolute right-4 bottom-4 left-4 text-left text-[15px] font-semibold text-white">
            Play: {video.title}
          </span>
        </button>
      )}
    </div>
  );
}
