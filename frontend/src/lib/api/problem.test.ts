import { describe, expect, it } from 'vitest';
import { parseProblem } from './problem';

/**
 * The parser's job is to be **total**: it reads whatever came back from the
 * network, and returning `null` is how it says "not one of ours" so the caller
 * can fall back to the status. Anything that makes it throw replaces a useful
 * error with a confusing one, which is why most of these are hostile inputs
 * rather than well-formed ones.
 */

const A_PROBLEM = {
  type: 'about:blank',
  title: 'Request validation failed',
  status: 422,
  detail: 'The maximum salary must be at least the minimum.',
  instance: '/jobs',
  code: 'VALIDATION_ERROR',
  errors: [{ field: 'salaryMaxLpa', message: 'must be at least the minimum salary' }],
  traceId: 'a950024112ee44a2be6147cdcb566e01',
};

describe('parseProblem', () => {
  it('reads what the API actually sends', () => {
    expect(parseProblem(A_PROBLEM)).toEqual({
      title: 'Request validation failed',
      status: 422,
      code: 'VALIDATION_ERROR',
      detail: 'The maximum salary must be at least the minimum.',
      errors: [{ field: 'salaryMaxLpa', message: 'must be at least the minimum salary' }],
      traceId: 'a950024112ee44a2be6147cdcb566e01',
      instance: '/jobs',
    });
  });

  it('keeps the fields the backend leaves out as absent', () => {
    // It strips empty ones, so a 401 arrives with no `errors` and no `detail`
    // is possible too. Neither should become `null` on the way through.
    const parsed = parseProblem({ title: 'Authentication required', status: 401, code: 'X' });

    expect(parsed?.errors).toBeUndefined();
    expect(parsed?.detail).toBeUndefined();
  });

  it.each([
    ['null', null],
    ['a string', 'Gateway Timeout'],
    ['an array', [1, 2]],
    ['an object with no code', { title: 'x', status: 500 }],
    ['a code that is not a string', { code: 500, status: 500 }],
    ['a status that is not a number', { code: 'X', status: '500' }],
  ])('returns null for %s', (_label, body) => {
    expect(parseProblem(body)).toBeNull();
  });

  it('drops field errors that are not the right shape rather than failing', () => {
    // One malformed entry should not cost the caller the message it could still
    // have shown, or turn a 422 into a crash.
    const parsed = parseProblem({
      ...A_PROBLEM,
      errors: [{ field: 'title' }, 'nonsense', null, { field: 'location', message: 'required' }],
    });

    expect(parsed?.errors).toEqual([{ field: 'location', message: 'required' }]);
  });

  it('treats an errors list with nothing usable in it as no field errors', () => {
    expect(parseProblem({ ...A_PROBLEM, errors: ['nonsense'] })?.errors).toBeUndefined();
  });

  it('ignores an errors value that is not a list at all', () => {
    expect(parseProblem({ ...A_PROBLEM, errors: 'oops' })?.errors).toBeUndefined();
  });
});
