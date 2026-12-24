import assert from 'node:assert/strict';
import { test } from 'node:test';
import { navGroups } from '../src/layout/navigation.ts';
import { endedText, timeLeft, usageWarning } from '../src/modules/phones/domain/phones.ts';

test('the page warns before the messages of the month run out', () => {
  assert.equal(usageWarning(2399, 3000), '');
  assert.match(usageWarning(2400, 3000), /80%/);
  assert.match(usageWarning(2850, 3000), /chỉ gửi chữ/);
});

test('a code shows how long it still works and never less than nothing', () => {
  const now = Date.parse('2026-12-24T10:00:00Z');
  assert.equal(timeLeft('2026-12-24T10:04:05Z', now), '4:05');
  assert.equal(timeLeft('2026-12-24T09:59:00Z', now), '0:00');
});

test('every way a code can end is explained', () => {
  for (const state of ['EXPIRED', 'REFUSED', 'NONE'] as const) assert.match(endedText[state]!, /tạo mã mới/);
});

test('only people who manage alerts see the page in the menu', () => {
  const item = navGroups.flatMap(group => group.items).find(entry => entry.to === '/phones');
  assert.equal(item?.permission, 'Alert.Manage');
});
