/**
 * The parts of the call that are rules rather than plumbing (D21), kept apart
 * from WebRTC so they can be tested.
 */

/** Recording formats in the order they are tried. Chrome and Firefox record
 * Opus in WebM; Safari records AAC in MP4. All three are small at voice bitrates. */
const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];

/** A voice bitrate: five minutes is well under a megabyte. */
export const RECORDING_BITS_PER_SECOND = 24_000;

export function recordingType(isSupported: (type: string) => boolean): string | undefined {
  return RECORDING_TYPES.find((type) => isSupported(type));
}

/** What the page answers the interviewer's `next_question` with. */
export type NextQuestion =
  { question: string; number: number; of: number } | { done: true; message: string };

/**
 * The questions, one at a time, and when each was put — in milliseconds into
 * the recording, which is what places each answer under its question.
 * **Only ever forward**: the interviewer cannot go back, skip, or ask one twice.
 */
export class QuestionCursor {
  private asked = 0;
  readonly marks: number[] = [];

  constructor(private readonly questions: string[]) {}

  next(atMs: number): NextQuestion {
    if (this.asked >= this.questions.length) {
      return { done: true, message: 'There are no more questions. Close the interview.' };
    }
    const question = this.questions[this.asked];
    this.asked += 1;
    this.marks.push(Math.max(0, Math.round(atMs)));
    return { question, number: this.asked, of: this.questions.length };
  }

  /** How many have been put to the candidate so far. */
  get count(): number {
    return this.asked;
  }
}

/** "4:05" — minutes and seconds, as a countdown reads. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

/** What the interviewer is told when the time is up: say goodbye, briefly. */
export const TIME_UP_INSTRUCTIONS =
  'Time is up. In one short sentence, thank the candidate for their time and say the hiring team will be in touch. Do not comment on their answers or how they did, and do not ask anything else.';

/** What the interviewer is told when it asks for the first question before
 * the candidate has answered the greeting. */
export const WAIT_FOR_READY =
  'The candidate has not replied yet. Say nothing more; wait for them to say they are ready, then call next_question.';
