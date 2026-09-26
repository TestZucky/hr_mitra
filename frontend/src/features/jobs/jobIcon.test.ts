import { Briefcase, ChartColumn, Code, Database, Lightbulb, Palette, PenLine } from 'lucide-react';
import { describe, expect, it } from 'vitest';
import { jobIconFor } from './jobIcon';

describe('jobIconFor', () => {
  it.each([
    ['Content Writer', PenLine],
    ['Senior Backend Engineer', Code],
    ['Python Developer', Code],
    // Data before engineering: the specific kind wins over the general one.
    ['Data Engineer', Database],
    ['Data Analyst', ChartColumn],
    ['UI/UX Designer', Palette],
    ['Product Manager', Lightbulb],
    ['Office Coordinator', Briefcase],
  ])('%s', (title, icon) => {
    expect(jobIconFor(title).icon).toBe(icon);
  });
});
