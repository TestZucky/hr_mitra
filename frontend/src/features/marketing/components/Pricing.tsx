import { Check } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

interface Plan {
  name: string;
  price: string;
  per?: string;
  note: string;
  /** How much of the product the plan includes: the lines that differ between
   * the cards, shown first. */
  allowance: string[];
  action: string;
  /** Whether somebody can actually start on this plan today. **Nothing bills
   * yet**, the free allowance is the whole product (D10, T33), so the paid
   * plan's button says so and does nothing, rather than sending somebody to a
   * signup that quietly puts them on the free plan under another name. */
  available: boolean;
  featured?: boolean;
}

/**
 * Every plan is the same product. How much of it is what separates them, in
 * `allowance`; everything else is this one list, so a capability added here
 * cannot quietly end up on one card and not another.
 *
 * The free numbers are the server's (`FREE_CV_ALLOWANCE`, `FREE_JOB_ALLOWANCE`,
 * `FREE_INTERVIEW_ALLOWANCE`), copied here because this page is public and
 * asks the API nothing. The two paid plans were set on 2026-09-28 and are not
 * billed yet (T33): **Weekly** and the **1-Day Boost** both have limits rather
 * than "unlimited", because an AI phone screen costs about ₹12 and an
 * unlimited plan could cost more than it earns. Pay As You Go is set aside
 * for now.
 */
const CAPABILITIES = [
  'Bulk CV upload, 100 at a time',
  'PASS / REVIEW / REJECT shortlist ranking',
  'Candidate pipeline tracking',
  'Email support',
];

const COMING_SOON = 'Coming soon';

const PLANS: Plan[] = [
  {
    name: 'Free',
    price: '₹0',
    note: 'To try it on real openings. No card required.',
    allowance: ['50 CVs screened', '5 job openings', '5 AI phone screens'],
    action: 'Start Free',
    available: true,
  },
  {
    name: 'Weekly',
    price: '₹299',
    per: '/week',
    note: 'For steady hiring. Valid for 7 days. Coming soon.',
    allowance: ['500 CVs screened', '10 job openings', '50 AI phone screens'],
    action: COMING_SOON,
    available: false,
    featured: true,
  },
  {
    name: '1-Day Boost',
    price: '₹150',
    per: '/day',
    note: 'For a busy day. Valid 24 hours. Coming soon.',
    allowance: ['150 CVs screened', '10 job openings', '20 AI phone screens'],
    action: COMING_SOON,
    available: false,
  },
];

function PlanCard({ plan }: { plan: Plan }) {
  const dark = plan.featured;

  return (
    <article
      className={cn(
        'relative flex h-full flex-col overflow-hidden rounded-[14px] p-7',
        dark ? 'border border-surface-dark bg-surface-dark' : 'border border-line bg-surface',
      )}
    >
      {dark && (
        <span className="absolute top-3 right-3 rounded-full bg-primary px-2.5 py-[3px] text-[10px] font-bold tracking-[0.4px] text-white">
          Best value
        </span>
      )}

      <h3
        className={cn(
          'mb-3.5 text-[12px] font-bold tracking-[0.6px] uppercase',
          dark ? 'text-ink-muted' : 'text-ink-subtle',
        )}
      >
        {plan.name}
      </h3>
      <div className="mb-1 flex items-baseline gap-[3px]">
        <span
          className={cn(
            'text-[42px] font-extrabold tracking-[-2px] tabular-nums',
            dark ? 'text-white' : 'text-ink-strong',
          )}
        >
          {plan.price}
        </span>
        {plan.per && <span className="text-[14px] text-ink-muted">{plan.per}</span>}
      </div>
      <p className={cn('mb-7 text-[13px]', dark ? 'text-ink-muted' : 'text-ink-subtle')}>
        {plan.note}
      </p>

      <ul className="flex-1">
        {[...plan.allowance, ...CAPABILITIES].map((feature, index) => (
          <li
            key={feature}
            className={cn(
              'flex items-center gap-2.5 py-2',
              index > 0 && (dark ? 'border-t border-line-dark' : 'border-t border-line-soft'),
            )}
          >
            <Check
              size={13}
              strokeWidth={2.5}
              className={cn('shrink-0', dark ? 'text-primary-soft' : 'text-primary')}
            />
            <span className={cn('text-[13px]', dark ? 'text-ink-faint' : 'text-ink-body')}>
              {feature}
            </span>
          </li>
        ))}
      </ul>

      {plan.available ? (
        <Link
          to={paths.signup}
          className={cn(
            buttonStyles({ variant: dark ? 'primary' : 'ghost' }),
            'mt-6 w-full justify-center py-2.5 text-[14px] font-semibold',
            !dark && 'border-primary text-primary',
          )}
        >
          {plan.action}
        </Link>
      ) : (
        // A real disabled `button`, not a styled `span`: it leaves the tab
        // order and is announced as unavailable, which is the honest thing to
        // tell somebody who cannot see that it is greyed out. A link here would
        // send them to a signup that quietly puts them on the free plan.
        <button
          type="button"
          disabled
          className={cn(
            buttonStyles({ variant: dark ? 'primary' : 'ghost' }),
            'mt-6 w-full cursor-default justify-center py-2.5 text-[14px] font-semibold',
            dark ? 'bg-white/10 text-ink-faint' : 'border-line text-ink-subtle',
          )}
        >
          {plan.action}
        </button>
      )}
    </article>
  );
}

export function Pricing() {
  return (
    <section
      id="pricing"
      className="scroll-mt-15 border-t border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <Reveal>
          <SectionHeading
            label="Pricing"
            title={
              <>
                Simple pricing. Because screening <br className="hidden md:inline" />
                shouldn't be expensive.
              </>
            }
            lead="Start free with 50 CVs, 5 openings and 5 AI phone screens. Weekly and 1-Day Boost are coming soon."
            center
            className="mb-13"
          />
        </Reveal>

        {/* Stretched, not started: the cards are one height, so their buttons
            line up whichever has the longest list. */}
        <div className="mx-auto grid max-w-[1100px] gap-4 md:grid-cols-3">
          {PLANS.map((plan, index) => (
            <Reveal key={plan.name} delay={index * 110} className="h-full">
              <PlanCard plan={plan} />
            </Reveal>
          ))}
        </div>
        <p className="mt-6 text-center text-[13px] text-ink-muted">
          One-off purchases, never renewed by themselves. See the{' '}
          <Link to={paths.refunds} className="font-medium text-primary underline">
            refund and cancellation policy
          </Link>
          .
        </p>
      </div>
    </section>
  );
}
