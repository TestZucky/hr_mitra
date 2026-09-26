import { describe, expect, it } from 'vitest';
import { QuestionCursor, clock, recordingType } from './callRules';

describe('QuestionCursor', () => {
  it('hands out the questions in order, once each, and marks when each was put', () => {
    const cursor = new QuestionCursor(['First?', 'Second?']);

    expect(cursor.next(1200.4)).toEqual({ question: 'First?', number: 1, of: 2 });
    expect(cursor.next(9000)).toEqual({ question: 'Second?', number: 2, of: 2 });
    // The interviewer asking for more gets told to close, not a question twice.
    expect(cursor.next(12000)).toMatchObject({ done: true });
    expect(cursor.marks).toEqual([1200, 9000]);
    expect(cursor.count).toBe(2);
  });
});

describe('clock', () => {
  it('counts down in minutes and seconds, and never below zero', () => {
    expect(clock(300)).toBe('5:00');
    expect(clock(65)).toBe('1:05');
    expect(clock(-3)).toBe('0:00');
  });
});

describe('recordingType', () => {
  it('prefers Opus in WebM, and falls back to what Safari records', () => {
    expect(recordingType(() => true)).toBe('audio/webm;codecs=opus');
    expect(recordingType((type) => type === 'audio/mp4')).toBe('audio/mp4');
  });
});
