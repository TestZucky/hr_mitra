import { useEffect } from 'react';
import { paths } from '@/routes/paths';
import { publicPage } from '@/routes/seo';
import { Difference } from './components/Difference';
import { Faq } from './components/Faq';
import { FinalCta } from './components/FinalCta';
import { Hero } from './components/Hero';
import { HowItWorks } from './components/HowItWorks';
import { LandingFooter } from './components/LandingFooter';
import { LandingHeader } from './components/LandingHeader';
import { Pricing } from './components/Pricing';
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

  return (
    <div className="min-h-dvh overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main>
        <Hero />
        <Difference />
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
