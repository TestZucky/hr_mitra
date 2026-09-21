import { Check } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { SectionHeading } from './SectionHeading';

interface Plan {
  name: string;
  price: string;
  per?: string;
  note: string;
  features: { label: string; included: boolean }[];
  action: string;
  featured?: boolean;
}

const included = (label: string) => ({ label, included: true });
const excluded = (label: string) => ({ label, included: false });

const PLANS: Plan[] = [
  {
    name: 'Free Trial',
    price: '₹0',
    note: '5 resume credits, once',
    features: [
      included('5 resume screenings'),
      included('Full AI screening report'),
      included('PASS / REVIEW / REJECT'),
      included('Email support'),
      excluded('Bulk CV upload'),
      excluded('AI phone screen calls'),
    ],
    action: 'Start Free',
  },
  {
    name: 'Pay As You Go',
    price: '₹8',
    per: '/resume',
    note: 'No monthly commitment',
    features: [
      included('Unlimited resumes'),
      included('Full AI screening report'),
      included('PASS / REVIEW / REJECT'),
      included('Bulk CV upload'),
      included('Priority email support'),
      excluded('AI phone screen calls'),
    ],
    action: 'Get Started',
    featured: true,
  },
  {
    name: 'Hiring Team',
    price: '₹3,999',
    note: 'per month · active hiring teams',
    features: [
      included('Unlimited resumes'),
      included('Full AI screening report'),
      included('PASS / REVIEW / REJECT'),
      included('Bulk CV upload'),
      included('AI phone screen calls'),
      included('Up to 5 HR seats'),
    ],
    action: 'Contact Us',
  },
];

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
        {plan.features.map((feature, index) => (
          <li
            key={feature.label}
            className={cn(
              'flex items-center gap-2.5 py-2',
              index > 0 && (dark ? 'border-t border-line-dark' : 'border-t border-line-soft'),
            )}
          >
            {feature.included ? (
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
            </span>
          </li>
        ))}
      </ul>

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
        <SectionHeading
          label="Pricing"
          title={
            <>
              Simple pricing. Because screening
              <br className="hidden md:inline" />
              shouldn't be expensive.
            </>
          }
          lead="Start free. Pay only when you grow. No setup fees, no long-term contracts."
          center
          className="mb-13"
        />

        <div className="grid items-start gap-4 lg:grid-cols-3">
          {PLANS.map((plan) => (
            <PlanCard key={plan.name} plan={plan} />
          ))}
        </div>
      </div>
    </section>
  );
}
