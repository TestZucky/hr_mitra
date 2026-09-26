import { describe, expect, it } from 'vitest';
import { experienceText } from './constants';

describe('experienceText', () => {
  it('writes a range that no fixed band would have held', () => {
    expect(experienceText('2', '4')).toBe('2-4 years');
  });

  it('leaves the field out when nothing is asked for', () => {
    expect(experienceText('', '')).toBeUndefined();
    expect(experienceText('0', '')).toBeUndefined();
  });

  it('reads an open end the way an HR would write it', () => {
    expect(experienceText('5', '')).toBe('5+ years');
    expect(experienceText('', '3')).toBe('Up to 3 years');
    expect(experienceText('0', '1')).toBe('Up to 1 year');
  });

  it('calls no experience at all a fresher, and one number one number', () => {
    expect(experienceText('0', '0')).toBe('Fresher');
    expect(experienceText('3', '3')).toBe('3 years');
  });
});
