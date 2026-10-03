// HRs using the app: each virtual user is one HR who signs in once, then goes
// round the screens they actually use (overview, openings, one opening, its
// candidates, one candidate) with a pause between pages, as a person would.
// The number of HRs steps up so the report can show where responses slow.
//
//   k6 run -e BASE_URL=https://<ip>.sslip.io -e ACCOUNTS=50 tools/load_test/browse.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { BASE, checkTarget, keepSession, login } from './lib.js';

const ACCOUNTS = Number(__ENV.ACCOUNTS || 50);
// Seconds a person spends on a page before the next one.
const THINK_MIN = 1;
const THINK_MAX = 3;

// Steps of HRs online at once: up for a minute, held for two, then the next.
const STEPS = (__ENV.STEPS || '25,50,100,200').split(',').map(Number);
const stages = STEPS.flatMap((target) => [
  { duration: '1m', target },
  { duration: '2m', target },
]);
stages.push({ duration: '1m', target: 0 });

export const options = {
  scenarios: { hrs: { executor: 'ramping-vus', startVUs: 0, stages, gracefulRampDown: '30s' } },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  // Reported, not enforced: the point is to find where these break.
  thresholds: {
    'http_req_duration{kind:api}': ['p(95)<800'],
    http_req_failed: ['rate<0.01'],
  },
};

// Each account signs in once, here, and its VUs share that session: many VUs
// per account is how this reaches hundreds of HRs, and forty logins to one
// account in a minute is what the login limit exists to refuse (429).
export function setup() {
  checkTarget();
  const sessions = [];
  for (let number = 1; number <= ACCOUNTS; number += 1) sessions.push(login(number));
  return { sessions };
}

function think() {
  sleep(THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN));
}

function api(path, name) {
  const response = http.get(`${BASE}/api${path}`, { tags: { name, kind: 'api' } });
  check(response, { [`${name} 200`]: (r) => r.status === 200 });
  if (response.status === 401) console.error(`${name}: 401, the session was not sent`);
  return response;
}

export default function (data) {
  // Put back every iteration: k6 clears a VU's cookies between them.
  keepSession(data.sessions[(__VU - 1) % ACCOUNTS]);

  // The app shell, as a browser loads it on a fresh visit.
  const page = http.get(`${BASE}/`, { tags: { name: 'GET / (page)', kind: 'page' } });
  check(page, { 'page 200': (r) => r.status === 200 });

  api('/auth/me', 'GET /auth/me');
  api('/applications/attention', 'GET /applications/attention');
  api('/free-plan', 'GET /free-plan');
  think();

  const jobs = api('/jobs', 'GET /jobs');
  const items = jobs.status === 200 ? jobs.json('items') || [] : [];
  think();
  if (items.length === 0) return;

  const jobId = items[0].id;
  api(`/jobs/${jobId}`, 'GET /jobs/:id');
  api(`/jobs/${jobId}/applications/stats`, 'GET /jobs/:id/applications/stats');
  api(`/jobs/${jobId}/requirements`, 'GET /jobs/:id/requirements');
  const candidates = api(`/jobs/${jobId}/applications?limit=20`, 'GET /jobs/:id/applications');
  think();

  const rows = candidates.status === 200 ? candidates.json('items') || [] : [];
  if (rows.length === 0) return;
  const row = rows[Math.floor(Math.random() * rows.length)];
  api(`/applications/${row.id}`, 'GET /applications/:id');
  api(`/applications/${row.id}/interview`, 'GET /applications/:id/interview');
  think();
}

export function handleSummary(data) {
  const out = __ENV.OUT || 'browse';
  return { [`${out}.json`]: JSON.stringify(data, null, 2) };
}
