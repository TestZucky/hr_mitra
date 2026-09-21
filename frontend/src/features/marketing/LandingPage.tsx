import { Comparison } from './components/Comparison';
import { FinalCta } from './components/FinalCta';
import { Hero } from './components/Hero';
import { LandingFooter } from './components/LandingFooter';
import { LandingHeader } from './components/LandingHeader';
import { Problem } from './components/Problem';

/**
 * The public front page — the one screen that is not behind `RequireAuth`.
 *
 * It sits on `bg-surface` rather than the product's `bg-canvas`: marketing
 * pages read as white, and the sections that need a tint bring their own.
 */
export function LandingPage() {
  return (
    <div className="min-h-dvh overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main>
        <Hero />
        <Comparison />
        <Problem />
        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  );
}
