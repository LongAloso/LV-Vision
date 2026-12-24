import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Alert } from '../src/core/api/types.ts';
import { remember, waiting, withUpdate } from '../src/core/criticalAlerts.ts';

const now = Date.parse('2026-12-24T12:00:00Z');
const alert = (id: string, changes: Partial<Alert> = {}) =>
  ({ id, severity: 'CRITICAL', status: 'NEW', detectedAt: '2026-12-24T11:00:00Z', ...changes }) as Alert;
const ids = (alerts: Alert[]) => alerts.map(item => item.id);

test('only new critical alerts cover the pages, newest first', () => {
  const alerts = [alert('old', { detectedAt: '2026-12-24T10:00:00Z' }), alert('fall'), alert('sitting', { severity: 'WARNING' }),
    alert('handled', { status: 'ACKNOWLEDGED' }), alert('last-month', { detectedAt: '2026-11-24T11:00:00Z' })];
  assert.deepEqual(ids(waiting(alerts, [], now)), ['fall', 'old']);
  assert.deepEqual(ids(waiting(alerts, ['fall'], now)), ['old']);
});

test('live messages add a fall once and take it away when someone handles it', () => {
  let alerts = withUpdate([], alert('fall'));
  alerts = withUpdate(alerts, alert('fall', { clipStatus: 'READY' }));
  assert.deepEqual(ids(alerts), ['fall']);
  assert.deepEqual(withUpdate(alerts, alert('sitting', { severity: 'WARNING' })), alerts);
  assert.deepEqual(withUpdate(alerts, alert('fall', { status: 'FALSE_POSITIVE' })), []);
});

test('the list of seen alerts does not grow for ever', () => {
  let seen: string[] = [];
  for (let index = 0; index < 1000; index++) seen = remember(seen, String(index));
  assert.equal(seen.length, 300);
  assert.equal(seen.at(-1), '999');
  assert.deepEqual(remember(['a', 'b'], 'a'), ['b', 'a']);
});
