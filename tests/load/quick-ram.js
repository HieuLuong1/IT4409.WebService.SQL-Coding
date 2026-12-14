import http from 'k6/http';
import { sleep } from 'k6';
import { SharedArray } from 'k6/data';
import { Trend } from 'k6/metrics';
import exec from 'k6/execution';

const baseUrl = (__ENV.BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const vus = Number(__ENV.VUS || 10);
const roomId = Number(__ENV.ROOM_ID || 34);
const roomCode = __ENV.ROOM_CODE || '';
const holdSeconds = Number(__ENV.HOLD_SECONDS || 10);

const tLogin = new Trend('step_1_login', true);
const tJoin = new Trend('step_2_join', true);
const tDetail = new Trend('step_3_detail', true);
const tRun = new Trend('step_4_run', true);
const tFinish = new Trend('step_5_finish', true);

const accounts = new SharedArray('accounts', () => JSON.parse(open('./accounts.json')));

export const options = {
  scenarios: {
    profile_steps: { executor: 'per-vu-iterations', vus, iterations: 1, maxDuration: '5m' },
  },
};

export default function () {
  const acc = accounts[exec.vu.idInTest - 1];
  const headers = { 'Content-Type': 'application/json' };

  const loginRes = http.post(`${baseUrl}/api/v1/auth/login`,
    JSON.stringify({ username: acc.username, password: acc.password, role: 'student' }), { headers });
  tLogin.add(loginRes.timings.duration);
  if (loginRes.status >= 400) { console.error(`[VU ${exec.vu.idInTest}] LOGIN ${loginRes.status}: ${loginRes.body}`); return; }

  const { access_token: token, user } = loginRes.json();
  const userId = Number(user.id);
  const authHeaders = { ...headers, Authorization: `Bearer ${token}` };

  const joinRes = http.post(`${baseUrl}/api/v1/workspace/rooms/${roomId}/attempts`,
    JSON.stringify({ userId, code: roomCode }), { headers: authHeaders });
  tJoin.add(joinRes.timings.duration);
  if (joinRes.status >= 400) { console.error(`[VU ${exec.vu.idInTest}] JOIN ${joinRes.status}: ${joinRes.body}`); return; }
  const attempt = joinRes.json();

  const detailRes = http.get(`${baseUrl}/api/v1/workspace/attempts/${attempt.id}?user_id=${userId}`, { headers: authHeaders });
  tDetail.add(detailRes.timings.duration);
  if (detailRes.status >= 400) { console.error(`[VU ${exec.vu.idInTest}] DETAIL ${detailRes.status}: ${detailRes.body}`); return; }

  const firstQ = detailRes.json().questions?.[0];
  if (firstQ) {
    const runRes = http.post(`${baseUrl}/api/v1/workspace/attempts/${attempt.id}/run`,
      JSON.stringify({ userId, questionId: Number(firstQ.id), query: 'SELECT 1;' }), { headers: authHeaders });
    tRun.add(runRes.timings.duration);
    if (runRes.status >= 400) { console.error(`[VU ${exec.vu.idInTest}] RUN ${runRes.status}: ${runRes.body}`); }
  }

  sleep(holdSeconds);

  const finRes = http.post(`${baseUrl}/api/v1/workspace/attempts/${attempt.id}/finish`,
    JSON.stringify({ userId }), { headers: authHeaders });
  tFinish.add(finRes.timings.duration);
  if (finRes.status >= 400) { console.error(`[VU ${exec.vu.idInTest}] FINISH ${finRes.status}: ${finRes.body}`); }
}
