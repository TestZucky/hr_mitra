import { Activity, ChartColumn, ExternalLink, ListChecks } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Link } from 'react-router';
import { Card, CardHeader } from '@/components/ui/Card';
import { healthDashboardUrl } from '@/lib/env';
import { paths } from '@/routes/paths';

/**
 * The owner's way into what only they can see (T41a): the whole product in
 * numbers, the queue, and the monitoring dashboards. Only rendered for an
 * owner — and each page checks for itself, so this is a signpost, not a lock.
 *
 * **Dashboards are links, not embedded**: showing Grafana inside the app would
 * mean relaxing the page's framing policy and Grafana's, to save one click.
 * Each dashboard gets a line of its own here as it is added.
 */
export function OwnerTools() {
  return (
    <Card className="mt-8">
      <CardHeader>Owner tools</CardHeader>
      <ul className="divide-y divide-line-soft">
        <Tool
          icon={ChartColumn}
          title="Overview"
          detail="HRs, openings and CVs across the whole product"
          to={paths.admin}
        />
        <Tool
          icon={ListChecks}
          title="Queue"
          detail="What the worker is doing now, and every task"
          to={`${paths.admin}?tab=queue`}
        />
      </ul>
      {healthDashboardUrl && (
        <>
          <div className="border-t border-line-soft bg-surface-muted/70 px-5 py-2 text-[11px] font-semibold tracking-[0.4px] text-ink-muted uppercase">
            Dashboards
          </div>
          <ul className="divide-y divide-line-soft border-t border-line-soft">
            <Tool
              icon={Activity}
              title="Product health"
              detail="Requests, latency, the screening backlog, model calls, emails and spend"
              href={healthDashboardUrl}
            />
          </ul>
        </>
      )}
    </Card>
  );
}

function Tool({
  icon: Icon,
  title,
  detail,
  to,
  href,
}: {
  icon: LucideIcon;
  title: string;
  detail: string;
  to?: string;
  href?: string;
}) {
  const body = (
    <>
      <Icon size={17} strokeWidth={1.75} aria-hidden className="shrink-0 text-primary" />
      <span className="min-w-0 flex-1">
        <span className="block text-[13.5px] font-medium text-ink">{title}</span>
        <span className="block text-[12.5px] text-ink-muted">{detail}</span>
      </span>
      {href && (
        <ExternalLink size={14} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
      )}
    </>
  );
  const className =
    'flex items-center gap-3.5 px-5 py-3.5 transition-colors hover:bg-surface-hover touch:min-h-11';
  return (
    <li>
      {href ? (
        // Its own tab: a dashboard is somewhere to look beside the product.
        <a href={href} target="_blank" rel="noreferrer" className={className}>
          {body}
        </a>
      ) : (
        <Link to={to ?? paths.admin} className={className}>
          {body}
        </Link>
      )}
    </li>
  );
}
