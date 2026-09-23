import { RotateCcw, TriangleAlert } from 'lucide-react';
import { Component, type ErrorInfo, type ReactNode } from 'react';
import { reportError } from '@/lib/errorReporting';
import { Button } from './ui/Button';
import { Card } from './ui/Card';

interface State {
  crashed: boolean;
}

/**
 * The last thing between a bug and a blank white page.
 *
 * **Without one, a component that throws unmounts the whole tree** — React's
 * documented behaviour since 16 — and the person is left looking at nothing.
 * They close the tab, and the only trace is a Sentry event nobody connects to
 * a customer who quietly stopped using the product.
 *
 * A class, because `componentDidCatch` has no hook equivalent and still does
 * not; this is the one place in the app that is not a function component.
 *
 * It deliberately offers a reload rather than trying to re-render: whatever
 * state produced the crash is still in memory, so rendering the same tree
 * again mostly crashes again. A reload is the honest recovery and is what the
 * person would have done anyway.
 */
export class AppErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { crashed: false };

  static getDerivedStateFromError(): State {
    return { crashed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // React swallows this, so without the call it reaches nothing. The
    // component stack is the part that says *where*, which a bare stack trace
    // through React's internals does not.
    void reportError(error, { componentStack: info.componentStack });
  }

  render(): ReactNode {
    if (!this.state.crashed) return this.props.children;

    return (
      <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
        <Card className="w-full max-w-[420px] p-7 text-center sm:p-9">
          <span className="mx-auto mb-5 flex size-12 items-center justify-center rounded-full bg-reject-tint">
            <TriangleAlert size={22} strokeWidth={1.75} className="text-reject" aria-hidden />
          </span>
          <h1 className="text-[19px] font-semibold tracking-[-0.3px] text-ink">
            Something went wrong
          </h1>
          <p className="mt-2 text-[13px] leading-[1.65] text-ink-muted">
            This screen stopped working. Nothing you had saved is affected — reloading usually puts
            it right, and we have been told it happened.
          </p>
          <Button
            size="lg"
            className="mt-6"
            onClick={() => {
              window.location.reload();
            }}
          >
            <RotateCcw size={15} strokeWidth={2} /> Reload the page
          </Button>
        </Card>
      </div>
    );
  }
}
