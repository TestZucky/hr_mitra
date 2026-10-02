import { describe, expect, it } from 'vitest';
import { estimate } from './payAsYouScan';

describe('estimate', () => {
  it('prices 100 CVs at the default one in ten as the pricing card quotes it', () => {
    expect(estimate(100)).toEqual({ cvs: 100, calls: 10, priceRupees: 1290 });
  });

  it('rounds the calls up, so every expected pass has one', () => {
    expect(estimate(25).calls).toBe(3);
    expect(estimate(25, 0.14).calls).toBe(4);
  });

  it('buys no calls when none are expected to pass', () => {
    expect(estimate(40, 0)).toEqual({ cvs: 40, calls: 0, priceRupees: 400 });
  });
});
