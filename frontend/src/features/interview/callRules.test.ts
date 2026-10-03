import { describe, expect, it } from 'vitest';
import { CallWatch, clock, recordingType } from './callRules';

/**
 * What the page reads off the call (D21, 2026-10-03), from the call's own
 * events: who is speaking, what she is saying as a caption, and the end of
 * the session. Worth protecting: a new line of hers starts a new caption, and
 * only the session's end ends the call.
 */

describe('CallWatch', () => {
  it('shows what she is saying, a new caption for each line of hers', () => {
    const watch = new CallWatch();

    expect(watch.heard({ type: 'session.output_transcript.delta', delta: 'Hi Priya,' }, 0)).toBe(
      'agent',
    );
    watch.heard({ type: 'session.output_transcript.delta', delta: ' this is Maya.' }, 300);
    expect(watch.caption).toBe('Hi Priya, this is Maya.');

    expect(watch.heard({ type: 'session.input_transcript.delta', delta: 'Hello' }, 900)).toBe(
      'candidate',
    );
    watch.heard({ type: 'session.output_transcript.delta', delta: 'What is your role?' }, 2000);
    expect(watch.caption).toBe('What is your role?');
  });

  it('ends only when the session does', () => {
    const watch = new CallWatch();
    watch.heard({ type: 'session.started' }, 0);
    expect(watch.ending).toBeNull();

    expect(watch.heard({ type: 'session.closed' }, 1000)).toBeNull();
    expect(watch.ending).toBe('completed');
  });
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
