const CANDIDATES = [
  { name: 'Karan Mehta', experience: '7 yrs', company: 'Razorpay', status: 'PASS', met: 5, of: 5 },
  { name: 'Rahul Sharma', experience: '6 yrs', company: 'Flipkart', status: 'PASS', met: 4, of: 5 },
  { name: 'Neha Joshi', experience: '5 yrs', company: 'Swiggy', status: 'REVIEW', met: 3, of: 5 },
  {
    name: 'Divya Reddy',
    experience: '4 yrs',
    company: 'Chargebee',
    status: 'REVIEW',
    met: 2,
    of: 5,
  },
  { name: 'Amit Patel', experience: '3 yrs', company: 'Infosys', status: 'REJECT', met: 1, of: 5 },
] as const;

const STATUS_STYLES: Record<string, string> = {
  PASS: 'bg-pass-tint text-pass',
  REVIEW: 'bg-review-tint text-review',
  REJECT: 'bg-reject-tint text-reject',
};

const METER_STYLES: Record<string, string> = {
  PASS: 'bg-pass',
  REVIEW: 'bg-review',
  REJECT: 'bg-reject',
};

const WINDOW_BUTTONS = ['#ff5f57', '#ffbd2e', '#27c93f'];

/**
 * The product shot beside the hero copy — a drawing of the app, not a
 * screenshot, so it never goes stale against the real screens and costs no
 * image request. Decorative: `aria-hidden`, because everything it says is
 * already in the copy next to it.
 *
 * It runs rather than sits. A pass sweeps down the list, and each row resolves
 * and gets its verdict a beat after the row above it, which is the one thing a
 * still picture of a shortlist cannot show: that the list arrives ranked
 * without anyone reading it. Every row shares one 7s cycle and is offset by
 * its own delay, so the cascade holds its spacing for as long as it loops.
 */
const ROW_STAGGER_MS = 450;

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

      {/* App shell. **A top bar, because that is what the app has** — this is a
          drawing of the product and it went stale the day the sidebar was
          removed, which is exactly the way a product shot lies. */}
      {/* Taller by the bar it gained: the five rows below are the point of
          the drawing, and the sidebar it replaced cost no vertical space. */}
      <div className="flex h-[436px] flex-col bg-canvas">
        <div className="flex shrink-0 items-center gap-2 border-b border-line px-3 py-2">
          <div className="flex size-6 shrink-0 items-center justify-center rounded-[5px] bg-primary text-[11px] font-bold text-white">
            H
          </div>
          {/* Two destinations, the first one on. */}
          {[true, false].map((active, index) => (
            <div
              key={index}
              className={`flex h-[18px] items-center rounded-[4px] px-2 ${
                active ? 'bg-surface-active' : ''
              }`}
            >
              <div
                className={`h-[2.5px] rounded-[1.5px] ${active ? 'w-5 bg-primary' : 'w-8 bg-ink-faint'}`}
              />
            </div>
          ))}
          <div className="flex-1" />
          <div className="flex size-[22px] shrink-0 items-center justify-center rounded-full bg-primary-soft text-[9px] font-bold text-primary">
            PN
          </div>
        </div>

        {/* Job detail */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 p-4">
          <div>
            <div className="mb-[3px] flex items-center gap-[7px]">
              <span className="truncate text-[13.5px] font-bold tracking-[-0.4px] text-ink">
                Senior Backend Engineer
              </span>
              <span className="flex shrink-0 items-center gap-1 rounded-sm bg-primary-tint px-1.5 py-px text-[10px] font-semibold text-primary">
                <span className="size-1.5 rounded-full bg-primary motion-safe:animate-pulse" />
                Screening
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

          <div className="relative min-h-0 flex-1 overflow-hidden rounded-md border border-line bg-surface">
            {/* The pass itself: a full-height rail carrying a soft band, so the
                travel is a share of the list rather than a guessed pixel count. */}
            <span className="absolute inset-0 animate-scan motion-reduce:hidden">
              <span className="block h-10 w-full border-b border-primary/35 bg-gradient-to-b from-transparent to-primary/12" />
            </span>

            {CANDIDATES.map((candidate, index) => {
              const delay = `${index * ROW_STAGGER_MS}ms`;

              return (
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
                    <div className="truncate text-[11px] font-medium text-ink">
                      {candidate.name}
                    </div>
                    <div className="truncate text-[9.5px] text-ink-muted">
                      {candidate.experience} · {candidate.company}
                    </div>
                  </div>

                  {/* **Requirements met, not a score.** The track is what the
                      opening asks for and the fill is how much of it this CV
                      answered — which is the thing the product actually
                      produces. A percentage here would be advertising the
                      number T14.5 removed for being a summary of a judgement
                      nobody can check. */}
                  <span className="hidden h-1 w-14 shrink-0 overflow-hidden rounded-full bg-line-soft sm:block">
                    <span
                      style={{
                        width: `${(candidate.met / candidate.of) * 100}%`,
                        animationDelay: delay,
                      }}
                      className={`block h-full origin-left animate-meter rounded-full motion-reduce:animate-none ${
                        METER_STYLES[candidate.status]
                      }`}
                    />
                  </span>

                  <span
                    style={{ animationDelay: delay }}
                    className="shrink-0 animate-verdict text-right text-[9.5px] font-medium whitespace-nowrap text-ink-muted tabular-nums motion-reduce:animate-none"
                  >
                    {candidate.met}/{candidate.of}
                  </span>
                  <span
                    style={{ animationDelay: delay }}
                    className={`shrink-0 animate-verdict rounded-sm px-1.5 py-px text-[8.5px] font-bold motion-reduce:animate-none ${
                      STATUS_STYLES[candidate.status]
                    }`}
                  >
                    {candidate.status}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
