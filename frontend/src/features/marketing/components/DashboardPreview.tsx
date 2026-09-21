const CANDIDATES = [
  { name: 'Karan Mehta', experience: '7 yrs', company: 'Razorpay', status: 'PASS', score: 91 },
  { name: 'Rahul Sharma', experience: '6 yrs', company: 'Flipkart', status: 'PASS', score: 87 },
  { name: 'Neha Joshi', experience: '5 yrs', company: 'Swiggy', status: 'REVIEW', score: 71 },
  { name: 'Divya Reddy', experience: '4 yrs', company: 'Chargebee', status: 'REVIEW', score: 64 },
  { name: 'Amit Patel', experience: '3 yrs', company: 'Infosys', status: 'REJECT', score: 34 },
] as const;

const STATUS_STYLES: Record<string, string> = {
  PASS: 'bg-pass-tint text-pass',
  REVIEW: 'bg-review-tint text-review',
  REJECT: 'bg-reject-tint text-reject',
};

const WINDOW_BUTTONS = ['#ff5f57', '#ffbd2e', '#27c93f'];

/**
 * The product shot beside the hero copy — a drawing of the app, not a
 * screenshot, so it never goes stale against the real screens and costs no
 * image request. Decorative: `aria-hidden`, because everything it says is
 * already in the copy next to it.
 */
export function DashboardPreview() {
  return (
    <div
      aria-hidden
      className="overflow-hidden rounded-[14px] border border-line-strong shadow-[0_2px_8px_rgba(0,0,0,0.06),0_20px_60px_rgba(0,0,0,0.1)] select-none"
    >
      {/* Browser chrome */}
      <div className="flex items-center gap-2.5 border-b border-line-strong bg-surface-hover px-3.5 py-2.5">
        <div className="flex shrink-0 gap-[5px]">
          {WINDOW_BUTTONS.map((colour) => (
            <div key={colour} className="size-2.5 rounded-full" style={{ background: colour }} />
          ))}
        </div>
        <div className="flex flex-1 items-center gap-1.5 rounded-[5px] bg-line-soft px-2.5 py-1">
          <div className="size-1.5 shrink-0 rounded-full bg-pass" />
          <span className="truncate font-mono text-[10.5px] text-ink-subtle">
            app.hrmitra.in/jobs/senior-backend-engineer
          </span>
        </div>
      </div>

      {/* App shell */}
      <div className="flex h-[396px] bg-canvas">
        {/* Sidebar, reduced to its shape */}
        <div className="flex w-[46px] shrink-0 flex-col items-center border-r border-line pt-3">
          <div className="mb-[18px] flex size-6 items-center justify-center rounded-[5px] bg-primary text-[11px] font-bold text-white">
            H
          </div>
          {[true, false, false, false].map((active, index) => (
            <div
              key={index}
              className={`my-1 flex h-1.5 w-[30px] items-center justify-center rounded-[3px] ${
                active ? 'bg-surface-active' : ''
              }`}
            >
              <div
                className={`h-[2.5px] w-4 rounded-[1.5px] ${active ? 'bg-primary' : 'bg-ink-faint'}`}
              />
            </div>
          ))}
          <div className="flex-1" />
          <div className="mb-3 flex size-[22px] items-center justify-center rounded-full bg-primary-soft text-[9px] font-bold text-primary">
            PN
          </div>
        </div>

        {/* Job detail */}
        <div className="flex min-w-0 flex-1 flex-col gap-3 p-4">
          <div>
            <div className="mb-[3px] flex items-center gap-[7px]">
              <span className="truncate text-[13.5px] font-bold tracking-[-0.4px] text-ink">
                Senior Backend Engineer
              </span>
              <span className="shrink-0 rounded-sm bg-pass-tint px-1.5 py-px text-[10px] font-semibold text-pass">
                Active
              </span>
            </div>
            <div className="flex gap-2 text-[10px] text-ink-muted">
              <span>Bengaluru</span>
              <span>·</span>
              <span>5–8 yrs</span>
              <span>·</span>
              <span>₹25–40L</span>
            </div>
          </div>

          <div className="flex gap-2">
            {[
              { label: 'Screened', value: '47' },
              { label: 'Shortlisted', value: '12' },
              { label: 'Rejected', value: '35' },
            ].map((tile) => (
              <div key={tile.label} className="flex-1 rounded-md border border-line px-2.5 py-2">
                <div className="text-[13px] font-bold text-ink tabular-nums">{tile.value}</div>
                <div className="text-[9px] text-ink-muted">{tile.label}</div>
              </div>
            ))}
          </div>

          <div className="min-h-0 flex-1 overflow-hidden rounded-md border border-line bg-surface">
            {CANDIDATES.map((candidate, index) => (
              <div
                key={candidate.name}
                className={`flex items-center gap-2 px-2.5 py-[9px] ${
                  index > 0 ? 'border-t border-line-soft' : ''
                }`}
              >
                <div className="flex size-[22px] shrink-0 items-center justify-center rounded-full bg-avatar-1 text-[8.5px] font-bold text-primary">
                  {candidate.name
                    .split(' ')
                    .map((part) => part[0])
                    .join('')}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[11px] font-medium text-ink">{candidate.name}</div>
                  <div className="truncate text-[9.5px] text-ink-muted">
                    {candidate.experience} · {candidate.company}
                  </div>
                </div>
                <span className="shrink-0 text-[10px] font-bold text-ink-body tabular-nums">
                  {candidate.score}
                </span>
                <span
                  className={`shrink-0 rounded-sm px-1.5 py-px text-[8.5px] font-bold ${
                    STATUS_STYLES[candidate.status]
                  }`}
                >
                  {candidate.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
