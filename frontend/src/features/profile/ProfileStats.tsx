import { Briefcase, FileText, Phone, UserCheck, type LucideIcon } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Card, CardHeader } from '@/components/ui/Card';
import { useFreePlan } from '@/features/plan/useFreePlan';
import type { Allowance, Totals } from '@/types';
import { fetchTotals } from './api';

const NUMBER = new Intl.NumberFormat('en-IN');

interface Tile {
  icon: LucideIcon;
  label: string;
  value: number;
  detail: string;
}

function tilesOf(totals: Totals): Tile[] {
  const passRate = totals.cvs ? Math.round((100 * totals.passed) / totals.cvs) : 0;
  return [
    {
      icon: Briefcase,
      label: 'Openings',
      value: totals.openings,
      detail: `${NUMBER.format(totals.openOpenings)} open now`,
    },
    {
      icon: FileText,
      label: 'CVs screened',
      value: totals.cvs,
      detail: totals.cvs ? `${NUMBER.format(totals.passed)} passed (${passRate}%)` : 'None yet',
    },
    {
      icon: Phone,
      label: 'AI phone screens',
      value: totals.phoneScreens,
      detail: 'taken by candidates',
    },
    {
      icon: UserCheck,
      label: 'Shortlisted',
      value: totals.shortlisted,
      detail: 'ready for you to meet',
    },
  ];
}

/**
 * The profile's numbers (2026-10-03): what the HR has done here, as four
 * tiles, and how much of the free plan is used. Quiet while loading and on
 * an error: these are a summary, and the page works without them.
 */
export function ProfileStats() {
  const [totals, setTotals] = useState<Totals | null>(null);
  const { freePlan } = useFreePlan();

  useEffect(() => {
    const controller = new AbortController();
    fetchTotals(controller.signal)
      .then(setTotals)
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  return (
    <>
      <section aria-label="Your hiring so far" className="mb-5">
        <h2 className="mb-2.5 text-[13px] font-semibold text-ink">Your hiring so far</h2>
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {(totals ? tilesOf(totals) : PLACEHOLDERS).map((tile) => (
            <li key={tile.label}>
              <Card className="h-full p-4">
                <div className="flex items-center gap-1.5 text-[12px] text-ink-muted">
                  <tile.icon size={13} strokeWidth={1.75} aria-hidden />
                  {tile.label}
                </div>
                <div className="mt-2 text-[24px] leading-none font-semibold tracking-[-0.5px] text-ink tabular-nums">
                  {totals ? NUMBER.format(tile.value) : '…'}
                </div>
                <div className="mt-1.5 text-[12px] text-ink-subtle">
                  {totals ? tile.detail : ' '}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      </section>

      {freePlan && (
        <Card className="mb-5">
          <CardHeader>Free plan</CardHeader>
          <div className="grid gap-4 px-5 py-5 sm:grid-cols-3">
            <Usage label="CVs" allowance={freePlan.cvs} />
            <Usage label="Openings" allowance={freePlan.jobs} />
            <Usage label="AI phone screens" allowance={freePlan.aiPhoneScreens} />
          </div>
        </Card>
      )}
    </>
  );
}

const PLACEHOLDERS: Tile[] = tilesOf({
  openings: 0,
  openOpenings: 0,
  cvs: 0,
  passed: 0,
  phoneScreens: 0,
  shortlisted: 0,
});

function Usage({ label, allowance }: { label: string; allowance: Allowance }) {
  const share = allowance.allowance ? Math.min(1, allowance.used / allowance.allowance) : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
        <span className="text-ink-muted">{label}</span>
        <span className="font-medium text-ink tabular-nums">
          {NUMBER.format(allowance.used)}
          <span className="font-normal text-ink-subtle">
            {' '}
            of {NUMBER.format(allowance.allowance)}
          </span>
        </span>
      </div>
      <div
        role="meter"
        aria-label={`${label} used`}
        aria-valuemin={0}
        aria-valuemax={allowance.allowance}
        aria-valuenow={allowance.used}
        className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-muted"
      >
        <div className="h-full rounded-full bg-primary" style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  );
}
