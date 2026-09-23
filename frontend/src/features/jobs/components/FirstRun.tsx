import { OpeningForm } from './OpeningForm';

/**
 * The screen an account sees exactly once: no openings, nothing to list.
 *
 * **It does the first step rather than pointing at it.** What was here was a
 * centred icon, a sentence and a button to a six-field form — the pattern that
 * makes a new account's first screen the emptiest one in the product. The form
 * is here now, whole, and the opening is created without leaving this screen.
 *
 * **One box, and nothing beside it.** It is held to a column rather than run
 * to the width of the page, and carries a tinted ring, because a first run is
 * a screen with exactly one thing to do on it: an illustration of the output,
 * a list of the steps to come and a second way to start were each considered
 * and taken out. Everything they said is said by the form being filled in.
 *
 * **The JD is a document here and only a document.** The paste box is still on
 * `/jobs/new`; on the screen somebody meets first, a textarea the size of a job
 * post next to an "or" is two decisions before a single field is filled in.
 *
 * **`onCreated` rather than a navigation.** This screen *is* `/jobs` — it is
 * what the list renders when there is nothing in it — so going to `/jobs` when
 * the opening is created changes the URL to the one already on screen and
 * nothing happens. The list has to be asked again, and only it can do that.
 */
export function FirstRun({ onCreated }: { onCreated: () => void }) {
  return (
    <section className="mx-auto max-w-[980px] rounded-lg border border-primary-line/70 bg-surface p-5 shadow-[0_0_0_1px_var(--color-primary-line),0_0_0_7px_var(--color-primary-tint),0_26px_56px_-22px_rgb(23_98_74/0.55)] sm:p-8">
      <h1 className="text-[24px] leading-[1.2] font-semibold tracking-[-0.6px] text-ink sm:text-[27px]">
        Create opening
      </h1>
      <p className="mt-1.5 mb-7 text-[14px] leading-[1.6] text-ink-muted">
        Start with what the role needs. Every CV you send to it is read against that.
      </p>

      <OpeningForm flat documentOnly submitLabel="Continue" onLaunched={onCreated} />
    </section>
  );
}
