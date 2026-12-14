import http from 'k6/http';
import { check, fail, sleep } from 'k6';
import { SharedArray } from 'k6/data';
import exec from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

const baseUrl = (__ENV.BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const vus = Number(__ENV.VUS || 10);
const thinkTime = Number(__ENV.THINK_TIME || 1);
const timeout = __ENV.REQUEST_TIMEOUT || '120s';
const accounts = new SharedArray('student-accounts', () =>
  JSON.parse(open(__ENV.ACCOUNTS_FILE || './accounts.json')),
);
const scenario = JSON.parse(open(__ENV.SCENARIO_FILE || './scenario.example.json'));
const completed = new Rate('student_flow_completed');
const flowTime = new Trend('student_flow_duration', true);
const sqlTime = new Trend('sql_run_duration', true);
const joinTime = new Trend('attempt_join_duration', true);
const finishTime = new Trend('attempt_finish_duration', true);
const incorrect = new Counter('incorrect_answers');

if (!Number.isInteger(vus) || vus < 1 || accounts.length < vus)
  throw new Error('VUS phải là số nguyên dương và accounts.json phải có đủ tài khoản.');
if (new Set(accounts.slice(0, vus).map((a) => a.username)).size !== vus)
  throw new Error('Mỗi sinh viên ảo phải dùng username khác nhau.');
if (accounts.slice(0, vus).some((a) => !a.username || !a.password))
  throw new Error('Thiếu username/password của tài khoản test.');
if (!scenario.roomId || !scenario.databaseName || !scenario.questions?.length)
  throw new Error('Cần cấu hình roomId, databaseName và questions trong scenario.');

export const options = {
  scenarios: {
    students: {
      executor: 'per-vu-iterations',
      vus,
      iterations: 1,
      maxDuration: __ENV.MAX_DURATION || '15m',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    checks: ['rate==1'],
    student_flow_completed: ['rate==1'],
    incorrect_answers: ['count==0'],
    // Mục tiêu tham khảo, có thể chỉnh theo yêu cầu báo cáo.
    sql_run_duration: [`p(95)<${Number(__ENV.SQL_P95_MS || 10000)}`],
    attempt_finish_duration: [`p(95)<${Number(__ENV.FINISH_P95_MS || 30000)}`],
  },
};

function request(method, path, body, token, name) {
  const response = http.request(method, `${baseUrl}/api/v1${path}`,
    body === null ? null : JSON.stringify(body), {
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      timeout,
      tags: { name }, // Không tạo hàng nghìn nhóm URL theo ID lượt làm.
    });
  if (!check(response, { [`${name}: HTTP 2xx`]: (r) => r.status >= 200 && r.status < 300 }))
    fail(`${name}: HTTP ${response.status}; xem log backend để biết nguyên nhân.`);
  try { return { data: response.json(), duration: response.timings.duration }; }
  catch (_) { fail(`${name}: phản hồi không phải JSON.`); }
}

export default function () {
  const started = Date.now();
  let success = false;
  try {
    const account = accounts[exec.vu.idInTest - 1];
    const login = request('POST', '/auth/login', {
      username: account.username, password: account.password, role: 'student',
    }, null, 'login').data;
    if (!login.access_token || !login.user?.id) fail('Login không trả token/user.');
    const token = login.access_token;
    request('GET', '/workspace/rooms', null, token, 'list_rooms');
    const room = request('GET', `/workspace/rooms/${scenario.roomId}`, null, token, 'room_detail').data;
    if (room.status !== 'open') fail('Phòng test chưa mở.');
    if (room.databases?.[0]?.databaseName !== scenario.databaseName)
      fail('Database phòng không khớp scenario; dừng để tránh chạy nhầm SQL.');
    sleep(thinkTime);
    const joined = request('POST', `/workspace/rooms/${scenario.roomId}/attempts`, {
      userId: Number(login.user.id), code: scenario.code || '',
    }, token, 'join_attempt');
    joinTime.add(joined.duration);
    const attempt = joined.data;
    if (attempt.resumed) fail('Tài khoản có lượt chưa kết thúc; hãy xử lý lượt cũ trước.');
    const context = { userId: Number(login.user.id) };
    const detail = request('GET', `/workspace/attempts/${attempt.id}?user_id=${context.userId}`,
      null, token, 'attempt_detail').data;
    request('GET', `/workspace/attempts/${attempt.id}/sample-data?user_id=${context.userId}&include_data=false&limit=10&offset=0`,
      null, token, 'sample_structure');
    const selected = scenario.questions.map((step) => {
      const question = detail.questions?.find((q) => Number(q.order) === step.order);
      if (!question || !question.unlock) fail(`Không có câu mở số ${step.order} trong đề.`);
      return { ...step, id: question.id };
    });
    for (const question of selected) {
      sleep(thinkTime);
      const body = { ...context, questionId: Number(question.id), query: question.query };
      const run = request('POST', `/workspace/attempts/${attempt.id}/run`, body, token, 'run_sql');
      sqlTime.add(run.duration);
      if (!check(run.data, { 'SQL chạy thành công, có biên nhận': (r) =>
        !r.executionError && Boolean(r.executionToken) })) fail(`Lỗi SQL câu ${question.order}.`);
      const submitted = request('POST', `/workspace/attempts/${attempt.id}/submissions`, {
        ...body, executionToken: run.data.executionToken,
      }, token, 'submit_answer').data;
      const correct = submitted.correct === true;
      incorrect.add(correct ? 0 : 1);
      if (!check(submitted, { 'Câu trả lời được chấm đúng': () => correct }))
        fail(`Chấm sai/chưa chấm câu ${question.order}; kiểm tra đáp án và phụ thuộc.`);
    }
    const finish = request('POST', `/workspace/attempts/${attempt.id}/finish`, context, token, 'finish_attempt');
    finishTime.add(finish.duration);
    success = check(finish.data, { 'Lượt làm đã kết thúc': (a) => a.status === 'finished' });
  } finally {
    completed.add(success);
    flowTime.add(Date.now() - started);
  }
}
