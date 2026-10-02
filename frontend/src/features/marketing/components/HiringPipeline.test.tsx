import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { HiringPipeline } from './HiringPipeline';

describe('HiringPipeline', () => {
  it('names every step and verdict in both layouts', () => {
    const { container } = render(<HiringPipeline />);

    expect(screen.getAllByRole('img')).toHaveLength(2);
    for (const label of ['Create an opening', 'AI screening', 'AI interview call', 'Ends here']) {
      expect(screen.getAllByText(label)).toHaveLength(2);
    }
    for (const verdict of ['PASS', 'REVIEW', 'REJECT']) {
      expect(screen.getAllByText(verdict)).toHaveLength(2);
    }
    expect(container.querySelectorAll('animateMotion')).toHaveLength(8);
  });
});
