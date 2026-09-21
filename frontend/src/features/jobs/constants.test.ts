import { describe, expect, it } from 'vitest';
import { JOB_STATUS_BY_FILTER, JOB_STATUS_FILTERS } from './constants';

/**
 * The tabs are display text and the API takes its own values, so this mapping is
 * where the two meet. Worth a test because getting it wrong is a filter that
 * silently returns the wrong jobs rather than an error anybody sees.
 */
describe('job status filters', () => {
  it('maps every tab to something the API understands', () => {
    expect(JOB_STATUS_BY_FILTER).toEqual({
      All: undefined,
      Draft: 'DRAFT',
      Open: 'OPEN',
      Closed: 'CLOSED',
    });
  });

  it('turns "All" into no filter at all, not a status called All', () => {
    expect(JOB_STATUS_BY_FILTER.All).toBeUndefined();
  });

  it('offers no tab the API cannot answer', () => {
    // "Paused" was one of these. Nothing in the backend can produce it, so a
    // tab for it would always be empty.
    expect(JOB_STATUS_FILTERS).not.toContain('Paused');
    expect(JOB_STATUS_FILTERS).not.toContain('Active');
  });
});
