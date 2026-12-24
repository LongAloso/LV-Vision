import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fromJson, fromRows, toRows } from '../src/modules/behavior/domain/parameters.ts';
import { falseAlarmRate, lastDays, periodProblem, scaleTop, toBuckets } from '../src/modules/reports/domain/report.ts';

test('a new report day starts at midnight in Vietnam', () => {
  assert.deepEqual(lastDays(1, new Date('2026-12-22T16:59:59Z')), { from: '2026-12-22', to: '2026-12-22' });
  assert.deepEqual(lastDays(1, new Date('2026-12-22T17:00:00Z')), { from: '2026-12-23', to: '2026-12-23' });
  assert.deepEqual(lastDays(30, new Date('2026-12-23T12:00:00Z')), { from: '2026-11-24', to: '2026-12-23' });
});

test('periods refuse what the server refuses', () => {
  assert.equal(periodProblem('2026-01-01', '2026-12-31'), '');
  assert.notEqual(periodProblem('2026-01-01', '2027-01-02'), '');
  assert.notEqual(periodProblem('2026-02-01', '2026-01-01'), '');
  assert.notEqual(periodProblem('', '2026-01-01'), '');
});

test('a false alarm rate needs finished alerts', () => {
  assert.equal(falseAlarmRate({ handled: 3, falsePositive: 1 }), '33%');
  assert.equal(falseAlarmRate({ handled: 5, falsePositive: 0 }), '0%');
  assert.equal(falseAlarmRate({ handled: 0, falsePositive: 0 }), 'Chưa đủ dữ liệu');
});

test('buckets keep every alert', () => {
  const days = Array.from({ length: 200 }, (_, i) => ({ day: new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10), count: i % 5 }));
  const weeks = toBuckets(days);
  assert.equal(weeks.length, 29);
  assert.equal(weeks.reduce((sum, item) => sum + item.count, 0), days.reduce((sum, item) => sum + item.count, 0));
  assert.equal(toBuckets(days.slice(0, 30)).length, 30);
});

test('the scale covers the peak with a whole middle step', () => {
  for (let peak = 0; peak < 3000; peak++) { const top = scaleTop(peak); assert.ok(top >= peak && top % 2 === 0, `${peak} -> ${top}`); }
});

test('parameters survive the row editor', () => {
  const value = { hipMaxDeg: 125, on: true, name: 'abc', text: '12', quoted: '"x"', list: [1, 2], none: null, empty: '' };
  assert.deepEqual(fromRows(toRows(value)), value);
  assert.deepEqual(fromRows([{ key: 'a', value: '1,5' }, { key: '', value: '' }]), { a: 1.5 });
  assert.throws(() => fromRows([{ key: 'a', value: '1' }, { key: 'a', value: '2' }]));
  assert.throws(() => fromJson('[1]'));
  assert.throws(() => fromJson('{'));
});
