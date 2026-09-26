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
  | { say: string; note: string }
  | { respond: string }
  | { question: string; number: number; of: number }
  | { done: true; say: string; note: string };

/** How a line the page hands over is to be said: only it, then listen. The
 * same for the opening and the closing — with anything more in the same reply,
 * the model merged the two and said goodbye first. */
const SAY_AND_WAIT = 'Say exactly this and nothing more, then wait for their answer.';

/**
 * The questions, one at a time, and when each was put — in milliseconds into
 * the recording, which is what places each answer under its question.
 * **Only ever forward**: the interviewer cannot go back, skip, or ask one twice.
 *
 * **The moments that must happen are handed over here, not trusted to the
 * interviewer's brief** (the model skipped them when they were only there):
 * the opening — recorded, and is this a good time — before the first
 * question, the budget as its own turn once the salary question is answered,
 * and the closing at the end.
 */
export class QuestionCursor {
  private asked = 0;
  private opened = false;
  // A note on the question just asked, served as its own turn once the
  // candidate has answered it — before the next question.
  private pending: string | null = null;
  private closed = false;
  readonly marks: number[] = [];

  constructor(
    private readonly questions: string[],
    private readonly script: {
      opening?: string;
      closing?: string;
      notes?: Record<string, string>;
    } = {},
  ) {}

  next(atMs: number): NextQuestion {
    if (!this.opened && this.script.opening) {
      this.opened = true;
      return {
        say: this.script.opening,
        note: SAY_AND_WAIT,
      };
    }
    if (this.pending) {
      const respond = this.pending;
      this.pending = null;
      return { respond };
    }
    if (this.asked >= this.questions.length) {
      this.closed = true;
      return {
        done: true,
        say: this.script.closing ?? 'That is all my questions. Thank you for your time.',
        note: SAY_AND_WAIT,
      };
    }
    const index = this.asked;
    this.asked += 1;
    this.marks.push(Math.max(0, Math.round(atMs)));
    this.pending = this.script.notes?.[String(index)] ?? null;
    return { question: this.questions[index], number: this.asked, of: this.questions.length };
  }

  /** Whether the closing has been handed over — until then the interview is
   * not finished, whatever the interviewer thinks. */
  get finished(): boolean {
    return this.closed;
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

/** What the interviewer is told when it tries to end a completed interview
 * before the closing has been handed over. */
export const NOT_FINISHED =
  'The interview is not finished yet. Do not say goodbye. Call next_question now.';

/** A silence this long after the interviewer stops, and it checks in. */
export const SILENCE_MS = 12_000;
/** In a row, before it lets the silence be. */
export const MAX_NUDGES = 2;
/** What it is told to say when the candidate has gone quiet. */
export const SILENCE_INSTRUCTIONS =
  'The candidate has been quiet for a while. In one short, warm sentence, check they can hear you; if you had just asked them something, briefly ask it again. Do not call any tool.';

/** The first reply: the greeting the server wrote, and nothing else. */
export function greetingInstructions(greeting: string): string {
  return `Say exactly this, warmly, and nothing more: "${greeting}"`;
}

/** Said as the call ends, whichever way it ends. */
export const GOODBYE =
  'Say goodbye now in one short sentence: thank them by name and wish them a good day. Nothing else.';
