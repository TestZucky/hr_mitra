import { render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppErrorBoundary } from './AppErrorBoundary';

const { reportError } = vi.hoisted(() => ({ reportError: vi.fn() }));
vi.mock('@/lib/errorReporting', () => ({ reportError }));

/**
 * The boundary, for the failure it exists to replace: **a blank page**.
 *
 * Without one, a component that throws unmounts the whole tree and the person
 * is left looking at nothing — they close the tab, and the only trace is an
 * event nobody connects to a customer who quietly stopped using the product.
 */

function Bomb(): never {
  throw new Error('x.map is not a function');
}

beforeEach(() => {
  // React logs every caught error to the console by design. That is three
  // stack traces per test in the output, and the point of the test is that
  // they were caught.
  vi.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => reportError.mockReset());

describe('AppErrorBoundary', () => {
  it('leaves a working tree alone', () => {
    render(
      <AppErrorBoundary>
        <p>The app</p>
      </AppErrorBoundary>,
    );

    expect(screen.getByText('The app')).toBeInTheDocument();
  });

  it('shows something rather than nothing when a child throws', () => {
    render(
      <AppErrorBoundary>
        <Bomb />
      </AppErrorBoundary>,
    );

    expect(screen.getByText(/something went wrong/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /reload the page/i })).toBeInTheDocument();
  });

  it('does not show the person the exception', () => {
    // The message is for a developer, and on this product the value that
    // failed to `.map` could be a list of candidates.
    render(
      <AppErrorBoundary>
        <Bomb />
      </AppErrorBoundary>,
    );

    expect(screen.queryByText(/x\.map/)).not.toBeInTheDocument();
  });

  it('reports the crash, which React would otherwise swallow', () => {
    // That is what an error boundary does — so without this call a handled
    // crash is the one failure nothing hears about.
    render(
      <AppErrorBoundary>
        <Bomb />
      </AppErrorBoundary>,
    );

    expect(reportError).toHaveBeenCalled();
    const [error, context] = reportError.mock.calls[0];
    expect((error as Error).message).toBe('x.map is not a function');
    // The component stack says *where*, which a trace through React's own
    // internals does not.
    expect(context).toHaveProperty('componentStack');
  });
});
