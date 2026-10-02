import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CV_PRICE_RUPEES } from '@/features/plan/payAsYouScan';
import { Difference } from './Difference';

describe('Difference', () => {
  it('quotes the time calculator and the price list, not numbers of its own', () => {
    render(<Difference />);

    expect(screen.getByText('12h 10m')).toBeInTheDocument();
    expect(screen.getByText('55 min')).toBeInTheDocument();
    expect(screen.getByText(`₹${CV_PRICE_RUPEES}`, { exact: false })).toBeInTheDocument();
  });
});
