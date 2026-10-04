import { ChevronDown } from 'lucide-react';
import { useId, useState } from 'react';
import { FAQS } from '@/features/marketing/faqs';
import { cn } from '@/lib/cn';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

function FaqItem({ question, answer }: { question: string; answer: string }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="border-b border-line last:border-b-0">
      <h3>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((value) => !value)}
          className="flex w-full cursor-pointer items-center justify-between gap-4 px-5 py-5 text-left text-[16px] font-semibold text-ink-strong transition-colors hover:text-primary md:px-6"
        >
          {question}
          <span
            className={cn(
              'flex size-7 shrink-0 items-center justify-center rounded-full bg-surface-muted text-ink-muted transition-[transform,background-color,color] duration-300',
              open && 'rotate-180 bg-primary text-white',
            )}
          >
            <ChevronDown size={16} strokeWidth={2.2} aria-hidden />
          </span>
        </button>
      </h3>
      {/* A grid row from 0fr to 1fr animates to the answer's own height,
          which a plain height transition cannot do without measuring it. */}
      <div
        id={panelId}
        role="region"
        aria-hidden={!open}
        className={cn(
          'grid transition-[grid-template-rows] duration-300 ease-reveal motion-reduce:transition-none',
          open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]',
        )}
      >
        <div className="overflow-hidden" inert={!open}>
          <p className="px-5 pb-5 text-[15px] leading-[1.65] text-ink-muted md:px-6 md:pr-16">
            {answer}
          </p>
        </div>
      </div>
    </div>
  );
}

interface FaqProps {
  /** The front page's questions unless a page brings its own. */
  items?: { question: string; answer: string }[];
  title?: string;
}

export function Faq({ items = FAQS, title = 'Questions HR teams ask us' }: FaqProps) {
  return (
    <section
      id="faq"
      className="scroll-mt-15 border-t border-line-soft px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[760px]">
        <Reveal>
          <SectionHeading
            label="FAQ"
            title={title}
            lead="The short answers. Anything else, write to us from the contact page."
            center
            className="mb-10 md:mb-12"
          />
        </Reveal>
        <Reveal delay={80}>
          <div className="rounded-2xl border border-line bg-surface shadow-[0_1px_12px_rgba(0,0,0,0.04)]">
            {items.map((faq) => (
              <FaqItem key={faq.question} {...faq} />
            ))}
          </div>
        </Reveal>
      </div>
    </section>
  );
}
