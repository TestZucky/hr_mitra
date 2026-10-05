import { GUIDES, findGuide, guideModified, type Guide } from '@/features/guides/guides';
import { FAQS } from '@/features/marketing/faqs';
import { findUseCase } from '@/features/marketing/useCases';
import {
  isPublished,
  playerOf,
  thumbnailOf,
  VIDEOS,
  type Video,
} from '@/features/marketing/videos';
import { FREE_PLAN } from '@/features/plan/payAsYouScan';
import { paths } from './paths';

/**
 * Where the product lives, written out because canonical URLs, the sitemap and
 * social cards must be absolute. Every build says prod: a local build is never
 * crawled, and a canonical pointing anywhere else would tell a search engine
 * the real pages are copies.
 */
export const SITE_URL = 'https://hrmitra.online';

/** The brand's own profiles elsewhere: the footer links them, and the
 * Organization's `sameAs` tells search engines they are this site's. */
export const PROFILES = {
  linkedin: 'https://www.linkedin.com/company/hrmitra-online',
};

/** How people write the name when they search for it, so search engines
 * tie those to this site, and not to a similarly named one. */
const ALTERNATE_NAMES = ['HRMitra', 'hrmitra.online'];

/** The card a shared link shows, `public/og-image.png`, 1200 by 630. */
export const SHARE_IMAGE = `${SITE_URL}/og-image.png`;

export interface PageSeo {
  path: string;
  /** The `<title>`, which is also the headline of the search result. */
  title: string;
  /** The snippet under it. Kept under about 160 characters, past which
   * Google cuts it off. */
  description: string;
  /** ISO date the page's words last changed, the sitemap's `<lastmod>`.
   * Move it when the copy changes, and only then: search engines stop
   * trusting a date that moves without a change. */
  lastmod: string;
}

/**
 * The pages a search engine may index, and the only ones the build renders to
 * HTML (`scripts/prerender.mjs`). Everything else is the signed-in app or a
 * candidate's private link, and is kept out of search (`nginx.conf`,
 * `public/robots.txt`). A page added here belongs in `public/sitemap.xml` too.
 */
export const PUBLIC_PAGES: PageSeo[] = [
  {
    path: paths.landing,
    title: 'AI Resume Screening and Phone Screening Software · HR Mitra',
    description:
      'AI resume screening for HR teams in India. Upload 100 CVs at a time, get a ranked shortlist with reasons, and AI phone screens for the best fits. Free to start.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.aiResumeScreening,
    title: 'AI Resume Screening Software for HR Teams · HR Mitra',
    description:
      'HR Mitra reads every resume against your job description, scores each candidate with quotes from the CV, and sorts them into pass, review and reject.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.aiPhoneScreening,
    title: 'AI Phone Screening Interviews for Candidates · HR Mitra',
    description:
      'Shortlisted candidates take a 10-minute AI phone screen in their browser: technical questions from your JD and their CV, recorded, transcribed and scored.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.bulkResumeScreening,
    title: 'Bulk Resume Screening, 100 CVs at a Time · HR Mitra',
    description:
      'Screen resumes in bulk. Upload 100 CVs at once from Naukri, LinkedIn or email, and get every one read, scored and ranked against your opening in minutes.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.itHiring,
    title: 'AI Screening for IT and Software Hiring · HR Mitra',
    description:
      'Screen developer resumes against the skills your role needs, with quotes from each CV, then AI phone screen the best with technical questions from your JD.',
    lastmod: '2026-10-05',
  },
  {
    path: paths.recruitmentAgencies,
    title: 'AI Candidate Screening for Recruitment Agencies · HR Mitra',
    description:
      'For recruitment agencies and consultants: screen CVs for every client role, AI phone screen the best fits for notice period and CTC, and send shortlists faster.',
    lastmod: '2026-10-05',
  },
  {
    path: paths.guides,
    title: 'Hiring Guides for HR Teams · HR Mitra',
    description:
      'Practical, step-by-step guides for HR teams: job descriptions, screening resumes and freshers, pre-screening and phone screening questions, and time to hire.',
    lastmod: '2026-10-05',
  },
  ...GUIDES.map((guide) => ({
    path: guide.path,
    title: guide.seoTitle,
    description: guide.description,
    lastmod: guideModified(guide),
  })),
  {
    path: paths.about,
    title: 'About HR Mitra · AI Hiring Assistant for HR Teams',
    description:
      'Why we built HR Mitra: every CV read in full against the same requirements, every shortlisted candidate phone screened the same way, and every decision left with HR.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.privacy,
    title: 'Privacy Policy · HR Mitra',
    description:
      'What HR Mitra collects about HR users and candidates, why, who else handles it, and when CVs and interview recordings are deleted.',
    lastmod: '2026-10-04',
  },
  {
    path: paths.terms,
    title: 'Terms of Service · HR Mitra',
    description:
      'The agreement for using HR Mitra: your account, the candidate data you upload, fair use, plans and payment.',
    lastmod: '2026-10-02',
  },
  {
    path: paths.refunds,
    title: 'Refunds · HR Mitra',
    description:
      'HR Mitra refund policy: Pay As You Scan credits never expire and are not refunded; unreadable CVs and unused phone screens are credited back.',
    lastmod: '2026-10-02',
  },
  {
    path: paths.contact,
    title: 'Contact us · HR Mitra',
    description:
      'Questions, complaints, or something not working in HR Mitra? Write to us, and a person reads every message.',
    lastmod: '2026-09-27',
  },
];

/** The page served, with a 404, for any address that is not a page. */
export const NOT_FOUND_PAGE: Omit<PageSeo, 'lastmod'> = {
  path: '/404',
  title: 'Page not found · HR Mitra',
  description: 'There is no page at this address.',
};

export function publicPage(path: string): PageSeo | undefined {
  return PUBLIC_PAGES.find((page) => page.path === path);
}

/**
 * The structured data for a page's `<head>` (`entry-server.tsx`): the
 * product's on the front page, the page's own FAQ on a use-case page, and
 * none on the policies.
 */
export function structuredData(path: string): object[] {
  if (path === paths.landing) return landingStructuredData();
  if (path === paths.guides) return [breadcrumbs([['Guides', paths.guides]])];
  if (path === paths.about) return [breadcrumbs([['About', paths.about]])];
  const guide = findGuide(path);
  if (guide) {
    return [
      breadcrumbs([
        ['Guides', paths.guides],
        [guide.title, guide.path],
      ]),
      article(guide),
    ];
  }
  const page = findUseCase(path);
  if (!page) return [];
  const name = page.topic.charAt(0).toUpperCase() + page.topic.slice(1);
  return [
    breadcrumbs([[name, page.path]]),
    faqPage(page.faqs),
    ...[page.video]
      .filter((video) => video && isPublished(video))
      .map((video) => videoObject(video!)),
  ];
}

/** A video on the page, so it can show in Google's video results. Only for a
 * published one (`videos.ts`): an empty id is no video at all. */
function videoObject(video: Video): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'VideoObject',
    name: video.title,
    description: video.description,
    thumbnailUrl: thumbnailOf(video),
    uploadDate: video.uploadDate,
    embedUrl: playerOf(video),
  };
}

/** A guide, as Google reads an article: who wrote it, when, and its picture. */
function article(guide: Guide): object {
  const organization = { '@type': 'Organization', name: 'HR Mitra', url: SITE_URL };
  return {
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: guide.title,
    description: guide.description,
    datePublished: guide.published,
    dateModified: guideModified(guide),
    author: organization,
    publisher: { ...organization, logo: `${SITE_URL}/icon-512.png` },
    image: SHARE_IMAGE,
    mainEntityOfPage: `${SITE_URL}${guide.path}`,
  };
}

/** "HR Mitra > Guides > ..." in a search result, instead of the bare
 * address: every crumb after the home page, as [name, path]. */
function breadcrumbs(trail: [string, string][]): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [['HR Mitra', paths.landing] as [string, string], ...trail].map(
      ([name, path], index) => ({
        '@type': 'ListItem',
        position: index + 1,
        name,
        item: `${SITE_URL}${path === paths.landing ? '/' : path}`,
      }),
    ),
  };
}

/**
 * What the front page tells search engines in their own vocabulary
 * (schema.org): who makes it, what the product is and what it costs to start,
 * and the FAQ, word for word as the page shows it. Only the free offer is
 * listed: Pay As You Scan cannot be bought yet, and structured data that
 * disagrees with the page counts against it.
 */
function landingStructuredData(): object[] {
  return [
    {
      '@context': 'https://schema.org',
      '@type': 'Organization',
      name: 'HR Mitra',
      alternateName: ALTERNATE_NAMES,
      url: SITE_URL,
      sameAs: Object.values(PROFILES),
      // A square PNG: Google shows the logo in results only from a raster
      // image of at least 112px.
      logo: `${SITE_URL}/icon-512.png`,
    },
    {
      '@context': 'https://schema.org',
      '@type': 'WebSite',
      name: 'HR Mitra',
      alternateName: ALTERNATE_NAMES,
      url: SITE_URL,
    },
    {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: 'HR Mitra',
      url: SITE_URL,
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web',
      description: publicPage(paths.landing)!.description,
      offers: {
        '@type': 'Offer',
        name: 'Free',
        price: '0',
        priceCurrency: 'INR',
        description: `${FREE_PLAN.cvs} CVs screened, ${FREE_PLAN.openings} job openings and ${FREE_PLAN.calls} AI phone screens. No card required.`,
      },
    },
    faqPage(FAQS),
    ...[VIDEOS.demo, VIDEOS.interview, VIDEOS.howTo].filter(isPublished).map(videoObject),
  ];
}

/** A page's FAQ, word for word as the page shows it. */
function faqPage(faqs: { question: string; answer: string }[]): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faqs.map(({ question, answer }) => ({
      '@type': 'Question',
      name: question,
      acceptedAnswer: { '@type': 'Answer', text: answer },
    })),
  };
}
