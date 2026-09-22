import { render, screen } from '@testing-library/react';
import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { Reveal } from './Reveal';

/**
 * The one way this component can genuinely hurt: it starts its children
 * transparent, so anything that stops the reveal from firing leaves copy on the
 * page that nobody can read. Both tests are about that, not about the easing.
 */
describe('Reveal', () => {
  const CHILD = 'Reading every one is endurance';

  it('shows its children where there is no IntersectionObserver to wait for', () => {
    render(<Reveal>{CHILD}</Reveal>);

    expect(screen.getByText(CHILD)).toHaveClass('opacity-100');
  });

  it('holds its children back until they scroll into view', () => {
    let notify: IntersectionObserverCallback | undefined;
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback: IntersectionObserverCallback) {
          notify = callback;
        }
        observe() {}
        disconnect() {}
      },
    );

    render(<Reveal>{CHILD}</Reveal>);
    expect(screen.getByText(CHILD)).toHaveClass('opacity-0');

    act(() => notify?.([{ isIntersecting: true }] as IntersectionObserverEntry[], {} as never));

    expect(screen.getByText(CHILD)).toHaveClass('opacity-100');
  });
});
