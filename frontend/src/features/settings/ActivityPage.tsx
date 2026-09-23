import { History, TriangleAlert } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { FilterTabs } from '@/components/ui/FilterTabs';
import { Select } from '@/components/ui/FormControls';
import { PageHeader } from '@/components/ui/PageHeader';
import { formatDateTime } from '@/lib/format';
import { paths } from '@/routes/paths';
import type { AuditEntry } from '@/types';
import {
  ACTIVITY_FILTERS,
  CATEGORY_BY_FILTER,
  PERIODS,
  sentenceFor,
  since,
  type ActivityFilter,
  type Period,
} from './activity';
import { useAuditLog } from './useAuditLog';

/**
 * Your account activity.
 *
 * **Not an oversight console.** There are no administrators (D10), so there is
 * nobody else's history to read and nothing here is phrased as a report about
 * somebody: the lines say "You signed in", and the three that do not are the
 * ones that may not have been you — a refused sign-in, a lockout, somebody
 * trying to sign up with your address. Those are what this page is for.
 *
 * Every line links to what it was done to, where there is something to link to.
 * A trail that tells you a candidate was rejected and leaves you to find them
 * is half an answer.
 */
export function ActivityPage() {
  const [filter, setFilter] = useState<ActivityFilter>('All');
  const [period, setPeriod] = useState<Period>('30');
  // **Held against the period, not recomputed each render.** `since` is built
  // from `new Date()`, so calling it inline hands the hook a different string
  // every time anything re-renders — which is a different question, which
  // throws away the older entries somebody has just asked for. It cost a
  // failing test to notice, and the cost of pinning it is that a page left
  // open overnight still means "thirty days from when I opened this".
  const from = useMemo(() => since(period), [period]);
  const { entries, status, error, hasMore, isLoadingMore, loadMore, retry } = useAuditLog(
    CATEGORY_BY_FILTER[filter],
    from,
  );

  return (
    <div className="mx-auto max-w-[760px] p-4 sm:p-6 lg:p-10">
      <PageHeader
        title="Account activity"
        subtitle="What has been done with your account, newest first. Only you can see this."
        backTo={paths.settings}
      />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <FilterTabs
          label="Filter activity"
          options={ACTIVITY_FILTERS}
          value={filter}
          onChange={setFilter}
          size="sm"
        />
        <Select
          aria-label="How far back to look"
          className="sm:w-auto"
          value={period}
          onChange={(event) => setPeriod(event.target.value as Period)}
        >
          {Object.entries(PERIODS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </div>

      <Card className="overflow-hidden">
        {status === 'loading' && (
          <div className="p-12 text-center text-[14px] text-ink-muted">Loading activity…</div>
        )}

        {status === 'error' && (
          <div className="px-6 py-[52px] text-center">
            <TriangleAlert size={28} strokeWidth={1.25} className="mx-auto mb-3 text-ink-faint" />
            <div className="mb-1 text-[14px] font-medium text-ink-muted">
              Could not load your activity
            </div>
            <div className="mx-auto mb-4 max-w-[320px] text-[13px] text-ink-subtle">
              {error?.message}
            </div>
            <Button variant="ghost" onClick={retry}>
              Try again
            </Button>
            {error?.traceId && (
              <div className="mt-3 text-[11px] text-ink-faint">
                Reference: <span className="font-mono">{error.traceId}</span>
              </div>
            )}
          </div>
        )}

        {status === 'ready' && entries.length === 0 && (
          <EmptyState
            icon={History}
            title="Nothing in this period"
            subtitle="Try a longer period, or a different part of the product."
          />
        )}

        {entries.map((entry) => (
          <Entry key={entry.id} entry={entry} />
        ))}
      </Card>

      {hasMore && (
        <div className="mt-4 flex justify-center">
          <Button variant="ghost" onClick={loadMore} disabled={isLoadingMore}>
            {isLoadingMore ? 'Loading…' : 'Show older activity'}
          </Button>
        </div>
      )}
    </div>
  );
}

function Entry({ entry }: { entry: AuditEntry }) {
  const to = linkFor(entry);

  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-line-soft px-5 py-3 first:border-t-0">
      <div className="min-w-0">
        <div className="text-[13px] text-ink">{sentenceFor(entry.action)}</div>
        {to !== null && (
          // A trail that says a candidate was rejected and leaves you to find
          // them is half an answer.
          <Link
            to={to}
            className="text-[12px] text-ink-subtle underline underline-offset-2 hover:text-ink-muted"
          >
            Open what this was about
          </Link>
        )}
      </div>
      <div className="text-right text-[12px] whitespace-nowrap text-ink-muted">
        {formatDateTime(entry.createdAt)}
        {/* Where it happened from, which is most of how somebody decides
            whether an entry was them. */}
        {entry.ipAddress && (
          <span className="block font-mono text-[11px] text-ink-faint">{entry.ipAddress}</span>
        )}
      </div>
    </div>
  );
}

/** Where an entry points, when it points anywhere. `entityType` is the API's
 * word for what was acted on, and only two of them are screens. */
function linkFor(entry: AuditEntry): string | null {
  if (entry.entityId === null) return null;
  if (entry.entityType === 'job') return paths.jobDetail(entry.entityId);
  if (entry.entityType === 'application') return paths.application(entry.entityId);
  return null;
}
