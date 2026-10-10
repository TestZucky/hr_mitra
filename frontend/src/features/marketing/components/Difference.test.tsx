import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { FREE_PLAN } from '@/features/plan/payAsYouScan';
import { Difference } from './Difference';

describe('Difference', () => {
  it('quotes the time model and the free plan, not numbers of its own', () => {
    render(<Difference />);

    expect(screen.getByText('12h 10m')).toBeInTheDocument();
    expect(screen.getByText('55 min')).toBeInTheDocument();
    expect(screen.getByText(`${FREE_PLAN.cvs}`, { exact: false })).toBeInTheDocument();
  });
});
