/**
 * The conversation, as rules rather than plumbing (D21), kept apart from
 * WebRTC so it can be tested.
 *
 * **The page drives every turn; the model never answers on its own.** When the
 * model was left to reply by itself and fetch questions through a tool, it
 * spoke twice per turn ("let me think about the next question…", then the
 * question) and the round trips left long silences. Now, each time the
 * candidate finishes, `InterviewFlow` makes **one** request: a short
 * acknowledgement and the exact next line, with the model free, inside that
 * one reply, to repeat a question, steer back from something off topic, or
 * ask one follow-up. What it actually said is read back from its transcript,
 * and only a line that was really said moves the interview on.
 */

/** Recording formats in the order they are tried. Chrome and Firefox record
 * Opus in WebM; Safari records AAC in MP4. All three are small at voice bitrates. */
const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];

/** A voice bitrate: ten minutes is about two megabytes. */
export const RECORDING_BITS_PER_SECOND = 24_000;

export function recordingType(isSupported: (type: string) => boolean): string | undefined {
  return RECORDING_TYPES.find((type) => isSupported(type));
}

/** The session's lines and questions, as the server froze them. */
export interface CallScript {
  greeting: string;
  opening: string;
  questions: string[];
  closing: string;
  /** What to do once a question is answered, by its position: the hike cap,
   * with the salary question. */
  notes: Record<string, string>;
  /** The one gentle counter on salary, when there is a hike cap to hold to. */
  negotiation?: string | null;
  /** What she may say about the role when asked: its title and where the
   * work is, as the HR put them on the opening. */
  roleFacts: string;
  /** Positions in `questions` of the technical ones: each answer gets one
   * follow-up before the next question. */
  technical: number[];
}

/** One reply the page asks the model for. */
export interface Turn {
  instructions: string;
  /** Only the reply after "is this a good time?" may end the call. */
  mayEnd: boolean;
  /** The question this reply asks, by position, told to the server's own line
   * into the call so it can place what the candidate says next under it. Only
   * placement: the server marks every answer on everything that was said. */
  question?: number;
}

// Every reply's own instructions replace the session's, so each carries the
// few words of character it needs.
// Measured live: the model spoke a preamble aloud before its answer ("Let me
// just think about the role and where there might be flexibility.").
// Told only "never praise", it still said "Nice", "Wow, that's a big
// improvement" and "I really enjoyed talking with you" (2026-09-29), so the
// words are named and a neutral alternative given.
const VOICE =
  'You are Maya, a warm, friendly AI interviewer on a short voice call. Talk like a real person: natural, relaxed and brief. English only. Never praise the candidate, their answers or the conversation: no "nice", "great", "wow", "impressive", "solid", "interesting", "thoughtful" or "I enjoyed this"; acknowledge neutrally, like "Okay.", "Got it." or "Thanks, noted." Never say what you are about to do or that you are thinking; just say it.';

// Measured live: asked "what is 2+2?" mid-interview, the model answered "4"
// and moved on. Anything outside the interview is declined, and the same
// question asked again, so the interview only moves when it is answered.
// Every turn that listens to the candidate carries it: measured live on
// 2026-09-29, the salary turns did not, and asked "who is the Prime Minister
// of India?" there, she answered.
const UNRELATED =
  'If they asked you anything unrelated to this interview or the role (general knowledge, maths, news, famous people, which AI model you are, anything else), do not answer it: say kindly that you can only talk about this interview and the role';
const OFF_TOPIC = `${UNRELATED}, and ask your last question again.`;

// Asked "is this remote?", she answers from what the HR put on the opening,
// and only that: anything else about the role would be her guess.
const aboutTheRole = (facts: string) =>
  `If they asked whether the role is remote, hybrid or in the office, where it is, or what it is called, answer briefly from these facts only: ${facts} If they asked anything else about the role, the pay or the next steps, say the hiring team will get back to them on that.`;

// Not "Okay, thanks." every time: a reaction that shows she listened, but a
// few words, not a speech. Measured live: "Got it. Thanks for sharing that.
// Let me respond to what you said. Thanks for the honest take. That's a solid
// reason…", rambling, praise, and her own instructions read out. And no
// verdicts in passing: "a great fit" or "a big jump" tells a candidate
// something the hiring team has not decided.
const REACT =
  'React in a few words, ten at most, like a person who listened, and vary it: not the same words as your last reaction. Never praise or judge an answer, never promise anything, and never talk about what you are doing or about these instructions.';

// What decides a technical answer is whether they did the work, and a first
// answer is often the textbook one. One follow-up on what they said, never a
// hint at what a good answer would be.
const PROBE =
  'Then ask one short follow-up question, under 20 words, about what they just said, that shows how much of it they did themselves: a specific decision, problem or result. If they said they have not done it, ask what they have done that comes closest. One question only, and never hint at an answer.';
// Said as it is if the follow-up reply stalled.
const PROBE_LINE = 'Could you walk me through one specific example of that?';

// "Sorry, can you give me a minute?", she waits, and asks nothing.
const HOLD =
  'If they asked you to wait or hold on, say only "Of course, take your time." and stop.';
const HOLDING = /take your time|no rush|whenever you'?re ready/i;

type Step =
  | { kind: 'greeting' }
  | { kind: 'opening' }
  | { kind: 'question'; index: number }
  | { kind: 'probe'; index: number }
  | { kind: 'budget' }
  | { kind: 'haggle' }
  | { kind: 'closing' }
  | { kind: 'goodbye' };

interface Target {
  /** Where the conversation is once this reply lands. */
  step: Step;
  /** What the reply was meant to say, for a reply that stalls. */
  line: string;
  /** Whether a transcript said it. */
  landed: (transcript: string) => boolean;
  /** Where the conversation is instead, when the reply asked something else
   * that the candidate is now answering (a follow-up). */
  asked?: Step;
  /** Where to go instead when the reply said neither its line nor a question
   * (the budget was within range, or they agreed to it): the closing. */
  otherwise?: Step;
  startedAt: number | null;
}

const saying = (line: string) => (transcript: string) => sounds(transcript, line);
const asks = (transcript: string) => transcript.includes('?');
// The next question in the model's own words: whatever it asked is nearer the
// next question than the last one. A follow-up about the last answer is nearer
// the last one, and stays a follow-up.
const askingNext = (question: string, previous: string) => (transcript: string) => {
  if (sounds(transcript, question)) return true;
  if (!asks(transcript)) return false;
  const asked = lastQuestion(transcript);
  return share(asked, question) > share(asked, previous);
};
// Told to ask the next question and nothing else: any question is it, but
// the last one again (repeated on request, or after an off-topic one).
const askingOnly = (question: string, previous: string) => (transcript: string) =>
  sounds(transcript, question) || (asks(transcript) && !sounds(lastQuestion(transcript), previous));
// The hike cap raised, not the salary question asked again after an off-topic
// one. Said as a percentage since 2026-09-30: the pay band never reaches the
// page, so "budget" and "range" are no longer what she says.
const asksAboutBudget = (transcript: string) =>
  asks(transcript) && /hike|percent|%/i.test(transcript);
const discloses = (transcript: string) =>
  /record/i.test(transcript) && /\bA\.?I\b/.test(transcript);

export class InterviewFlow {
  /** Where the conversation is: the last line the candidate has heard. */
  private step: Step = { kind: 'greeting' };
  private target: Target | null = null;
  /** Where the conversation was before the last line landed, for taking it
   * back if the candidate cut Maya off before hearing it. */
  private before: { step: Step; lastAsked: string } | null = null;
  /** The last thing asked of the candidate, for a check-in after a silence. */
  private lastAsked = '';
  /** They asked Maya to wait: the next reply welcomes them back, and asks
   * the last thing again unless they answered it on their way back. */
  private holding = false;
  /** Replies since the last line landed that asked something of their own
   * instead: a follow-up, a repeat, or a question asked again. */
  private followUps = 0;
  readonly marks: number[] = [];

  constructor(private readonly script: CallScript) {}

  /** The first reply: the greeting, word for word. */
  start(): Turn {
    this.aim({ kind: 'greeting' }, this.script.greeting, saying(this.script.greeting));
    return {
      instructions: `${VOICE} Say exactly: "${this.script.greeting}" Nothing else.`,
      mayEnd: false,
    };
  }

  /** The candidate has finished speaking. What to say next, or null when
   * there is nothing more to say. */
  candidateSpoke(): Turn | null {
    const turn = this.next();
    if (!turn || !this.holding) return turn;
    this.holding = false;
    // "Okay, I'm back." is not an answer: the last thing is asked again, a
    // question of its own that leaves the conversation where it was.
    const again = this.lastAsked ? `, and ask again: "${this.lastAsked}"` : '';
    const back = `The candidate had asked you to wait. If they are only saying they are back, welcome them back in a few words${again} Then stop. Otherwise:`;
    return { ...turn, instructions: turn.instructions.replace(VOICE, `${VOICE} ${back}`) };
  }

  private next(): Turn | null {
    const { questions, notes, closing, opening, negotiation, roleFacts } = this.script;
    const step = this.step;
    switch (step.kind) {
      case 'greeting':
        // The disclosure in her own words, after answering them like a person
        // would, it must be said, so it is checked for, not scripted: both
        // that she is an AI and that the call is recorded. The greeting says
        // "AI" too, but a candidate who says hello over it never hears that
        // (measured live).
        this.aim({ kind: 'opening' }, opening, discloses);
        return {
          instructions: `${VOICE} First answer what they said, like a person would, in a few words: if they said how they are, respond to that ("Glad to hear it."); if they asked how you are, say you are good. Then say, keeping every part of it: "${opening}"`,
          mayEnd: false,
        };
      case 'opening':
        return this.firstQuestion(questions[0]);
      case 'question': {
        const note = notes[String(step.index)];
        if (note) {
          // The budget, in a turn of its own. Measured live: handed the budget
          // and the closing together, the model said both in one breath, and
          // the candidate's counter ("I need 70 LPA") was taken as their
          // question for the team. A reply asking about the budget lands on
          // 'budget'; "Thank you, noted." goes on to the closing.
          this.aim({ kind: 'budget' }, closing, asksAboutBudget, undefined, { kind: 'closing' });
          return {
            instructions: `${VOICE} ${OFF_TOPIC} ${HOLD} Otherwise: ${note} Do not say anything else.`,
            mayEnd: false,
          };
        }
        if (this.script.technical.includes(step.index)) return this.toProbe(step.index);
        return this.onFrom(step.index);
      }
      case 'probe':
        return this.onFrom(step.index);
      case 'budget':
        if (negotiation) {
          // A counter asks a question and lands on 'haggle'; a thank-you for
          // agreeing goes on to the closing.
          this.aim({ kind: 'haggle' }, closing, asks, undefined, { kind: 'closing' });
          return {
            instructions: `${VOICE} ${OFF_TOPIC} ${HOLD} Otherwise: ${negotiation} Do not say anything else.`,
            mayEnd: false,
          };
        }
        return this.settle();
      case 'haggle':
        return this.settle();
      case 'closing':
        this.aim({ kind: 'goodbye' }, '', () => true);
        return {
          instructions: `${VOICE} ${aboutTheRole(roleFacts)} If they said something more about salary, say you have noted it for the team. ${UNRELATED}. If they had no questions, do not mention questions. Then thank them by name and wish them a good day, in one or two short sentences. Ask nothing else.`,
          mayEnd: false,
        };
      default:
        return null;
    }
  }

  /** The model started speaking the reply in flight, the moment its line
   * begins, in milliseconds into the recording. */
  replyStarted(atMs: number): void {
    if (this.target && this.target.startedAt === null) this.target.startedAt = atMs;
  }

  /** What the model actually said. Only a line it really said moves the
   * conversation on; a repeat, a follow-up or a declined off-topic question
   * leaves it where it was.
   *
   * Returns a reply to ask for straight away when this one **stalled**, said
   * neither its line nor anything the candidate could answer ("Okay,
   * thanks." and nothing more, measured live): the candidate would otherwise
   * sit waiting for a question that never came. */
  replySaid(transcript: string): Turn | null {
    const target = this.target;
    if (!target) return null;
    this.target = null;
    if (HOLDING.test(transcript) && !target.landed(transcript)) {
      // Asked to wait: nothing moves until they are back.
      this.holding = true;
      return null;
    }
    if (target.landed(transcript)) {
      this.before = { step: this.step, lastAsked: this.lastAsked };
      this.step = target.step;
      this.followUps = 0;
      // A reply that landed by asking its own question (the budget, the
      // counter) is what the candidate was asked; otherwise it is the line.
      if (target.otherwise) this.lastAsked = lastQuestion(transcript);
      else if (target.line) this.lastAsked = target.line;
      if (target.step.kind === 'question') {
        this.marks[target.step.index] = Math.max(0, Math.round(target.startedAt ?? 0));
      }
      return null;
    }
    if (transcript.includes('?')) {
      // A question of its own: the budget, the counter, a follow-up, or the
      // last question again after an off-topic one. The candidate answers it.
      if (target.asked) this.step = target.asked;
      else this.followUps += 1;
      this.lastAsked = lastQuestion(transcript);
      return null;
    }
    if (target.otherwise) this.aim(target.otherwise, target.line, saying(target.line));
    else this.aim(target.step, target.line, target.landed, target.asked);
    return { instructions: `${VOICE} Now say: "${target.line}" Nothing else.`, mayEnd: false };
  }

  /** The candidate spoke over a reply before it finished. Its line was not
   * heard, so the next turn asks for it again. */
  replyInterrupted(): void {
    this.target = null;
  }

  /** The candidate cut Maya off while her last reply was still playing, it
   * was made in full, but not heard in full. That line is taken back, so the
   * next reply says it again (measured live: asked "can you say that again?",
   * she went straight on to the next question). */
  replyCutOff(): void {
    if (!this.before) return;
    const step = this.step;
    if (step.kind === 'question') delete this.marks[step.index];
    this.step = this.before.step;
    this.lastAsked = this.before.lastAsked;
    this.before = null;
  }

  /** A check-in after a silence: can they hear, and the last line again. */
  checkIn(): Turn {
    if (this.holding) {
      return {
        instructions: `${VOICE} The candidate asked you to wait. In one short sentence, ask gently whether they are ready to continue. Nothing else.`,
        mayEnd: false,
      };
    }
    const again = this.lastAsked ? `, then ask again, briefly: "${this.lastAsked}"` : '';
    return {
      instructions: `${VOICE} The candidate has been quiet. In one short sentence, check they can hear you${again}.`,
      mayEnd: false,
    };
  }

  /** The time is up: a goodbye, nothing else. */
  timeUp(): Turn {
    this.aim({ kind: 'goodbye' }, '', () => true);
    return {
      instructions: `${VOICE} The time is up. In one short sentence, thank them for their time and say the hiring team will be in touch. Do not comment on their answers.`,
      mayEnd: false,
    };
  }

  /** Whether the goodbye has been said: the call can close. */
  get finished(): boolean {
    return this.step.kind === 'goodbye';
  }

  /** How many questions the candidate has actually been asked. */
  get asked(): number {
    return this.marks.filter((mark) => mark !== undefined).length;
  }

  /** The question being answered, by number from 1. */
  get current(): { number: number; of: number; text: string } | null {
    const step = this.step;
    if (step.kind !== 'question' && step.kind !== 'probe') return null;
    return {
      number: step.index + 1,
      of: this.script.questions.length,
      text: this.script.questions[step.index],
    };
  }

  private aim(
    step: Step,
    line: string,
    landed: (transcript: string) => boolean,
    asked?: Step,
    otherwise?: Step,
  ): void {
    this.before = null;
    this.target = { step, line, landed, asked, otherwise, startedAt: null };
  }

  private firstQuestion(question: string): Turn {
    this.aim({ kind: 'question', index: 0 }, question, askingNext(question, this.script.opening));
    return {
      instructions: `${VOICE} ${HOLD} If they said now is not a good time, tell them warmly they can open the same link again later, then call end_interview with reason "not_a_good_time". If they asked you anything unrelated to this interview, say kindly you can only talk about the interview, and ask again if now is a good time. Otherwise say something brief and natural, and ask: "${question}"`,
      mayEnd: true,
      question: 0,
    };
  }

  /** After question `index` is done with: the next one, or the closing. */
  private onFrom(index: number): Turn {
    const { questions } = this.script;
    return questions[index + 1] === undefined
      ? this.toClosing(questions[index])
      : this.toQuestion(index + 1, questions[index]);
  }

  /** One follow-up on a technical answer. It lands on anything that asks
   * something other than the question again: a repeat, for a candidate who
   * asked for one, stays on the question and is probed after. */
  private toProbe(index: number): Turn {
    const question = this.script.questions[index];
    this.aim(
      { kind: 'probe', index },
      PROBE_LINE,
      (transcript) => asks(transcript) && !sounds(transcript, question),
    );
    return {
      instructions: `${VOICE} Your last question was: "${question}". Now look at their reply. ${OFF_TOPIC} If they asked you to repeat it, repeat it more simply and stop. ${HOLD} ${aboutTheRole(this.script.roleFacts)} Otherwise: ${REACT} ${PROBE}`,
      mayEnd: false,
    };
  }

  private toQuestion(index: number, previous: string): Turn {
    const question = this.script.questions[index];
    const mayFollowUp = this.step.kind !== 'probe' && this.followUps === 0;
    // The next question in her own words lands it; a follow-up about the
    // last answer does not. On the last try, told to ask it and nothing
    // else, any new question lands it: never the same question again and
    // again (measured live 2026-10-01: asked three times).
    this.aim(
      { kind: 'question', index },
      question,
      this.followUps >= 2 ? askingOnly(question, previous) : askingNext(question, previous),
    );
    // One follow-up per question, at most: a technical answer has had its
    // probe, and any other has had one once a reply asked something of its
    // own. Measured live 2026-09-29: allowed "if unclear, ask a follow-up" on
    // every turn, she asked six about one index change, and never moved on.
    // Told not to, and still asking: the next question, and nothing else.
    if (this.followUps >= 2) {
      return {
        instructions: `${VOICE} ${UNRELATED}, then ask: "${question}" ${HOLD} Otherwise: ${REACT} Then ask: "${question}" Say nothing else.`,
        mayEnd: false,
        question: index,
      };
    }
    const followUp = mayFollowUp
      ? 'If their answer was unclear, ask one short follow-up about it and stop there.'
      : 'Do not ask anything more about it.';
    return {
      instructions: `${VOICE} Your last question was: "${previous}". Now look at their reply. ${OFF_TOPIC} If they asked you to repeat it, repeat it more simply and stop. ${followUp} ${HOLD} ${aboutTheRole(this.script.roleFacts)} Otherwise: ${REACT} Then ask: "${question}"`,
      mayEnd: false,
      question: index,
    };
  }

  private toClosing(previous: string): Turn {
    const { closing } = this.script;
    this.aim({ kind: 'closing' }, closing, saying(closing));
    return {
      instructions: `${VOICE} Your last question was: "${previous}". ${OFF_TOPIC} If they asked you to repeat it, repeat it more simply and stop. ${HOLD} Otherwise: ${REACT} Then say: "${closing}"`,
      mayEnd: false,
    };
  }

  /** Their last word on salary, accepted: noted for the team, then the close. */
  private settle(): Turn {
    const { closing } = this.script;
    this.aim({ kind: 'closing' }, closing, saying(closing));
    return {
      // Declined without asking about salary again: this is the last word on it.
      instructions: `${VOICE} ${UNRELATED}, then say: "${closing}" Otherwise: accept whatever they said about salary, warmly and respectfully, and say you will share it with the hiring team. Never argue or ask again. Then say: "${closing}"`,
      mayEnd: false,
    };
  }
}

/** How much of a line's longer words a transcript says, from 0 to 1, in any
 * order. Looked for in the transcript run together, so "TestLabs" says "Test
 * Labs" (measured live 2026-10-01: a company name written one way and spoken
 * the other failed the match, and the question was asked three times). */
function share(transcript: string, line: string): number {
  const words = (text: string) =>
    text
      .toLowerCase()
      .replace(/[^a-z0-9 ]/g, ' ')
      .split(/\s+/)
      .filter((word) => word.length > 3);
  const heard = transcript.toLowerCase().replace(/[^a-z0-9]/g, '');
  const wanted = words(line);
  if (wanted.length === 0) return 1;
  return wanted.filter((word) => heard.includes(word)).length / wanted.length;
}

/** Whether a transcript says a line: most of its longer words, in any order,
 * loose enough for "Could you tell me" against "Can you tell me". */
export function sounds(transcript: string, line: string): boolean {
  return share(transcript, line) >= 0.6;
}

/** The question at the end of a reply, without what came before it, for
 * asking it again after a silence. */
function lastQuestion(transcript: string): string {
  const sentences = transcript.match(/[^.!?]+[.!?]+/g) ?? [transcript];
  return (sentences.filter((sentence) => sentence.includes('?')).pop() ?? transcript).trim();
}

/** "4:05", minutes and seconds, as a countdown reads. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

/** A silence this long after Maya stops, and she checks in. */
export const SILENCE_MS = 12_000;
/** In a row, before she lets the silence be. */
export const MAX_NUDGES = 2;
