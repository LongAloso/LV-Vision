import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Alert } from '../src/core/api/types.ts';
import { dwellText, formatDay, formatDuration, timeAgo } from '../src/core/labels.ts';
import { cropAround, metricRow, newcomers, samePerson } from '../src/modules/behavior/domain/alerts.ts';

const alert = (id: string, zoneId: string, detectedAt: string, trackId?: number) =>
  ({ id, zoneId, detectedAt, cameraId: 'cam', behaviorCode: 'PERSON_SITTING', metrics: { trackId } }) as unknown as Alert;

test('one person reported by two overlapping zones is recognised', () => {
  const first = alert('1', 'a', '2026-12-23T10:00:00Z', 6);
  const twin = alert('2', 'b', '2026-12-23T10:00:01Z', 6);
  const later = alert('3', 'b', '2026-12-23T10:05:00Z', 6);
  const other = alert('4', 'b', '2026-12-23T10:00:00Z', 7);
  assert.deepEqual(samePerson(first, [first, twin, later, other]), ['b']);
  assert.deepEqual(samePerson(alert('5', 'a', '2026-12-23T10:00:00Z'), [twin]), []);
});

test('crop stays inside the picture', () => {
  for (const bbox of [[0, 0, 10, 10], [1900, 1000, 80, 80], [0, 0, 1920, 1080], [900, 100, 60, 700]]) {
    const crop = cropAround(bbox, 1920, 1080, 4 / 3);
    assert.ok(crop.x >= 0 && crop.y >= 0 && crop.x + crop.width <= 1921 && crop.y + crop.height <= 1081, JSON.stringify(crop));
  }
});

test('times read naturally', () => {
  const now = new Date('2026-12-23T12:00:00').getTime();
  assert.equal(timeAgo('2026-12-23T11:59:30', now), 'Vừa xong');
  assert.equal(timeAgo('2026-12-23T09:30:00', now), '2 giờ trước');
  assert.equal(formatDuration(12.9), '13 giây');
  assert.equal(formatDuration(125), '2 phút 5 giây');
  assert.equal(formatDay('2026-12-22T23:00:00', new Date(now)), 'Hôm qua');
  assert.deepEqual(metricRow('dwellSec', 12.9), { name: 'Thời gian vi phạm', value: '12,9 giây' });
  assert.equal(metricRow('trackId', 99001).value, '99001');
});

test('each behaviour says what the person was doing', () => {
  const lasting = (behaviorCode: string, dwellSec?: number) => dwellText({ behaviorCode, metrics: { dwellSec } });
  assert.equal(lasting('PERSON_SITTING', 12), 'đã ngồi 12 giây');
  assert.equal(lasting('RESTRICTED_AREA', 3), 'đã ở trong vùng 3 giây');
  assert.equal(lasting('FALL', 3), 'đã nằm sau khi ngã 3 giây');
  assert.equal(lasting('LYING_MOTIONLESS', 30), 'đã nằm im 30 giây');
  assert.equal(lasting('SOMETHING_NEW', 65), 'đã kéo dài 1 phút 5 giây');
  assert.equal(lasting('PERSON_SITTING'), '');
});

test('only alerts that just came in are marked as new', () => {
  const old = [alert('2', 'a', '2026-12-23T10:05:00Z'), alert('1', 'a', '2026-12-23T10:00:00Z')];
  const older = alert('0', 'a', '2026-12-23T09:00:00Z');
  assert.deepEqual([...newcomers(old, [alert('3', 'a', '2026-12-23T10:06:00Z'), ...old])], ['3']);
  assert.deepEqual([...newcomers(old, [old[0], older])], []);
});
