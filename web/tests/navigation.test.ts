import assert from 'node:assert/strict';
import { test } from 'node:test';
import { navGroups, plain, plannedItems } from '../src/layout/navigation.ts';

test('menu search works without Vietnamese marks', () => {
  assert.equal(plain('Địa điểm'), 'dia diem');
  const labels = navGroups.flatMap(group => group.items.map(item => plain(item.label)));
  assert.ok(labels.includes('canh bao') && labels.includes('vung giam sat'));
});

test('a page that exists is no longer announced as coming', () => {
  const ready = navGroups.flatMap(group => group.items.map(item => plain(item.label)));
  assert.deepEqual(plannedItems.filter(item => ready.includes(plain(item))), []);
  assert.ok(ready.includes('nguoi dung') && ready.includes('huong dan su dung'));
});
