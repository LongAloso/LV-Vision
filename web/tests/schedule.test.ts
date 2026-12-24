import assert from 'node:assert/strict';
import { test } from 'node:test';
import { describeCamera, isWatching } from '../src/core/cameraStatus.ts';
import { onDuty, scheduleProblem, scheduleText } from '../src/core/schedule.ts';

/** 21 December 2026 is a Monday. */
const at = (day: number, clock: string) => Date.parse(`2026-12-${day}T${clock}:00+07:00`);

test('watching hours follow Vietnamese time, as in the detector', () => {
  assert.ok(onDuty(null, 0));
  const office = { days: [1, 2, 3, 4, 5], start: '08:00', end: '17:30' };
  assert.deepEqual(['07:59', '08:00', '17:29', '17:30'].map(clock => onDuty(office, at(21, clock))), [false, true, true, false]);
  assert.equal(onDuty(office, at(26, '10:00')), false);
  const fridayNight = { days: [5], start: '22:00', end: '06:00' };
  assert.deepEqual([[25, '05:00'], [25, '22:00'], [26, '05:59'], [26, '06:00'], [26, '23:00']].map(([day, clock]) =>
    onDuty(fridayNight, at(day as number, clock as string))), [false, true, true, false, false]);
  assert.ok(onDuty({ days: [7], start: '22:00', end: '06:00' }, at(21, '05:00')));
  const weekend = { days: [6, 7], start: '00:00', end: '00:00' };
  assert.deepEqual([[25, '23:59'], [26, '00:00'], [27, '23:59'], [28, '00:00']].map(([day, clock]) =>
    onDuty(weekend, at(day as number, clock as string))), [false, true, true, false]);
});

test('hours are put into words', () => {
  assert.equal(scheduleText(null), 'Suốt ngày đêm');
  assert.equal(scheduleText({ days: [1, 2, 3, 4, 5], start: '08:00', end: '17:30' }), '08:00 đến 17:30, T2 đến T6');
  assert.equal(scheduleText({ days: [1, 2, 3, 4, 5, 6, 7], start: '22:00', end: '06:00' }), '22:00 đến 06:00 hôm sau, hằng ngày');
  assert.equal(scheduleText({ days: [7, 6], start: '00:00', end: '00:00' }), 'Cả ngày, T7, CN');
  assert.notEqual(scheduleProblem({ days: [], start: '08:00', end: '09:00' }), '');
  assert.notEqual(scheduleProblem({ days: [1], start: '', end: '09:00' }), '');
  assert.equal(scheduleProblem(null), '');
});

test('a camera whose zones all rest is not shown as a fault', () => {
  const resting = { state: 'live' as const, zones: 2, onDuty: 0 };
  assert.deepEqual(describeCamera(resting), { text: 'Ngoài giờ giám sát', tone: 'muted' });
  assert.equal(isWatching(resting), false);
  assert.equal(isWatching({ ...resting, onDuty: 1 }), true);
  assert.equal(describeCamera({ ...resting, blind: true }).text, 'Không nhìn thấy gì');
});
