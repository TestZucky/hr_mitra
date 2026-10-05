/**
 * The product's videos, hosted on YouTube (2026-10-04). **Paste a video's id
 * and its upload date here to publish it**: a video with either missing is
 * not shown anywhere and adds nothing to the structured data, so the sections
 * stay hidden until the videos exist.
 *
 * The id is the part after `v=` in `https://www.youtube.com/watch?v=...`.
 * The upload date is the day it went up on YouTube, as YYYY-MM-DD: Google
 * needs it for a video to show in its video results.
 *
 * Only ever a recording of someone who agreed to be filmed for this, never a
 * real candidate's interview: their consent covered the hiring team, not us.
 */
export interface Video {
  youtubeId: string;
  uploadDate: string;
  title: string;
  description: string;
}

export const VIDEOS = {
  demo: {
    youtubeId: 'c9zgYc4Tlgo',
    uploadDate: '2026-10-05',
    title: 'HR Mitra product demo',
    description:
      'The whole product in one walk-through: create an opening, upload CVs, see every requirement checked with its reason, and review the AI phone screens of the candidates who pass.',
  },
  interview: {
    youtubeId: 'rNFvHsEO5yA',
    uploadDate: '2026-10-05',
    title: 'A real AI phone screen with HR Mitra',
    description:
      'Watch a candidate take an HR Mitra AI phone screen in the browser, then see the score, the summary and the answers the HR team gets.',
  },
  howTo: {
    youtubeId: '',
    uploadDate: '',
    title: 'How to use HR Mitra in 2 minutes',
    description:
      'Create an opening, upload CVs, review the ranked shortlist with its reasons, and see the AI phone screens of the candidates who pass.',
  },
} satisfies Record<string, Video>;

export function isPublished(video: Video): boolean {
  return Boolean(video.youtubeId && video.uploadDate);
}

/** YouTube's own still for a video, 480 by 360, which every video has. */
export function thumbnailOf(video: Video): string {
  return `https://i.ytimg.com/vi/${video.youtubeId}/hqdefault.jpg`;
}

/** The player, from YouTube's privacy-enhanced domain: no YouTube cookies
 * until the visitor actually plays the video. */
export function playerOf(video: Video): string {
  return `https://www.youtube-nocookie.com/embed/${video.youtubeId}`;
}
