import assert from 'node:assert/strict';
import { test } from 'node:test';
import { accountError, areas, boxCount, changesBetween, countHeld, flip, holds, isSame, levelOf, menuOf, passwordProblem, permissionsOfRoles, setAll, setLevel, summary } from '../src/modules/accounts/domain/access.ts';
import { fieldLines, permissionWords } from '../src/modules/accounts/domain/history.ts';
import { initials } from '../src/core/labels.ts';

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

test('a click on a box gives or takes a permission, and changing always includes seeing', () => {
  const alerts = area('Alert');
  assert.deepEqual(flip([], [], alerts, 'Manage').sort(), ['Alert.Manage', 'Alert.Read']);
  assert.deepEqual(flip(['Alert.Read', 'Alert.Manage'], [], alerts, 'Manage'), ['Alert.Read']);
  assert.deepEqual(flip(['Alert.Read', 'Alert.Manage', 'Parts.Read'], [], alerts, 'Read'), ['Parts.Read']);
  assert.ok(holds(['Alert.Manage'], alerts, 'Read') && !holds(['Alert.Read'], alerts, 'Manage'));
});

test('what a role gives already is not given to the person again', () => {
  const alerts = area('Alert');
  // Seeing comes from the role; taking the own permission to change away leaves nothing behind.
  const own = flip([], ['Alert.Read'], alerts, 'Manage');
  assert.ok(holds(own, alerts, 'Manage'));
  assert.deepEqual(flip(own, ['Alert.Read'], alerts, 'Manage'), []);
  const admin = setAll([], [], 'manage');
  assert.equal(countHeld(admin), boxCount);
  assert.deepEqual(setAll([], admin, 'manage'), []);
  assert.deepEqual(setAll([...admin, 'Parts.Read'], [], 'none'), ['Parts.Read']);
  assert.deepEqual(permissionsOfRoles(['A', 'B'], [{ name: 'A', permissions: ['x', 'y'] }, { name: 'B', permissions: ['y'] }, { name: 'C', permissions: ['z'] }]), ['x', 'y']);
});

test('the menu preview shows the pages those permissions open', () => {
  const pages = (permissions: string[]) => menuOf(permissions).flatMap(group => group.items.map(item => item.to));
  assert.deepEqual(pages([]), ['/guide']);
  assert.ok(pages(['Alert.Read']).includes('/alerts') && !pages(['Alert.Read']).includes('/phones'));
  assert.ok(pages(['Alert.Manage']).includes('/alerts') && pages(['Alert.Manage']).includes('/phones'));
});

test('a change is told in plain words, before saving and in the history', () => {
  const fields = changesBetween({ fullName: 'An', phoneNumber: '', roles: ['Mod'], permissions: ['Camera.Read'] },
    { fullName: ' An ', phoneNumber: '0912345678', roles: ['Mod', 'Trực'], permissions: [] });
  assert.deepEqual(fieldLines({ fields }), ['Điện thoại: trống → 0912345678', 'Vai trò: thêm Trực', 'Quyền: bỏ xem camera']);
  assert.deepEqual(fieldLines({ fields: [{ field: 'password', removed: [], added: [] }] }), ['Đổi mật khẩu']);
  assert.equal(permissionWords(['Users.Read', 'Roles.Read', 'Parts.Read', 'Gages.Read']), 'xem tài khoản, 2 quyền của hệ thống khác');
});

test('two letters stand for a name', () => {
  assert.equal(initials('Bùi Thị Thu Hằng'), 'BH');
  assert.equal(initials('admin'), 'AD');
});

test('a role is described in words', () => {
  assert.equal(summary([]), 'Chưa có quyền nào trong LV Vision');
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
