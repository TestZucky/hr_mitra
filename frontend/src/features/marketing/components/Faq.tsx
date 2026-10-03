import { ChevronDown } from 'lucide-react';
import { useId, useState } from 'react';
import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';
import { cn } from '@/lib/cn';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

/**
 * The questions every HR user asks before signing up, each answer hidden until
 * asked for. The facts are the product's own: the call length and link life
 * are `interview_max_seconds` and `interview_link_days`, the 180 days is the
 * privacy policy's retention, and the plan numbers come from the price list.
 */
const FAQS = [
  {
    question: 'How does the AI phone screen work?',
    answer:
      'When a candidate clears your bar, we email them a link. They open it in a browser on their phone or laptop and talk to our AI interviewer for up to 10 minutes. It asks four technical questions written from your job description and their CV, follows up on their answers, and checks practical details like work mode. The call is recorded and transcribed, and you get a score with the reasons behind it.',
  },
  {
    question: 'How does HR Mitra decide who fits?',
    answer:
      'Every CV is read in full and scored against your opening. Candidates at or above your bar pass, the ones just below it come to you to review, and the rest are rejected. Each decision shows its reasons with quotes from the CV, so you can check it in seconds.',
  },
  {
    question: 'Does the AI make the hiring decision?',
    answer:
      'No. The AI recommends, you decide. You can override any result, including an AI reject, and nobody is hired or turned away without you.',
  },
  {
    question: 'What does a candidate need for the call?',
    answer:
      'Just a browser with a microphone and camera. There is no app to install and no number to dial. The link stays open for 10 days, so they can take the call when it suits them.',
  },
  {
    question: 'What does it cost?',
    answer: `Starting is free: ${FREE_PLAN.cvs} CVs, ${FREE_PLAN.openings} openings and ${FREE_PLAN.calls} AI phone screens, no credit card. After that, Pay As You Scan (coming soon) charges ₹${CV_PRICE_RUPEES} a CV, and credits you buy never expire.`,
  },
  {
    question: 'Is candidate data safe?',
    answer:
      'Candidate data is deleted automatically 180 days after upload: the CV, the details read from it, and any interview recording and photos. We never sell data, and OpenAI, which runs our AI, does not train on data sent through its API. The full details are in our privacy policy.',
  },
];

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

export function Faq() {
  return (
    <section
      id="faq"
      className="scroll-mt-15 border-t border-line-soft px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[760px]">
        <Reveal>
          <SectionHeading
            label="FAQ"
            title="Questions HR teams ask us"
            lead="The short answers. Anything else, write to us from the contact page."
            center
            className="mb-10 md:mb-12"
          />
        </Reveal>
        <Reveal delay={80}>
          <div className="rounded-2xl border border-line bg-surface shadow-[0_1px_12px_rgba(0,0,0,0.04)]">
            {FAQS.map((faq) => (
              <FaqItem key={faq.question} {...faq} />
            ))}
          </div>
        </Reveal>
      </div>
    </section>
  );
}
