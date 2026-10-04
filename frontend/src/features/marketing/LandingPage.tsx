import { useEffect } from 'react';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { publicPage } from '@/routes/seo';
import { Difference } from './components/Difference';
import { Faq } from './components/Faq';
import { FinalCta } from './components/FinalCta';
import { Hero } from './components/Hero';
import { HeroVideo } from './components/HeroVideo';
import { HowItWorks } from './components/HowItWorks';
import { LandingFooter } from './components/LandingFooter';
import { LandingHeader } from './components/LandingHeader';
import { Pricing } from './components/Pricing';
import { isPublished, VIDEOS } from './videos';
import { ProductTour } from './components/ProductTour';
import { VideoSection } from './components/VideoSection';

/**
 * The public front page, the one screen that is not behind `RequireAuth`.
 *
 * It sits on `bg-surface` rather than the product's `bg-canvas`: marketing
 * pages read as white, and the sections that need a tint bring their own.
 */
export function LandingPage() {
  // Set here too, not only in the built HTML: coming back from another page
  // in the app would otherwise leave that page's title on the tab.
  useEffect(() => {
    document.title = publicPage(paths.landing)!.title;
  }, []);

  // The how-to video between the hero and the next section (`HeroVideo`).
  const video = isPublished(VIDEOS.howTo);

  return (
    <div
      className={cn(
        'min-h-dvh overflow-x-hidden bg-surface text-ink-strong',
        // The how-to video's width and half its height, shared by the video
        // and the two sections it sits across.
        video &&
          '[--video-half:calc(var(--video-width)*9/32)] [--video-width:min(880px,calc(100vw-2.5rem))] md:[--video-width:min(880px,calc(100vw-4rem))]',
      )}
    >
      <LandingHeader />
      <main>
        <Hero roomForVideo={video} />
        <HeroVideo />
        <Difference roomForVideo={video} />
        <HowItWorks />
        <ProductTour />
        <VideoSection />
        <Pricing />
        <Faq />
        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  );
}
