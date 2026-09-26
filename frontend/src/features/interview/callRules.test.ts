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

describe('QuestionCursor with its script', () => {
  it('opens with the disclosure, hands the budget over with salary, and closes', () => {
    const cursor = new QuestionCursor(['Role?', 'Salary?'], {
      opening: 'This call is recorded. Is this a good time?',
      closing: 'Any questions for the team?',
      notes: { '1': 'The budget goes up to 10 LPA.' },
    });

    // The opening is not a question: no number, and no mark in the recording.
    expect(cursor.next(500)).toMatchObject({ say: 'This call is recorded. Is this a good time?' });
    expect(cursor.marks).toEqual([]);
    expect(cursor.next(4000)).toEqual({ question: 'Role?', number: 1, of: 2 });
    expect(cursor.next(9000)).toEqual({ question: 'Salary?', number: 2, of: 2 });
    // Once salary is answered, the budget is its own turn, before the close.
    expect(cursor.next(13000)).toEqual({ respond: 'The budget goes up to 10 LPA.' });
    expect(cursor.finished).toBe(false);
    expect(cursor.next(15000)).toMatchObject({ done: true, say: 'Any questions for the team?' });
    expect(cursor.finished).toBe(true);
    expect(cursor.marks).toEqual([4000, 9000]);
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
