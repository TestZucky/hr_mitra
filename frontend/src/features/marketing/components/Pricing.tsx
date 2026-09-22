import { Check, Clock } from 'lucide-react';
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
  /** The one capability that is not on both plans — and which **nobody can buy
   * yet**: it is built after the first release, and only if the pilot says to. */
  phoneScreening: boolean;
  action: string;
  /** Whether somebody can actually start on this plan today. **Nothing bills
   * yet** — the free allowance is the whole product (D10, T33) — so the paid
   * plan's button says so and does nothing, rather than sending somebody to a
   * signup that quietly puts them on the free plan under another name. */
  available: boolean;
  featured?: boolean;
}

/**
 * Both plans are the same product. Volume and price are what separate them —
 * that lives in `price` and `note` — and the only capability either one lacks
 * is the phone screen. So the list is written once: a capability added here
 * cannot quietly end up on one card and not the other.
 */
const CAPABILITIES = [
  'Unlimited job requisitions',
  'Bulk CV upload, 50 at a time',
  'AI screening report with evidence',
  'PASS / REVIEW / REJECT shortlist ranking',
  'Full dashboard access',
  'Candidate pipeline tracking',
  'Email support',
];

// **Not yet built, and the page says so.** Calling is the one thing this
// product advertises that it cannot do: it comes after the first release and
// only if the pilot says to. A price beside a capability that does not exist is
// the kind of claim somebody pays for and then writes in about.
const PHONE_SCREENING = 'AI phone screening calls';
const COMING_SOON = 'Coming soon';

const PLANS: Plan[] = [
  {
    name: 'Free',
    price: '₹0',
    note: 'Free to use, no card required',
    phoneScreening: false,
    action: 'Start Free',
    available: true,
  },
  {
    name: 'Pay As You Go',
    price: '₹20',
    per: '/resume',
    note: 'AI phone screening, coming soon. No commitment.',
    phoneScreening: true,
    action: COMING_SOON,
    available: false,
    featured: true,
  },
];

function featuresOf(plan: Plan) {
  return [
    ...CAPABILITIES.map((label) => ({ label, included: true, soon: false })),
    // On the paid plan it is marked as coming, not as included: a tick beside
    // it would be this page saying the product does something it does not.
    { label: PHONE_SCREENING, included: plan.phoneScreening, soon: plan.phoneScreening },
  ];
}

function PlanCard({ plan }: { plan: Plan }) {
  const dark = plan.featured;

  return (
    <article
      className={cn(
        'relative flex flex-col overflow-hidden rounded-[14px] p-7',
        dark ? 'border border-surface-dark bg-surface-dark' : 'border border-line bg-surface',
      )}
    >
      {dark && (
        <span className="absolute top-3 right-3 rounded-full bg-primary px-2.5 py-[3px] text-[10px] font-bold tracking-[0.4px] text-white">
          Most popular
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
        {featuresOf(plan).map((feature, index) => (
          <li
            key={feature.label}
            className={cn(
              'flex items-center gap-2.5 py-2',
              index > 0 && (dark ? 'border-t border-line-dark' : 'border-t border-line-soft'),
            )}
          >
            {feature.soon ? (
              <Clock
                size={13}
                strokeWidth={2}
                className={cn('shrink-0', dark ? 'text-ink-body' : 'text-ink-subtle')}
              />
            ) : feature.included ? (
              <Check
                size={13}
                strokeWidth={2.5}
                className={cn('shrink-0', dark ? 'text-primary-soft' : 'text-primary')}
              />
            ) : (
              <span
                aria-hidden
                className={cn(
                  'h-[1.5px] w-2 shrink-0 rounded-[1px]',
                  dark ? 'bg-ink-body' : 'bg-line-strong',
                )}
              />
            )}
            <span
              className={cn(
                'text-[13px]',
                feature.included
                  ? dark
                    ? 'text-ink-faint'
                    : 'text-ink-body'
                  : dark
                    ? 'text-ink-muted'
                    : 'text-ink-subtle',
              )}
            >
              {feature.label}
              {feature.soon && (
                <span
                  className={cn(
                    'ml-1.5 rounded-full px-1.5 py-[1px] text-[10px] font-semibold tracking-[0.3px] whitespace-nowrap',
                    dark ? 'bg-white/10 text-ink-faint' : 'bg-neutral-tint text-ink-muted',
                  )}
                >
                  {COMING_SOON}
                </span>
              )}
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
            lead="Everything is free to use today. AI phone screening is coming soon, and is the only thing you will ever pay for."
            center
            className="mb-13"
          />
        </Reveal>

        <div className="mx-auto grid max-w-[780px] items-start gap-4 md:grid-cols-2">
          {PLANS.map((plan, index) => (
            <Reveal key={plan.name} delay={index * 110}>
              <PlanCard plan={plan} />
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
