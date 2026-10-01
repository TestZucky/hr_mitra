import { ChevronDown } from 'lucide-react';
import { useId, useState } from 'react';
import { HiringFlow } from '@/components/HiringFlow';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';

/** Open until it is folded away; remembered per device, like the tour. */
const FOLDED_KEY = 'hr-mitra.how-it-works.folded';

function readFolded(): boolean {
  try {
    return window.localStorage.getItem(FOLDED_KEY) !== null;
  } catch {
    return false;
  }
}

function writeFolded(folded: boolean): void {
  try {
    if (folded) window.localStorage.setItem(FOLDED_KEY, '1');
    else window.localStorage.removeItem(FOLDED_KEY);
  } catch {
    // Not remembered on this device; it opens again next time.
  }
}

/**
 * "How HR Mitra works" on the overview, so nobody is surprised that a
 * candidate who passes is sent an AI interview call without anybody clicking.
 */
export function HowItWorks() {
  const [folded, setFolded] = useState(readFolded);
  const bodyId = useId();

  const toggle = () => {
    setFolded(!folded);
    writeFolded(!folded);
  };

  return (
    <Card className="overflow-hidden">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={!folded}
        aria-controls={bodyId}
        className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left hover:bg-surface-hover"
      >
        <span className="text-[14px] font-semibold text-ink">How HR Mitra works</span>
        <span className="flex items-center gap-1 text-[12px] text-ink-muted">
          {folded ? 'Show' : 'Hide'}
          <ChevronDown
            size={15}
            strokeWidth={2}
            className={cn('transition-transform', !folded && 'rotate-180')}
          />
        </span>
      </button>

      {!folded && (
        <div id={bodyId} className="border-t border-line-soft px-5 py-6">
          <HiringFlow />
        </div>
      )}
    </Card>
  );
}
