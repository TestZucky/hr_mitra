import { ArrowRight, Check } from 'lucide-react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { DashboardPreview } from './DashboardPreview';

const REASSURANCES = ['First 5 resumes FREE', 'No credit card required', 'Start in minutes'];

export function Hero() {
  return (
    <section className="px-5 py-12 md:px-8 md:py-20">
      <div className="mx-auto grid max-w-[1100px] items-center gap-10 lg:grid-cols-2 lg:gap-18">
        <div>
          <div className="mb-8 inline-flex items-center gap-[7px] rounded-full border border-primary-line bg-primary-tint px-3.5 py-1.5">
            <div className="size-1.5 shrink-0 rounded-full bg-primary" />
            <span className="text-[12px] font-medium text-primary">Built for Indian HR teams</span>
          </div>

          <h1 className="mb-6 text-[38px] leading-[1.1] font-bold tracking-[-1.5px] text-ink-strong md:text-[52px] md:tracking-[-2.2px]">
            Stop reading resumes. Start <span className="text-primary">meeting candidates.</span>
          </h1>

          <p className="mb-9 max-w-[430px] text-[17px] leading-[1.7] text-ink-muted">
            HR Mitra pre-screens candidates so your team spends less time filtering and more time
            hiring.
          </p>

          <div className="mb-6 flex flex-wrap gap-2.5">
            <Link
              to={paths.signup}
              className={cn(buttonStyles(), 'px-[18px] py-2.5 text-[14px] font-semibold')}
            >
              Screen 5 Resumes Free
            </Link>
            <a
              href="#how-it-works"
              className={cn(
                buttonStyles({ variant: 'ghost' }),
                'px-4 py-2.5 text-[14px] text-ink-strong',
              )}
            >
              See How It Works
              <ArrowRight size={14} strokeWidth={1.75} />
            </a>
          </div>

          <ul className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {REASSURANCES.map((reassurance) => (
              <li
                key={reassurance}
                className="flex items-center gap-[5px] text-[12px] text-ink-subtle"
              >
                <Check size={12} strokeWidth={2.5} className="shrink-0 text-primary" />
                {reassurance}
              </li>
            ))}
          </ul>
        </div>

        {/*
          Below `lg` this lands under the copy, which is the order the design
          asks for — and, being a grid item rather than a second copy of the
          component, it is rendered once at every width.
        */}
        <DashboardPreview />
      </div>
    </section>
  );
}
