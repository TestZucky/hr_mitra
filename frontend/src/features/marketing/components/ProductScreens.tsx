import { SCREENS } from '../screens';
import { Reveal } from './Reveal';
import { ScreenFigure } from './ScreenFigure';
import { SectionHeading } from './SectionHeading';

/** The product itself, after How it works has said what it does. */
export function ProductScreens() {
  return (
    <section id="screens" className="scroll-mt-15 px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            title="See HR Mitra in action"
            lead="Real screens from the product, shown with a demo account and made-up candidates."
            center
            className="mb-10 md:mb-14"
          />
        </Reveal>
        <div className="grid gap-x-8 gap-y-12 md:grid-cols-2">
          {[SCREENS.cvScreening, SCREENS.candidates, SCREENS.phoneScreen, SCREENS.overview].map(
            (screen, index) => (
              <Reveal key={screen.src} delay={(index % 2) * 80}>
                <ScreenFigure screen={screen} />
              </Reveal>
            ),
          )}
        </div>
      </div>
    </section>
  );
}
