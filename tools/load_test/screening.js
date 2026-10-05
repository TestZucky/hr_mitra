// The CV queue under load: HRS accounts each open an opening and upload
// CVS_PER_HR CVs in one batch, all at once, then wait until every CV has a
// verdict. Measures the upload itself and how long the whole pile takes to be
// screened with the real model.
//
//   k6 run -e BASE_URL=https://<ip>.sslip.io -e CV_LIST=<file> -e HRS=10 \
//          -e CVS_PER_HR=100 tools/load_test/screening.js
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';
import { FormData } from 'https://jslib.k6.io/formdata/0.0.2/index.js';
import { API, checkTarget, get, login, patchJson, postJson } from './lib.js';

const HRS = Number(__ENV.HRS || 10);
const CVS_PER_HR = Math.min(100, Number(__ENV.CVS_PER_HR || 100));
const POLL_SECONDS = 10;

// One path per line, written by run.sh from testdata/*/resumes.
const CV_PATHS = open(__ENV.CV_LIST).split('\n').filter(Boolean);
const CVS = CV_PATHS.map((path) => ({
  name: path.split('/').pop(),
  data: new Uint8Array(open(path, 'b')),
}));
const JD = open('../../testdata/senior-backend-engineer-pune/job-description.md');

const uploadSeconds = new Trend('cv_upload_seconds');
const allScreenedSeconds = new Trend('all_screened_seconds');
const accepted = new Counter('cvs_accepted');
const screened = new Counter('cvs_screened');
const failed = new Counter('cvs_failed');

export const options = {
  scenarios: {
    hrs: { executor: 'per-vu-iterations', vus: HRS, iterations: 1, maxDuration: '120m' },
  },
  // Long polls of an idle queue are not what is measured here.
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export function setup() {
  checkTarget();
}

// The same CV again is refused by an opening (by its hash), so each copy gets
// a comment after %%EOF that PDF readers ignore and the hash does not.
function unique(cv, marker) {
  const tail = `\n%load-test ${marker}\n`;
  const out = new Uint8Array(cv.data.length + tail.length);
  out.set(cv.data, 0);
  for (let i = 0; i < tail.length; i += 1) out[cv.data.length + i] = tail.charCodeAt(i);
  return out.buffer;
}

function waiting(jobId, status) {
  const response = get(
    `/jobs/${jobId}/applications?status=${status}&limit=100`,
    'GET /jobs/:id/applications?status',
  );
  return response.status === 200 ? response.json('items').length : -1;
}

export default function () {
  login(__VU);

  const created = postJson(
    '/jobs',
    {
      title: `Senior Backend Engineer (load ${__VU})`,
      description: JD,
      department: 'Engineering',
      location: 'Pune',
      workMode: 'HYBRID',
      salaryPeriod: 'YEAR',
      salaryMin: 1800000,
      salaryMax: 2400000,
    },
    'POST /jobs',
  );
  check(created, { 'opening created': (r) => r.status === 201 });
  const jobId = created.json('id');
  const published = patchJson(`/jobs/${jobId}`, { status: 'OPEN' }, 'PATCH /jobs/:id');
  check(published, { 'opening published': (r) => r.status === 200 });

  const form = new FormData();
  for (let i = 0; i < CVS_PER_HR; i += 1) {
    const cv = CVS[i % CVS.length];
    form.append('files', http.file(unique(cv, `${__VU}-${i}`), `${i}-${cv.name}`, 'application/pdf'));
  }
  const started = Date.now();
  const upload = http.post(`${API}/jobs/${jobId}/applications`, form.body(), {
    headers: { 'Content-Type': `multipart/form-data; boundary=${form.boundary}` },
    tags: { name: 'POST /jobs/:id/applications' },
    timeout: '300s',
  });
  uploadSeconds.add((Date.now() - started) / 1000);
  if (!check(upload, { 'CVs accepted': (r) => r.status === 202 })) {
    console.error(`HR ${__VU}: upload answered ${upload.status}: ${upload.body}`);
    return;
  }
  accepted.add(upload.json('accepted').length);

  // Until nothing is waiting or being read: the queue has drained for this HR.
  for (;;) {
    sleep(POLL_SECONDS);
    const left = waiting(jobId, 'UPLOADED') + waiting(jobId, 'PROCESSING');
    if (left === 0) break;
  }
  allScreenedSeconds.add((Date.now() - started) / 1000);

  const stats = get(`/jobs/${jobId}/applications/stats`, 'GET /jobs/:id/applications/stats');
  const unreadable = waiting(jobId, 'FAILED');
  failed.add(Math.max(0, unreadable));
  screened.add(stats.json('total') - Math.max(0, unreadable));
}

export function handleSummary(data) {
  const out = __ENV.OUT || 'screening';
  return { [`${out}.json`]: JSON.stringify(data, null, 2), stdout: textSummary(data) };
}

function textSummary(data) {
  const m = data.metrics;
  const value = (name, stat) => (m[name] ? m[name].values[stat] : undefined);
  return [
    `HRs: ${HRS}, CVs each: ${CVS_PER_HR}`,
    `accepted ${value('cvs_accepted', 'count')}, screened ${value('cvs_screened', 'count')}, unreadable ${value('cvs_failed', 'count')}`,
    `upload seconds: p50 ${value('cv_upload_seconds', 'med')}, p95 ${value('cv_upload_seconds', 'p(95)')}, max ${value('cv_upload_seconds', 'max')}`,
    `all screened seconds: p50 ${value('all_screened_seconds', 'med')}, max ${value('all_screened_seconds', 'max')}`,
    `request failures: ${value('http_req_failed', 'rate')}`,
    '',
  ].join('\n');
}
