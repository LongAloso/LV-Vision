import assert from 'node:assert/strict';
import { test } from 'node:test';
import { navGroups } from '../src/layout/navigation.ts';
import { byPurpose, choosing, classesText, percent, stateOf, type ModelVersion } from '../src/modules/models/domain/models.ts';

const version = (changes: Partial<ModelVersion>): ModelVersion => ({ id: 'm', purpose: 'dien-thoai', purposeName: 'Điện thoại', version: 1,
  state: 'WAITING', classes: ['phone'], width: 416, height: 416, sha256: '', sizeBytes: 1, learnedFrom: '', license: '', note: '',
  foundPercent: 80, rightPercent: 90, createdBy: '', createdAt: '', usedBy: null, usedSince: null, fileMissing: false, ...changes });

test('choosing an unexamined or a worse version is never silent', () => {
  const current = version({ state: 'ACTIVE' });
  assert.match(choosing(version({ foundPercent: null }), current), /chưa đủ điểm thi/);
  assert.match(choosing(version({ rightPercent: null })), /chưa đủ điểm thi/);
  assert.equal(choosing(version({ foundPercent: 70, rightPercent: 95 }), current), 'Bản này kém hơn bản đang chọn: tìm ra 70%, bản đang chọn 80%.');
  assert.match(choosing(version({ foundPercent: 70, rightPercent: 0 }), current), /tìm ra 70%.*báo đúng 0%/);
  assert.equal(choosing(version({ foundPercent: 80, rightPercent: 91 }), current), '');
  assert.equal(choosing(version({})), '');
  assert.equal(choosing(version({}), version({ foundPercent: null })), '');
});

test('a lost file is shown before anything else, and no score is not a zero', () => {
  assert.equal(stateOf(version({ state: 'ACTIVE', fileMissing: true })).text, 'Mất file');
  assert.deepEqual(['WAITING', 'ACTIVE', 'RETIRED'].map(state => stateOf(version({ state } as Partial<ModelVersion>)).tone), ['warning', 'ok', 'muted']);
  assert.deepEqual([percent(null), percent(0), percent(81.5)], ['Chưa thi', '0%', '81,5%']);
});

test('versions stay together and long class lists stay short', () => {
  const groups = byPurpose([version({ version: 2 }), version({ purpose: 'mu', purposeName: 'Mũ' }), version({ version: 1 })]);
  assert.deepEqual(groups.map(group => [group.name, group.versions.length]), [['Điện thoại', 2], ['Mũ', 1]]);
  assert.equal(classesText(['a', 'b', 'c', 'd', 'e', 'f']), 'a, b, c, d và 2 loại khác');
  assert.equal(classesText(['a']), 'a');
});

test('the page needs its own right', () => {
  assert.equal(navGroups.flatMap(group => group.items).find(item => item.to === '/models')?.permission, 'Model.Read');
});
