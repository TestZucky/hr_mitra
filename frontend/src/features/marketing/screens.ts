import candidates from '@/assets/screens/candidates.webp';
import cvScreening from '@/assets/screens/cv-screening.webp';
import overview from '@/assets/screens/overview.webp';
import phoneScreen from '@/assets/screens/phone-screen.webp';

/**
 * Screens of the product as it is, for the public pages (2026-10-04). Taken
 * from the local demo account (Northwind Analytics, the made-up candidates in
 * `testdata/`), never from anybody's real data. All the same size, 1600 by
 * 1000, cut from the top of each screen, so they line up in the slider. The local-only parts were left out of the
 * frame: the DEV badge, the dev stack's free allowance, the fake camera's test
 * photos. The phone screen is a real call the eval ran; its weaker answers
 * further down are outside the frame, not edited.
 */
export interface Screen {
  src: string;
  width: number;
  height: number;
  alt: string;
  caption: string;
}

export const SCREENS = {
  cvScreening: {
    src: cvScreening,
    width: 1600,
    height: 1000,
    alt: 'A candidate in HR Mitra: a 92% match, with the twelve requirements met and the two not met, each one checked against the CV.',
    caption:
      'Every requirement checked against the CV, met or not, with the evidence a click away.',
  },
  candidates: {
    src: candidates,
    width: 1600,
    height: 1000,
    alt: "An opening's candidates in HR Mitra, each with a match score and a PASS, REVIEW or REJECT result and the reason for it.",
    caption: 'Every candidate ranked against your bar, with the reason for each result.',
  },
  phoneScreen: {
    src: phoneScreen,
    width: 1600,
    height: 1000,
    alt: "An AI phone screen's result in HR Mitra: a score, a summary, good signs, what to check next, and each question with the candidate's answer.",
    caption:
      "The AI phone screen: a score, a summary, and every answer with what it showed. You decide what's next.",
  },
  overview: {
    src: overview,
    width: 1600,
    height: 1000,
    alt: 'The HR Mitra overview: what needs your attention today and how each open job is doing.',
    caption: 'One place for what needs you today and how every opening is doing.',
  },
} satisfies Record<string, Screen>;
