import { Check } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import {
  CALL_PRICE_RUPEES,
  CV_PRICE_RUPEES,
  estimate,
  FREE_PLAN,
} from '@/features/plan/payAsYouScan';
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
  /** A word on the featured card's corner. */
  badge?: string;
}

/**
 * Every plan is the same product. How much of it is what separates them, in
 * `allowance`; everything else is this one list, so a capability added here
 * cannot quietly end up on one card and not another.
 *
 * The free numbers are the server's (`FREE_CV_ALLOWANCE`, `FREE_JOB_ALLOWANCE`,
 * `FREE_INTERVIEW_ALLOWANCE`), copied here because this page is public and
 * asks the API nothing. **Pay As You Scan** is the only paid plan (decided
 * 2026-09-30, `docs/plans-and-credits.md`) and is not billed yet (T33): the HR
 * buys a number of CVs and AI phone screens, each priced above what it costs
 * us, and they never expire. A call is priced at its cost + ₹5: ₹29 on the
 * ₹24 estimate, moving to the measured cost once real calls are measured.
 */
const CAPABILITIES = [
  'Bulk CV upload, 100 at a time',
  'PASS / REVIEW / REJECT shortlist ranking',
  'Candidate pipeline tracking',
  'Email support',
];

const COMING_SOON = 'Coming soon';

const EXAMPLE = estimate(100);

const PLANS: Plan[] = [
  {
    name: 'Free',
    price: '₹0',
    note: 'To try it on real openings. No card required.',
    allowance: [
      `${FREE_PLAN.cvs} CVs screened`,
      `${FREE_PLAN.openings} job openings`,
      `${FREE_PLAN.calls} AI phone screens`,
    ],
    action: 'Start Free',
    available: true,
  },
  {
    name: 'Pay As You Scan',
    price: `₹${CV_PRICE_RUPEES}`,
    per: '/CV',
    note: `Plus ₹${CALL_PRICE_RUPEES} per AI phone screen. ${EXAMPLE.cvs} CVs with ${EXAMPLE.calls} phone screens is ₹${EXAMPLE.priceRupees}. Coming soon.`,
    allowance: [
      'As many CVs as you buy',
      'Unlimited job openings',
      'As many AI phone screens as you buy',
      'Never expires',
    ],
    action: COMING_SOON,
    available: false,
    featured: true,
    badge: 'Pay for what you use',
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
      {plan.badge && (
        <span className="absolute top-3 right-3 rounded-full bg-primary px-2.5 py-[3px] text-[10px] font-bold tracking-[0.4px] text-white">
          {plan.badge}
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
            lead={`Start free with ${FREE_PLAN.cvs} CVs, ${FREE_PLAN.openings} openings and ${FREE_PLAN.calls} AI phone screens. Then pay only for what you screen: Pay As You Scan is coming soon.`}
            center
            className="mb-13"
          />
        </Reveal>

        {/* Stretched, not started: the cards are one height, so their buttons
            line up whichever has the longest list. */}
        <div className="mx-auto grid max-w-[760px] gap-4 md:grid-cols-2">
          {PLANS.map((plan, index) => (
            <Reveal key={plan.name} delay={index * 110} className="h-full">
              <PlanCard plan={plan} />
            </Reveal>
          ))}
        </div>
        <p className="mt-6 text-center text-[13px] text-ink-muted">
          Prepaid, one-off purchases that never expire and never renew by themselves. See the{' '}
          <Link to={paths.refunds} className="font-medium text-primary underline">
            refund and cancellation policy
          </Link>
          .
        </p>
      </div>
    </section>
  );
}
