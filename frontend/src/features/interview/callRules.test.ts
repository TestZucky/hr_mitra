import { describe, expect, it } from 'vitest';
import { CallTracker, clock, recordingType } from './callRules';

/**
 * What the page reads off the call (D21, 2026-10-01), from the server's tags
 * on each reply only. Worth protecting: each question is marked once, where
 * her voice begins, even when it is asked again; and the call ends the way
 * the server says, never on the AI's own say-so.
 */

describe('CallTracker', () => {
  it('marks each question once, where her voice begins', () => {
    const tracker = new CallTracker(2);

    tracker.replying({});
    tracker.speaking(1000);
    expect(tracker.current).toBeNull();

    tracker.replying({ question: '1', text: 'What do you do?' });
    tracker.speaking(4200);
    tracker.speaking(5000);
    expect(tracker.current).toEqual({ number: 1, of: 2, text: 'What do you do?' });
    // Asked again when it went unsaid: still the one question.
    tracker.replying({ question: '1', text: 'What do you do?' });
    tracker.speaking(6000);

    tracker.replying({ question: '2', text: 'Notice period?' });
    tracker.speaking(9000);
    expect(tracker.marks).toEqual([4200, 9000]);
    expect(tracker.asked).toBe(2);

    // Gone back to before the closing, unanswered (2026-10-03): shown again,
    // never marked again.
    tracker.replying({ question: '1', text: 'What do you do?' });
    tracker.speaking(12000);
    expect(tracker.current?.number).toBe(1);
    expect(tracker.marks).toEqual([4200, 9000]);
  });

  it('ends the way she says on a simple call, when she hangs up', () => {
    const done = new CallTracker(2);
    done.replied([{ type: 'message' }]);
    expect(done.ending).toBeNull();
    done.replied([
      { type: 'message' },
      { type: 'function_call', name: 'end_call', arguments: '{"reason":"completed"}' },
    ]);
    expect(done.ending).toBe('completed');

    const later = new CallTracker(2);
    later.replied([
      { type: 'function_call', name: 'end_call', arguments: '{"reason":"not_a_good_time"}' },
    ]);
    expect(later.ending).toBe('paused');
  });

  it('ends the way the server tags the goodbye', () => {
    const later = new CallTracker(2);
    later.replying({ ending: 'paused' });
    expect(later.ending).toBe('paused');

    const done = new CallTracker(2);
    done.replying(undefined);
    expect(done.ending).toBeNull();
    done.replying({ ending: 'completed' });
    expect(done.ending).toBe('completed');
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
