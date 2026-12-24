import assert from 'node:assert/strict';
import { test } from 'node:test';
import { accountError, areas, isSame, levelOf, passwordProblem, setLevel, summary } from '../src/modules/accounts/domain/access.ts';

const area = (id: string) => areas.find(item => item.id === id)!;

test('a level covers reading and changing, and says so again when read back', () => {
  for (const item of areas) {
    for (const level of ['none', 'read', 'manage'] as const) assert.equal(levelOf(setLevel([], item, level), item), level);
  }
  assert.deepEqual(setLevel([], area('Alert'), 'manage').sort(), ['Alert.Manage', 'Alert.Read']);
  assert.deepEqual(setLevel(['Camera.Read', 'Camera.Manage'], area('Camera'), 'read'), ['Camera.Read']);
});

test('permissions this screen does not show are never touched', () => {
  const hidden = ['Parts.Read', 'Documents.Create', 'Camera.Read'];
  assert.deepEqual(setLevel(hidden, area('Alert'), 'none'), hidden);
  assert.deepEqual(setLevel([...hidden, 'Alert.Read'], area('Alert'), 'none'), hidden);
});

test('half of account management is not shown as all of it', () => {
  const accounts = area('Users');
  assert.equal(levelOf(['Users.Read', 'Users.Manage', 'Roles.Read'], accounts), 'read');
  assert.equal(levelOf(['Users.Read'], accounts), 'none');
  assert.equal(levelOf(['Alert.Manage'], area('Alert')), 'manage');
});

test('a role is described in words', () => {
  assert.equal(summary([]), 'Chưa có quyền nào trong LV-Vision');
  assert.match(summary(['Camera.Read', 'Alert.Read', 'Alert.Manage']), /^Xem: camera.*Sửa: cảnh báo/);
});

test('passwords are held to the rules of the server', () => {
  assert.equal(passwordProblem('Kho-hang-2026', 'an'), '');
  for (const bad of ['Aa1!', 'kho-hang-2026', 'KHO-HANG-2026', 'Kho-hang-abc', 'Khohang2026', 'Kho hang-2026', 'Khohàng2026', `Aa1!${'x'.repeat(100)}`]) {
    assert.notEqual(passwordProblem(bad, 'an'), '', bad);
  }
  assert.notEqual(passwordProblem('Kho-hang-2026', 'kho-HANG-2026'), '');
});

test('the same account is recognised however its id is written', () => {
  assert.ok(isSame('A1B2-C3', 'a1b2c3'));
  assert.ok(!isSame('a1', 'a2') && !isSame('', ''));
});

test('answers of the account service become plain Vietnamese', () => {
  const answer = (data: unknown) => accountError({ response: { data } });
  assert.match(answer({ code: 'reauth_failed', message: 'x' }), /Mật khẩu của bạn/);
  assert.match(answer({ Code: 'validation_error', Errors: { Email: ['Email format is invalid'] } }), /Email/);
  assert.match(answer({ Code: 'unauthorized', Message: 'Current password is incorrect.' }), /hiện tại/);
  assert.equal(answer({ Code: 'conflict', Message: 'Email này đã có người dùng.' }), 'Email này đã có người dùng.');
  assert.equal(answer({ Code: 'internal_error', Message: 'An unexpected error occurred' }), '');
  assert.equal(accountError(new Error('x')), '');
});
