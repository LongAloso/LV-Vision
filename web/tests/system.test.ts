import assert from 'node:assert/strict';
import { test } from 'node:test';
import { outsideState } from '../src/modules/system/domain/services.ts';

const base = { configured: true, problem: null, broken: [], lastSentAt: '2026-12-24T10:00:00+00:00' };

test('nobody can think the house is watched from outside when it is not', () => {
  assert.equal(outsideState({ ...base, configured: false, problem: 'Chưa bật theo dõi từ bên ngoài.', lastSentAt: null }).tone, 'warning');
  assert.equal(outsideState({ ...base, configured: false, problem: 'Địa chỉ báo không đúng dạng.', lastSentAt: null }).tone, 'critical');
  assert.equal(outsideState({ ...base, problem: 'Không gửi được tín hiệu ra ngoài.' }).tone, 'critical');
  assert.equal(outsideState({ ...base, lastSentAt: null }).text, 'Đang chờ lần đầu');
});

test('a working signal is green and a broken part is named', () => {
  assert.deepEqual(outsideState(base), { text: 'Đang bật', tone: 'ok', detail: '' });
  assert.match(outsideState({ ...base, broken: ['Phát hiện hành vi'] }).detail, /Phát hiện hành vi/);
});
