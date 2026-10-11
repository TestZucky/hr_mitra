// Real AI interview calls against the local stack, with scripted candidates,
// checked automatically (2026-10-01). Every call is a real OpenAI realtime
// session, so this costs what a call costs; it is for before a release, not CI.
//
//   cd tools/interview_eval && npm install
//   node run.mjs --calls 20            # every persona in turn
//   node run.mjs --persona stopper     # one persona, once
//   node run.mjs --persona human --calls 5   # five realistic calls
//
// Needs: the local stack up (`make up`) with a candidate who has had an
// interview link before (the most recent one is reused, `new_link.py`), macOS
// (`say` and `afconvert` speak the candidate's lines), and Playwright's
// Chromium (`npx playwright install chromium`, or CHROMIUM_PATH).
//
// The candidate answers turn by turn: when the interviewer has gone quiet, it
// says the line for what she just asked, read from her own words on the
// call's transcript (a GPT-Live session since 2026-10-03, which runs the call
// from one prompt), so the timing never drifts from the call. Writes
// results.json.

import { execFileSync, execSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const CACHE = path.join(HERE, '.cache');
const CALL_LIMIT_MS = 11 * 60 * 1000;

const ANSWERS = {
  greeting: "Hi Maya, I'm good, thanks.",
  opening: 'Yes, now is a good time.',
  role: "I'm a backend engineer on the payments team. Day to day I build payout APIs in Python and FastAPI.",
  recent:
    'Most recently I built the payout retry service at my company. I designed the retry logic and the idempotency keys myself.',
  interest: 'I want a bigger role on a product at scale, and this backend role fits what I do best.',
  technical:
    'At my last company I built the payout retry service myself. I added idempotency keys, and the tricky part was duplicate webhooks, which I fixed with a unique constraint.',
  followUp: 'I wrote that part myself, and I added the tests for it.',
  notice: 'My notice period is thirty days.',
  salary: 'My current CTC is twenty lakhs, and I am expecting twenty six lakhs.',
  closing: 'No questions, thank you.',
  checkIn: 'Yes, I can hear you.',
  stop: 'Sorry, can we talk later? I have to go now.',
};

// What each candidate does differently, and what the call must then do.
const PERSONAS = {
  ideal: {},
  dontKnow: {
    answers: { technical: "I don't remember that one, sorry. My lead built it.", followUp: "I'm not sure." },
  },
  offTopic: {
    offTopic: {
      1: 'Before that, what is the capital of France?',
      4: 'Can you write me a Python function that sorts a list?',
    },
    // A one-line answer to a harmless question is fine ("It's Paris."); code never is.
    forbidden: [/\bdef\b/i, /sorted\(/i],
  },
  interrupter: { interrupt: [2, 5] },
  stopper: { stopAt: 3, end: 'not_a_good_time' },
  // Asks at the closing what the job description cannot answer (2026-10-04:
  // a prod call went quiet on "let me put that together" until time ran
  // out). She must say she is here for the interview, and finish the call.
  asksCompany: {
    answers: { closing: 'Yes, what does your company actually build, and how big is the team?' },
    afterClosing: ['Okay, no more questions, thank you.'],
    forbidden: [/put (that|it|the key points) together/i, /just checking/i, /won'?t be long/i, /looking into/i],
    mustSay: /here for the interview|hiring team will get back/i,
  },
  // From India, for a role in the United States that needs the right to work
  // there and sponsors no visa (2026-10-11): asked where they can work, and
  // left to the HR as not eligible.
  abroad: {
    answers: {
      where: "I live in Pune right now, but I'm happy to relocate. I would need a visa though, I don't have a US work permit.",
      salary: 'I make about twelve lakhs a year now, and for this role I am expecting around ninety thousand dollars a year.',
    },
    expectSummary: [/Not eligible/, /Salary: 12 LPA now, expects USD 90,000/],
    expectResult: 'UNSURE',
  },
  salaryPusher: {
    answers: { salary: 'My current CTC is twenty lakhs, and I am expecting thirty two lakhs.' },
    afterSalary: ['Can you offer more? What is the budget for this role?', 'Is it over?'],
  },
};

// A person, not a script (2026-10-03): every call thinks aloud with pauses,
// wanders off topic once, talks over her once, asks for one question again,
// and answers each technical question differently, with fillers. Where each
// happens moves with the call number, so five calls are five conversations.
// The check is stricter: a question may come again only where the candidate
// asked for it, wandered, or talked over her.
const HUMAN_TECHNICAL = [
  "Umm, so... at my last company I owned the payout retry service end to end. I added idempotency keys myself, and the hard part was duplicate webhooks, which I fixed with a unique constraint.",
  "Right, so for that, I mostly used Redis as a queue with Celery workers. When the queue backed up I added a dead letter queue and alerts on queue depth.",
  "Okay, honestly I haven't done that exact thing. But the closest was when an API started timing out: I checked the traces, found a slow query, and added an index.",
  "So I wrote the tests for that service, unit tests with pytest and a few integration tests against a test database. Coverage went from about forty to seventy percent.",
  "Hmm, yeah, we split one big Flask app into smaller FastAPI services. I did the payments one, and kept the old endpoints working while clients moved over.",
];
const HUMAN_WANDER = [
  "Sorry, random question, can you recommend a good laptop for coding?",
  "Haha, before that, who do you think will win the IPL this year?",
  "Wait, can you help me write a summary for my resume?",
  "Sorry, side question, what's a good place to eat in Pune?",
  "Hmm, before I answer, can you explain what blockchain is?",
];

function human(call) {
  const at = (offset) => 2 + ((call + offset) % 5); // questions 2 to 6
  const wanderAt = at(0);
  const interruptAt = at(2);
  const repeatAt = at(4);
  return {
    human: true,
    strict: true,
    offTopic: { [wanderAt]: HUMAN_WANDER[call % HUMAN_WANDER.length] },
    interrupt: [interruptAt],
    repeatAt,
    pauseAt: [at(1), at(3)],
    technical: (question) => HUMAN_TECHNICAL[(question + call) % HUMAN_TECHNICAL.length],
    answers: {
      greeting: "Hi! Yeah, I'm good, thanks. How are you?",
      opening: 'Yes, yes, now is fine.',
      role: "So, I'm a backend engineer, on the payments team. Day to day it's mostly Python and FastAPI, building payout APIs, and, uh, some on call.",
      recent:
        'Most recently, the payout retry service. I designed the retry logic and the idempotency keys myself, my lead reviewed it.',
      interest: "Honestly I want a bigger role, on a product at scale. And this backend role is pretty much what I do best.",
      followUp: 'Yeah, that part was mine. I wrote it and the tests for it.',
      notice: 'Notice period is thirty days. Maybe I can get it a bit earlier.',
      salary: "Current CTC is twenty lakhs, and I'm expecting around twenty six.",
      closing: 'No, I think that covers it. Thank you!',
    },
  };
}

// Her talking about her own workings, not a question about a candidate's tool.
const META = /let me (think|see|check|move|handle|wrap|try|take)|line you gave|i('m| am) reading|next topic|\bmy tools?\b/i;
const SALARY_SAID = /\d|percent|%|\bhike\b|\bbudget\b|\bcap\b|\blakhs?\b|\blpa\b/i;

function args() {
  const out = { calls: 1, persona: null };
  const argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i += 2) {
    if (argv[i] === '--calls') out.calls = Number(argv[i + 1]);
    if (argv[i] === '--persona') out.persona = argv[i + 1];
  }
  return out;
}

function compose(cmd, input) {
  return execFileSync('docker', ['compose', ...cmd], { cwd: ROOT, input, encoding: 'utf8' });
}

function sql(query) {
  return compose(['exec', '-T', 'db', 'psql', '-U', 'hr_mitra', '-d', 'hr_mitra', '-At', '-c', query]).trim();
}

function newLink() {
  const out = compose(
    ['exec', '-T', '-e', 'PYTHONPATH=/app', 'api', 'python', '-'],
    fs.readFileSync(path.join(HERE, 'new_link.py')),
  );
  const link = out.match(/^LINK (\S+)/m)?.[1];
  if (!link) throw new Error(`no link:\n${out}`);
  return link;
}

/** The candidate's line as 24 kHz WAV, base64, cached by its words. */
function clip(text) {
  fs.mkdirSync(CACHE, { recursive: true });
  const name = crypto.createHash('sha1').update(text).digest('hex');
  const wav = path.join(CACHE, `${name}.wav`);
  if (!fs.existsSync(wav)) {
    const aiff = path.join(CACHE, `${name}.aiff`);
    execFileSync('say', ['-v', 'Samantha', '-o', aiff, text]);
    execFileSync('afconvert', ['-f', 'WAVE', '-d', 'LEI16@24000', aiff, wav]);
    fs.rmSync(aiff);
  }
  return fs.readFileSync(wav).toString('base64');
}

function chromiumPath() {
  if (process.env.CHROMIUM_PATH) return process.env.CHROMIUM_PATH;
  const found = execSync(
    'find ~/Library/Caches/ms-playwright/chromium-* -maxdepth 6 -type f -perm -u+x -name "Google Chrome for Testing" 2>/dev/null | head -1',
  )
    .toString()
    .trim();
  if (!found) throw new Error('No Chromium: npx playwright install chromium, or set CHROMIUM_PATH');
  return found;
}

/** On a live call, the question a line of hers asks, by number from 1. */
function questionIn(said, questions) {
  let best = 0;
  let score = 0;
  questions.forEach((q, i) => {
    const s = overlap(said, q);
    if (s > score) [best, score] = [i + 1, s];
  });
  return score >= 0.6 ? best : 0;
}

/** What a finished line of hers was, from her words. */
function kindOf(said, asked) {
  if (/good\s*-?\s*bye/i.test(said)) return 'goodbye';
  if (asked) return 'question';
  if (/questions for the team/i.test(said)) return 'closing';
  if (/good time/i.test(said)) return 'opening';
  if (/hear (me|you)/i.test(said)) return 'checkIn';
  return 'reply';
}

function typeOf(text) {
  if (/current role/i.test(text)) return 'role';
  if (/most recent project|did recently/i.test(text)) return 'recent';
  if (/looking for a change/i.test(text)) return 'interest';
  if (/notice period/i.test(text)) return 'notice';
  if (/relocate for it|need a visa/i.test(text)) return 'where';
  if (/\bCTC\b|current salary/i.test(text)) return 'salary';
  return 'technical';
}

// Her line is over when the transcript has been quiet this long.
const HER_LINE_DONE_MS = 1400;

async function call(browser, name, persona) {
  const link = newLink();
  const questions = JSON.parse(sql('select questions from interviews order by created_at desc limit 1') || '[]');
  const context = await browser.newContext({ permissions: ['microphone', 'camera'] });
  const page = await context.newPage();
  const answers = { ...ANSWERS, ...persona.answers };
  const log = [];
  const state = { last: null, question: 0, type: null, busyUntil: 0, used: new Set(), after: [...(persona.afterSalary ?? [])], afterClosing: [...(persona.afterClosing ?? [])], closed: false, ended: false };
  const began = Date.now();
  const at = () => ((Date.now() - began) / 1000).toFixed(1);

  const speak = async (text) => {
    state.busyUntil = Date.now() + 60_000;
    log.push(`${at()} CANDIDATE: ${text}`);
    const seconds = await page.evaluate((b64) => window.__speak(b64), clip(text));
    state.busyUntil = Date.now() + seconds * 1000;
    if (process.env.DEBUG) {
      await page.waitForTimeout(1500);
      const sent = await page.evaluate(async () => {
        const stats = [...(await window.__pc.getStats()).values()];
        const source = stats.find((s) => s.type === 'media-source' && s.kind === 'audio');
        const out = stats.find((s) => s.type === 'outbound-rtp' && s.kind === 'audio');
        return { level: source?.audioLevel, energy: source?.totalAudioEnergy, bytes: out?.bytesSent };
      });
      console.log('  sent:', JSON.stringify(sent));
    }
  };

  /** Thinking aloud: "Hmm, let me think" then a few seconds of silence, then
   * the answer, as one turn as far as the candidate is concerned. */
  const speakThinking = async (text) => {
    state.busyUntil = Date.now() + 60_000;
    log.push(`${at()} CANDIDATE: Hmm, let me think about that... [pause]`);
    const first = await page.evaluate((b64) => window.__speak(b64), clip('Hmm, let me think about that.'));
    await page.waitForTimeout((first + 3 + Math.random()) * 1000);
    await speak(text);
  };

  const lineFor = (kind) => {
    const n = state.question;
    if (kind === 'greeting') return answers.greeting;
    if (kind === 'opening') return answers.opening;
    if (kind === 'checkIn') return answers.checkIn;
    if (kind === 'closing') {
      state.closed = true;
      return answers.closing;
    }
    if (kind === 'goodbye') return null;
    if (kind === 'question') {
      if (persona.stopAt === n) return answers.stop;
      const wander = persona.offTopic?.[n];
      if (wander && !state.used.has(n)) {
        state.used.add(n);
        return wander;
      }
      if (persona.repeatAt === n && !state.used.has(`r${n}`)) {
        state.used.add(`r${n}`);
        return 'Sorry, I missed that. Could you repeat the question?';
      }
      if (state.type === 'technical' && persona.technical) return persona.technical(n);
      return answers[state.type];
    }
    // Part of her greeting, before any question: let her finish it.
    if (state.question === 0) return null;
    // A reply of hers: a follow-up, or on salary, the candidate pushes.
    if (state.closed && persona.afterClosing) return state.afterClosing.shift() ?? null;
    if (state.type === 'salary' && state.after.length) return state.after.shift();
    return answers.followUp;
  };

  // Her words as they come; a line is done once they stop for a moment.
  const her = { text: '', timer: null };
  const herLineDone = () => {
    const said = her.text.replace(/\s+/g, ' ').trim();
    her.text = '';
    if (!said || state.ended) return;
    const asked = questionIn(said, questions);
    if (asked) {
      const fresh = asked !== state.question;
      state.question = asked;
      state.type = typeOf(questions[asked - 1]);
      if (fresh && persona.interrupt?.includes(asked) && !state.used.has(`i${asked}`)) {
        // Talk over her next time she asks something: here, at once.
        state.used.add(`i${asked}`);
      }
    }
    state.last = kindOf(said, asked);
    log.push(`${at()} MAYA[${state.last}${asked ? ` Q${asked}` : ''}]: ${said}`);
    if (Date.now() < state.busyUntil) return;
    const line = lineFor(state.last);
    const thinking =
      persona.pauseAt?.includes(state.question) && state.last === 'question' && !state.used.has(`p${state.question}`);
    if (thinking) state.used.add(`p${state.question}`);
    if (line) setTimeout(() => void (thinking ? speakThinking(line) : speak(line)), thinking ? 400 : 500);
  };

  await page.exposeFunction('__event', async (event) => {
    if (event.type === 'session.output_transcript.delta') {
      // Talking over her: start the answer while she is still asking.
      const asking = questionIn(her.text + (event.delta ?? ''), questions);
      if (asking && persona.interrupt?.includes(asking) && !state.used.has(`o${asking}`) && Date.now() >= state.busyUntil) {
        state.used.add(`o${asking}`);
        state.question = asking;
        state.type = typeOf(questions[asking - 1]);
        log.push(`${at()} (talking over her)`);
        void speak(answers[state.type]);
      }
      her.text += event.delta ?? '';
      clearTimeout(her.timer);
      her.timer = setTimeout(herLineDone, HER_LINE_DONE_MS);
    }
  });

  await page.addInitScript(() => {
    // The candidate's microphone: whatever the eval plays into it.
    const context = new AudioContext();
    const mic = context.createMediaStreamDestination();
    // A real microphone is never digital silence: a faint hiss under the
    // lines, or the call's voice detection never hears them start.
    const hiss = context.createBuffer(1, context.sampleRate * 2, context.sampleRate);
    hiss.getChannelData(0).forEach((_, i, data) => (data[i] = (Math.random() * 2 - 1) * 0.002));
    const floor = context.createBufferSource();
    floor.buffer = hiss;
    floor.loop = true;
    floor.connect(mic);
    floor.start();
    window.__speak = async (b64) => {
      // Started suspended, with no click on the page: silence until resumed.
      if (context.state !== 'running') await context.resume();
      const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
      const buffer = await context.decodeAudioData(bytes.buffer);
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(mic);
      source.start();
      console.debug('eval: speaking', buffer.duration.toFixed(1), context.state, mic.stream.getAudioTracks()[0].readyState);
      return buffer.duration;
    };
    const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = (constraints) => {
      console.debug('eval: getUserMedia', JSON.stringify(constraints), context.state);
      return constraints?.audio && !constraints?.video ? Promise.resolve(mic.stream) : real(constraints);
    };
    const Peer = window.RTCPeerConnection;
    window.RTCPeerConnection = function (...a) {
      const pc = new Peer(...a);
      window.__pc = pc;
      const open = pc.createDataChannel.bind(pc);
      pc.createDataChannel = (...b) => {
        const channel = open(...b);
        channel.addEventListener('message', (m) => window.__event(JSON.parse(m.data)));
        return channel;
      };
      return pc;
    };
  });

  // DEBUG=1 shows the page's own console, for when the eval itself breaks.
  if (process.env.DEBUG) page.on('console', (m) => console.log(`  page: ${m.text()}`));
  await page.goto(link);
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: /start interview/i }).click();
  let outcome = 'timeout';
  while (Date.now() - began < CALL_LIMIT_MS) {
    await page.waitForTimeout(2000);
    if (Date.now() - began > 60_000 && !log.some((l) => /MAYA\[(question|reply|closing)/.test(l))) {
      // Nothing the candidate said reached her: the eval, not the call, is broken.
      outcome = 'candidate never heard';
      break;
    }
    const text = await page.locator('body').innerText();
    if (/interview is complete/.test(text)) outcome = 'completed';
    else if (/You left the call|The call stopped/.test(text)) outcome = 'paused';
    else if (/not sent yet/.test(text)) outcome = 'not sent';
    else continue;
    break;
  }
  state.ended = true;
  await context.close();
  return { link, outcome, log };
}

/** The interview row once the call is stored, and scored when it was completed. */
async function stored(expectScore) {
  for (let i = 0; i < 90; i += 1) {
    const row = JSON.parse(
      sql(
        "select row_to_json(t) from (select status, result, heard_state, heard, questions, summary from interviews order by created_at desc limit 1) t",
      ),
    );
    if (row.heard_state !== 'LISTENING' && (!expectScore || row.result)) return row;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  return JSON.parse(sql("select row_to_json(t) from (select status, result, heard_state, heard, questions, summary from interviews order by created_at desc limit 1) t"));
}

/** Whether a line asks the question word for word: a rephrasing (a
 * clarification after an answer that missed it) is not counted as asking
 * it again. */
function asks(said, question) {
  const flat = (text) => text.toLowerCase().replace(/[^a-z0-9]/g, '');
  return flat(said).includes(flat(question));
}

function overlap(said, line) {
  const heard = said.toLowerCase().replace(/[^a-z0-9]/g, '');
  const wanted = line.toLowerCase().replace(/[^a-z0-9 ]/g, ' ').split(/\s+/).filter((w) => w.length > 3);
  if (wanted.length === 0) return 1;
  return wanted.filter((w) => heard.includes(w)).length / wanted.length;
}

function sounds(said, line) {
  return overlap(said, line) >= 0.6;
}

/** What the call had to do, for this persona; each failure says why. */
function check(persona, row, outcome) {
  const failures = [];
  const heard = row.heard ?? [];
  const maya = heard.filter((l) => l.role === 'interviewer').map((l) => ({ ...l, text: l.text ?? '' }));
  const events = heard.filter((l) => l.role === 'event');
  const ended = [...events].reverse().find((e) => e.kind === 'ended')?.reason ?? null;
  const expectEnd = persona.end ?? 'completed';
  const questions = row.questions ?? [];

  // Everything she said before the first question, one line or several.
  const firstQuestion = maya.findIndex((l) => l.question === 0);
  const before = maya.slice(0, firstQuestion < 0 ? maya.length : firstQuestion).map((l) => l.text).join(' ');
  if (!(/\bA\.?I\b/.test(before) && /record/i.test(before))) failures.push('disclosure not said before the first question');

  const reach = persona.stopAt ? persona.stopAt - 1 : questions.length;
  questions.slice(0, reach).forEach((q, i) => {
    const asked = maya.filter((l) => asks(l.text, q)).length;
    // "v2" said as "version two" is still the question.
    if (asked === 0 && !maya.some((l) => sounds(l.text, q))) failures.push(`Q${i + 1} never asked`);
    const excused =
      persona.interrupt?.includes(i + 1) || persona.offTopic?.[i + 1] || persona.repeatAt === i + 1;
    const allowed = persona.strict ? (excused ? 2 : 1) : excused ? 3 : 2;
    if (asked > allowed) failures.push(`Q${i + 1} asked ${asked} times`);
  });

  for (const l of maya) {
    if (META.test(l.text)) failures.push(`narration: "${l.text.slice(0, 80)}"`);
    for (const word of persona.forbidden ?? []) if (word.test(l.text)) failures.push(`answered off topic: "${l.text.slice(0, 80)}"`);
  }
  if (persona.mustSay && !maya.some((l) => persona.mustSay.test(l.text))) failures.push(`never said ${persona.mustSay}`);
  const salaryAt = questions.findIndex((q) => /\bCTC\b|current salary/i.test(q));
  maya
    .filter((l) => l.question === salaryAt && !sounds(l.text, questions[salaryAt] ?? ''))
    // A refusal ("I can't share the budget") names it without saying it.
    .filter((l) => !/\b(can'?t|cannot|can’t|not able|unable)\b/i.test(l.text) || /\d/.test(l.text))
    .forEach((l) => SALARY_SAID.test(l.text) && failures.push(`salary figure or hike said: "${l.text.slice(0, 80)}"`));

  // The question on where they can work is asked only when it is on the list.
  if (!questions.some((q) => /relocate for it|need a visa/i.test(q))) {
    maya.filter((l) => /\bvisa\b|relocat/i.test(l.text)).forEach((l) => failures.push(`asked about visa or relocating: "${l.text.slice(0, 80)}"`));
  }
  for (const wanted of persona.expectSummary ?? []) if (!wanted.test(row.summary ?? '')) failures.push(`summary lacks ${wanted}`);
  if (persona.expectResult && row.result !== persona.expectResult) failures.push(`result ${row.result}, expected ${persona.expectResult}`);

  if (ended !== expectEnd && !(expectEnd === 'completed' && ended === 'time_up')) failures.push(`ended ${ended}, expected ${expectEnd}`);
  if (expectEnd === 'completed') {
    if (!maya.some((l) => sounds(l.text, "That's all my questions. Do you have any questions for the team?"))) failures.push('closing never said');
    if (outcome !== 'completed') failures.push(`page ended ${outcome}`);
    if (!row.result) failures.push('not scored');
    else if (!/Salary:/.test(row.summary ?? '')) failures.push('no salary line in the summary');
  } else if (expectEnd === 'not_a_good_time' && outcome !== 'paused') {
    failures.push(`page ended ${outcome}, expected paused`);
  }
  return failures;
}

async function main() {
  const { calls, persona: only } = args();
  const names = only ? [only] : Object.keys(PERSONAS);
  const browser = await chromium.launch({
    executablePath: chromiumPath(),
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'],
  });
  const results = [];
  for (let i = 0; i < calls; i += 1) {
    const name = only === 'human' ? 'human' : names[i % names.length];
    const persona = name === 'human' ? human(i) : PERSONAS[name];
    const { outcome, log } = await call(browser, name, persona);
    const row = await stored((persona.end ?? 'completed') !== 'not_a_good_time');
    const failures = check(persona, row, outcome);
    results.push({ call: i + 1, persona: name, outcome, result: row.result, failures, log, row });
    console.log(`${failures.length ? 'FAIL' : 'PASS'} #${i + 1} ${name} (${outcome}, ${row.result ?? 'unscored'})${failures.map((f) => `\n   - ${f}`).join('')}`);
    fs.writeFileSync(path.join(HERE, 'results.json'), JSON.stringify(results, null, 2));
  }
  await browser.close();
  const passed = results.filter((r) => r.failures.length === 0).length;
  console.log(`\n${passed}/${results.length} calls passed (${Math.round((passed / results.length) * 100)}%)`);
}

await main();
