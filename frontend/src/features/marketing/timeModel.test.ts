import { describe, expect, it } from 'vitest';
import { funnel, totalMinutes } from './timeModel';

describe('funnel', () => {
  it('puts a hundred CVs at 12h 10m by hand and 55 minutes with HR Mitra', () => {
    const stages = funnel(100);
    expect(totalMinutes(stages, 'manual')).toBe(730);
    expect(totalMinutes(stages, 'mitra')).toBe(55);
  });

  it('calls at least one candidate however few CVs there are', () => {
    expect(funnel(3)[1].manual).toBe(10);
  });
});
