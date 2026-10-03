// Shared by the k6 scripts: where the app is, who signs in, and how.
import http from 'k6/http';
import { check, fail } from 'k6';

// The load-test VM, e.g. https://34.93.1.2.sslip.io. Never prod: `checkTarget`
// refuses it.
export const BASE = (__ENV.BASE_URL || '').replace(/\/$/, '');
export const API = `${BASE}/api`;

// The dev seed's password, which `python -m app.load_seed` gives every account.
export const PASSWORD = 'Demo-Password-Not-Secret-1';

export function checkTarget() {
  if (!BASE) fail('set BASE_URL, e.g. -e BASE_URL=https://<vm ip>.sslip.io');
  if (BASE.includes('hrmitra.online')) fail('BASE_URL is production; load test the test VM only');
}

export function emailOf(number) {
  return `load-${String(number).padStart(3, '0')}@loadtest.test`;
}

const JSON_HEADERS = { 'Content-Type': 'application/json' };

/**
 * Signs in; the session cookie lands in this VU's jar. Returns its value: k6
 * empties a VU's jar at the start of every iteration, so a script that loops
 * puts it back with `keepSession`.
 */
export function login(number) {
  const response = http.post(
    `${API}/auth/login`,
    JSON.stringify({ email: emailOf(number), password: PASSWORD }),
    { headers: JSON_HEADERS, tags: { name: 'POST /auth/login' } },
  );
  if (!check(response, { 'signed in': (r) => r.status === 204 })) {
    fail(`login ${emailOf(number)} answered ${response.status}: ${response.body}`);
  }
  return response.cookies.session[0].value;
}

/** Puts the session back into this iteration's jar. */
export function keepSession(value) {
  http.cookieJar().set(BASE, 'session', value, { path: '/', secure: true, http_only: true });
}

export function postJson(path, body, name) {
  return http.post(`${API}${path}`, JSON.stringify(body), {
    headers: JSON_HEADERS,
    tags: { name },
  });
}

export function patchJson(path, body, name) {
  return http.patch(`${API}${path}`, JSON.stringify(body), {
    headers: JSON_HEADERS,
    tags: { name },
  });
}

export function get(path, name) {
  return http.get(`${API}${path}`, { tags: { name } });
}
