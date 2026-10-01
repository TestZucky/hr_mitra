import { describe, expect, it } from 'vitest';
import { InterviewFlow, clock, recordingType, sounds } from './callRules';

/**
 * The conversation the page drives (D21). Worth protecting: one reply per
 * candidate turn with the exact next line; only a line that was really said
 * moves the interview on; the budget and the closing each get their turn; and
 * a reply the candidate talked over is asked for again.
 */

const SCRIPT = {
  greeting: 'Hi Rahul, this is Maya from Northwind. How are you doing today?',
  opening:
    "Just so you know, I'm an AI assistant, and this call is recorded. Is this a good time to talk?",
  questions: ['Could you tell me about your current role?', 'What is your salary expectation?'],
  closing: "That's all my questions. Do you have any questions for the team?",
  notes: { '1': 'This role can offer up to about a 30% hike. If more, say so once and stop.' },
  negotiation: 'If they declined, negotiate once, gently, towards a 30% hike.',
  roleFacts: 'The role is Flask Developer. It is hybrid, based in Pune, India.',
  technical: [] as number[],
};

function through(flow: InterviewFlow, reply: string, at = 0): void {
  flow.replyStarted(at);
  flow.replySaid(reply);
}

describe('InterviewFlow', () => {
  it('greets, discloses, asks each question once, raises the budget, and closes', () => {
    const flow = new InterviewFlow(SCRIPT);

    expect(flow.start().instructions).toContain(SCRIPT.greeting);
    through(flow, SCRIPT.greeting);

    const opening = flow.candidateSpoke();
    expect(opening?.instructions).toContain(SCRIPT.opening);
    through(flow, `Glad to hear it. ${SCRIPT.opening}`);

    // Only the reply after "good time?" may end the call.
    const first = flow.candidateSpoke();
    expect(first?.mayEnd).toBe(true);
    expect(first?.instructions).toContain(SCRIPT.questions[0]);
    through(flow, `Great. Can you tell me about your current role?`, 4200);
    expect(flow.current).toEqual({ number: 1, of: 2, text: SCRIPT.questions[0] });

    const second = flow.candidateSpoke();
    expect(second?.mayEnd).toBe(false);
    // Each question's reply says which it asks, for the server's line into
    // the call to place the answer under; the greeting and opening say none.
    expect([opening?.question, first?.question, second?.question]).toEqual([undefined, 0, 1]);
    // Asked mid-call about the role, she may answer from the facts, and
    // only those.
    expect(second?.instructions).toContain(SCRIPT.roleFacts);
    through(flow, `Thank you. ${SCRIPT.questions[1]}`, 9000);

    // Salary answered: the budget note, in its own reply.
    const budget = flow.candidateSpoke();
    expect(budget?.instructions).toContain('30% hike');
    through(flow, 'We can offer up to around a 30% hike on your current salary. Would that work?');

    // They agree: a thank-you, which says no closing and asks nothing, so the
    // closing follows straight away, on its own.
    expect(flow.candidateSpoke()?.instructions).toContain('negotiate once');
    flow.replyStarted(0);
    const closing = flow.replySaid('Thank you, I will note that for the team.');
    expect(closing?.instructions).toContain(SCRIPT.closing);
    through(flow, SCRIPT.closing);

    // Asked at the end whether it is remote, she answers from the opening.
    const goodbye = flow.candidateSpoke();
    expect(goodbye?.instructions).toContain('thank them by name');
    expect(goodbye?.instructions).toContain(SCRIPT.roleFacts);
    through(flow, 'Thank you, Rahul, have a good day.');
    expect(flow.finished).toBe(true);
    expect(flow.marks).toEqual([4200, 9000]);
  });

  it('follows up each technical answer once, then moves on', () => {
    const flow = new InterviewFlow({ ...SCRIPT, technical: [0] });
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0], 1000);

    // Their answer: a follow-up on it, not the next question.
    const probe = flow.candidateSpoke();
    expect(probe?.instructions).toContain('follow-up question');
    expect(probe?.instructions).not.toContain(SCRIPT.questions[1]);
    expect(probe?.question).toBeUndefined();

    // Asked to repeat, she repeats: still the question, and probed after.
    through(flow, 'Sure. Could you tell me about your current role?');
    expect(flow.candidateSpoke()?.instructions).toContain('follow-up question');

    through(flow, 'Got it. What was the hardest decision you made there?');
    expect(flow.current?.number).toBe(1);

    // Their answer to the follow-up: the next question.
    const next = flow.candidateSpoke();
    expect(next?.instructions).toContain(SCRIPT.questions[1]);
    expect(next?.question).toBe(1);
  });

  it('asks no more follow-ups after the one on a technical answer, and then moves on', () => {
    // Measured live 2026-09-29: "if unclear, ask a follow-up" on every turn
    // gave six follow-ups on one question.
    const flow = new InterviewFlow({ ...SCRIPT, technical: [0] });
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0], 1000);
    flow.candidateSpoke();
    through(flow, 'Got it. What was the hardest decision you made there?');

    // The probe has been asked: no further follow-up is offered.
    const next = flow.candidateSpoke();
    expect(next?.instructions).toContain('Do not ask anything more about it.');
    expect(next?.instructions).not.toContain('ask one short follow-up');

    // She asks one anyway, twice: the next question, and nothing else.
    through(flow, 'Okay, but which decision exactly?');
    flow.candidateSpoke();
    through(flow, 'And why that one?');
    const forced = flow.candidateSpoke();
    expect(forced?.instructions).toContain(`ask: "${SCRIPT.questions[1]}" Say nothing else.`);
    expect(forced?.instructions).toContain('do not answer it');
    expect(forced?.question).toBe(1);
  });

  it('asks for the follow-up word for word when the reply stalls', () => {
    const flow = new InterviewFlow({ ...SCRIPT, technical: [0] });
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0]);
    flow.candidateSpoke();

    flow.replyStarted(0);
    const again = flow.replySaid('Okay, thanks.');

    expect(again?.instructions).toContain('one specific example');
  });

  it('stays on a question the model repeated or followed up instead of moving on', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0], 3000);

    flow.candidateSpoke();
    // Not the next question: a follow-up. The interview has not moved on.
    through(flow, 'Could you say a little more about the tools you use?', 8000);
    expect(flow.current?.number).toBe(1);
    expect(flow.asked).toBe(1);

    // The candidate answers the follow-up, and the next question is asked again.
    expect(flow.candidateSpoke()?.instructions).toContain(SCRIPT.questions[1]);
  });

  it('carries straight on when a reply said neither its line nor a question', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();

    flow.replyStarted(3000);
    const stalled = flow.replySaid('Okay, thanks.');

    expect(stalled?.instructions).toContain(SCRIPT.questions[0]);
    // And that follow-on reply, said properly, lands the question.
    through(flow, SCRIPT.questions[0], 4500);
    expect(flow.marks).toEqual([4500]);
  });

  it('takes back a line the candidate cut off while it was still playing', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);

    // "Sorry, can you say that again?" over the disclosure.
    flow.replyCutOff();

    expect(flow.candidateSpoke()?.instructions).toContain(SCRIPT.opening);
  });

  it('asks again for a line the candidate talked over', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    flow.replyInterrupted();

    // The disclosure was never heard, so it comes round again.
    expect(flow.candidateSpoke()?.instructions).toContain(SCRIPT.opening);
  });

  it('takes the next question in her own words, so it is never asked three times', () => {
    // Measured live 2026-10-01: "What do you know about Test Labs, and why
    // would you like to join?" said as "TestLabs" and reworded failed the
    // word match, and the same question was asked three times.
    const company = 'What do you know about Test Labs, and why would you like to join?';
    const flow = new InterviewFlow({
      ...SCRIPT,
      questions: [SCRIPT.questions[0], company, 'What is your notice period?'],
      notes: {},
    });
    flow.start();
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0]);

    flow.candidateSpoke();
    through(flow, 'Got it. So, what drew you to TestLabs, and what do you know about us?');
    expect(flow.current?.text).toBe(company);

    // Reworded further still, it is still nearer the next question than a
    // follow-up on the last answer.
    const next = flow.candidateSpoke();
    expect(next?.question).toBe(2);
    through(flow, 'Thanks. How soon could you start, what notice do you have?');
    expect(flow.current?.text).toBe('What is your notice period?');
  });

  it('on the last try, any new question is the next one, but not the last one again', () => {
    const flow = new InterviewFlow({ ...SCRIPT, notes: {} });
    flow.start();
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);
    flow.candidateSpoke();
    through(flow, SCRIPT.questions[0]);
    flow.candidateSpoke();
    through(flow, 'Which team was that in?');
    flow.candidateSpoke();
    through(flow, 'And how big was it?');

    const forced = flow.candidateSpoke();
    expect(forced?.instructions).toContain('Say nothing else.');
    through(flow, 'Sure. Could you tell me about your current role again?');
    expect(flow.current?.text).toBe(SCRIPT.questions[0]);

    flow.candidateSpoke();
    through(flow, 'Okay. And what are you hoping to earn?');
    expect(flow.current?.text).toBe(SCRIPT.questions[1]);
  });

  it('checks in after a silence with the last thing asked', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(flow, SCRIPT.opening);

    expect(flow.checkIn().instructions).toContain(SCRIPT.opening);
  });
});

describe('InterviewFlow, like a real conversation', () => {
  function atFirstQuestion(): InterviewFlow {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    through(
      flow,
      'I am well, thanks! As an AI, I should mention this call is being recorded. Is now okay?',
    );
    flow.candidateSpoke();
    through(flow, `Great. ${SCRIPT.questions[0]}`, 3000);
    return flow;
  }

  it('takes the disclosure in her own words, as long as the recording is mentioned', () => {
    const flow = atFirstQuestion();
    expect(flow.current?.number).toBe(1);
  });

  it('allows one clarifying follow-up on any other answer, and only one', () => {
    const flow = atFirstQuestion();

    expect(flow.candidateSpoke()?.instructions).toContain('ask one short follow-up');
    through(flow, 'Sorry, which team is that?');

    expect(flow.candidateSpoke()?.instructions).toContain('Do not ask anything more about it.');
  });

  it('never moves on past an off-topic question, it asks the same question again', () => {
    const flow = atFirstQuestion();

    // "What is 2 + 2?", declined, and the role question asked again.
    const turn = flow.candidateSpoke();
    expect(turn?.instructions).toContain('do not answer it');
    through(flow, `I can only talk about this interview. ${SCRIPT.questions[0]}`, 7000);

    expect(flow.current?.number).toBe(1);
    expect(flow.asked).toBe(1);
  });

  it('discloses that she is an AI after the greeting, even if the greeting was heard', () => {
    const flow = new InterviewFlow(SCRIPT);
    through(flow, SCRIPT.greeting);
    flow.candidateSpoke();
    // The recording mentioned but not the AI: not yet disclosed.
    through(flow, 'This call is recorded. Is now a good time?');
    expect(flow.candidateSpoke()?.instructions).toContain(SCRIPT.opening);
  });

  it('keeps the budget apart from the closing, and closes after an expectation within it', () => {
    const flow = atFirstQuestion();
    flow.candidateSpoke();
    through(flow, `Got it. ${SCRIPT.questions[1]}`, 9000);

    const budget = flow.candidateSpoke();
    expect(budget?.instructions).not.toContain(SCRIPT.closing);
    // Within the budget: "Thank you, noted.", and then the closing, alone.
    flow.replyStarted(0);
    const closing = flow.replySaid('Thank you, noted.');
    expect(closing?.instructions).toContain(SCRIPT.closing);
    through(flow, SCRIPT.closing);
    expect(flow.candidateSpoke()?.instructions).toContain('thank them by name');
  });

  it('waits when asked to hold on, then asks the same question again', () => {
    const flow = atFirstQuestion();

    // "Sorry, give me a minute."
    flow.candidateSpoke();
    flow.replyStarted(5000);
    expect(flow.replySaid('Of course, take your time.')).toBeNull();

    // "Okay, I'm back.", not an answer: the question comes again, and the
    // interview stays on it.
    expect(flow.candidateSpoke()?.instructions).toContain(
      `welcome them back in a few words, and ask again: "${SCRIPT.questions[0]}"`,
    );
    through(flow, `Welcome back. ${SCRIPT.questions[0]}`, 20000);
    expect(flow.current?.number).toBe(1);
    expect(flow.asked).toBe(1);
    // Their answer then moves it on as usual.
    expect(flow.candidateSpoke()?.instructions).toContain(SCRIPT.questions[1]);
  });

  it('negotiates salary once, then accepts whatever they say', () => {
    const flow = atFirstQuestion();
    flow.candidateSpoke();
    through(flow, `Got it. ${SCRIPT.questions[1]}`, 9000);

    flow.candidateSpoke();
    through(flow, 'We can offer up to around a 30% hike on that. Would that work for you?');
    // They decline: one gentle counter.
    expect(flow.candidateSpoke()?.instructions).toContain('negotiate once');
    through(flow, 'The role has real room to grow. Could you consider closer to a 30% hike?');
    // They decline again: accepted, noted, and on to the close. No third round.
    const settle = flow.candidateSpoke();
    expect(settle?.instructions).toContain('Never argue');
    expect(settle?.instructions).toContain(SCRIPT.closing);
  });

  it('declines an off-topic question in the salary turns and after the closing', () => {
    const flow = atFirstQuestion();
    flow.candidateSpoke();
    through(flow, `Got it. ${SCRIPT.questions[1]}`, 9000);
    flow.candidateSpoke();
    through(flow, 'We can offer up to around a 30% hike on that. Would that work for you?');

    // Measured live: "Who is the Prime Minister of India?" here was answered.
    const counter = flow.candidateSpoke();
    expect(counter?.instructions).toContain('do not answer it');
    through(flow, 'The role has real room to grow. Could you consider closer to a 30% hike?');

    const settle = flow.candidateSpoke();
    expect(settle?.instructions).toContain('do not answer it');
    expect(settle?.instructions).toContain(SCRIPT.closing);
    through(flow, `Thank you, noted. ${SCRIPT.closing}`);

    // "Which AI model are you?" after the closing: declined as well.
    expect(flow.candidateSpoke()?.instructions).toContain('do not answer it');
  });
});

describe('sounds', () => {
  it('hears a line said in slightly different words, and not a different line', () => {
    expect(sounds('Great. Can you tell me about your current role?', SCRIPT.questions[0])).toBe(
      true,
    );
    expect(sounds('What tools do you use?', SCRIPT.questions[0])).toBe(false);
  });

  it('hears a name written one way and said run together', () => {
    expect(
      sounds(
        'What do you know about TestLabs, and why would you like to join?',
        'What do you know about Test Labs, and why would you like to join?',
      ),
    ).toBe(true);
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
