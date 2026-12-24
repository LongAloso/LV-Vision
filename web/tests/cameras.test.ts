import assert from 'node:assert/strict';
import { test } from 'node:test';
import { edgesCross, insidePolygon, overlapShare, polygonArea, toPicture, type Point } from '../src/modules/cameras/domain/geometry.ts';
import { problemText, retryText } from '../src/core/cameraProblems.ts';
import { describeCamera, isWatching } from '../src/core/cameraStatus.ts';
import { buildRtspUrl, cameraBrands, hostProblem } from '../src/modules/cameras/domain/rtsp.ts';

const square = (x: number, y: number, size: number): Point[] =>
  [[x, y], [x + size, y], [x + size, y + size], [x, y + size]];

test('overlap is measured against the smaller zone', () => {
  assert.equal(overlapShare(square(0, 0, 100), square(200, 0, 100)), 0);
  assert.equal(overlapShare(square(0, 0, 100), square(100, 0, 100)), 0);
  assert.ok(Math.abs(overlapShare(square(0, 0, 100), square(50, 0, 100)) - .5) < .02);
  assert.ok(overlapShare(square(0, 0, 400), square(100, 100, 50)) > .98);
});

test('overlap handles concave zones whose boxes meet but whose areas do not', () => {
  const corner: Point[] = [[0, 0], [100, 0], [100, 20], [20, 20], [20, 100], [0, 100]];
  assert.equal(overlapShare(corner, square(40, 40, 50)), 0);
  assert.equal(overlapShare(square(0, 0, 10), [[0, 0], [5, 5]]), 0);
});

test('zone shape helpers', () => {
  assert.equal(polygonArea(square(0, 0, 10)), 100);
  assert.equal(insidePolygon([5, 5], square(0, 0, 10)), true);
  assert.equal(insidePolygon([15, 5], square(0, 0, 10)), false);
  assert.equal(edgesCross(square(0, 0, 10)), false);
  assert.equal(edgesCross([[0, 0], [10, 10], [10, 0], [0, 10]]), true);
});

test('camera address is built from the brand and escapes the password', () => {
  const ezviz = cameraBrands.find(item => item.id === 'ezviz')!;
  assert.equal(buildRtspUrl({ host: ' 192.168.1.50 ', port: 554, user: ezviz.user, secret: 'ABCDEF', path: ezviz.path }),
    'rtsp://admin:ABCDEF@192.168.1.50:554/ch1/main');
  assert.equal(buildRtspUrl({ host: 'cam.lan', port: 8554, user: 'admin', secret: 'p@ss:/1', path: 'live' }),
    'rtsp://admin:p%40ss%3A%2F1@cam.lan:8554/live');
  assert.equal(buildRtspUrl({ host: '10.0.0.2', port: 554, user: '', secret: '', path: '' }), 'rtsp://10.0.0.2:554');
});

test('camera address mistakes are explained', () => {
  assert.equal(hostProblem('192.168.1.50'), '');
  assert.equal(hostProblem('camera.lan'), '');
  for (const bad of ['', 'rtsp://10.0.0.1', '192.168.1.50:554', '192.168.1', '192.168.1.300']) assert.notEqual(hostProblem(bad), '', bad);
});

test('each connection problem has its own words, and new ones fall back', () => {
  const labels = ['wrong_credentials', 'wrong_path', 'unreachable', 'unknown'].map(reason => problemText(reason).label);
  assert.equal(new Set(labels).size, 4);
  assert.equal(problemText('wrong_credentials').label, 'Sai mật khẩu');
  for (const other of [undefined, null, '', 'added_later']) assert.equal(problemText(other).label, problemText('unknown').label);
});

test('the next try is told in seconds or minutes', () => {
  assert.match(retryText(12), /12 giây/);
  assert.match(retryText(890), /khoảng 15 phút/);
  assert.match(retryText(0), /đang thử lại/);
  assert.match(retryText(null), /vẫn đang tự thử lại/);
});

test('a camera only counts as watching when someone could really be noticed', () => {
  assert.deepEqual(describeCamera({ state: 'live', zones: 2 }), { text: 'Đang giám sát', tone: 'ok' });
  assert.equal(describeCamera({ state: 'live', zones: 0 }).tone, 'warning');
  assert.deepEqual(describeCamera({ state: 'live', zones: 2, blind: true }), { text: 'Không nhìn thấy gì', tone: 'critical' });
  assert.equal(describeCamera({ state: 'unreachable', zones: 2, problem: 'Sai mật khẩu' }).text, 'Sai mật khẩu');
  assert.equal(describeCamera({ state: 'stopped', zones: 2, blind: true }).text, 'Đang dừng');
  // Still watching, but the zones may lie wrong; without zones there is nothing to lie wrong.
  assert.deepEqual(describeCamera({ state: 'live', zones: 2, moved: true }), { text: 'Có thể đã bị xê dịch', tone: 'warning' });
  assert.equal(describeCamera({ state: 'live', zones: 2, moved: true, blind: true }).text, 'Không nhìn thấy gì');
  assert.equal(describeCamera({ state: 'live', zones: 0, moved: true }).text, 'Có hình, chưa có vùng');
  assert.ok(isWatching({ state: 'live', zones: 2, moved: true }));
  assert.deepEqual([{ zones: 2 }, { zones: 2, blind: true }, { zones: 0 }].map(item => isWatching({ state: 'live', ...item })), [true, false, false]);
  assert.equal(isWatching({ state: 'connecting', zones: 2 }), false);
});

test('a zone keeps its place when the camera changes resolution', () => {
  const zone: Point[] = [[960, 540], [1920, 540], [1920, 1080]];
  const full = { width: 1920, height: 1080 };
  assert.deepEqual(toPicture(zone, full, { width: 640, height: 480 }), [[320, 240], [640, 240], [640, 480]]);
  assert.equal(toPicture(zone, full, full), zone);
  assert.equal(toPicture(zone, null, { width: 640, height: 480 }), zone);  // drawn before sizes were kept
  assert.equal(toPicture(zone, full, { width: 0, height: 0 }), zone);      // picture not loaded yet
});
