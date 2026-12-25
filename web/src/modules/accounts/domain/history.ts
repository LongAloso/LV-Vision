import { areas } from './access.ts';
import type { Change } from './types';

const actions: Record<string, [text: string, icon: string]> = {
  created: ['Tạo mới', 'pi-plus'], updated: ['Sửa', 'pi-pencil'], deleted: ['Xóa', 'pi-trash'],
  locked: ['Khóa tài khoản', 'pi-lock'], unlocked: ['Mở khóa tài khoản', 'pi-lock-open'], signed_out: ['Buộc đăng xuất', 'pi-sign-out'],
};
const fieldNames: Record<string, string> = {
  fullName: 'Họ tên', email: 'Email', phoneNumber: 'Điện thoại', description: 'Ghi chú', roles: 'Vai trò', permissions: 'Quyền',
};
export const actionText = (action: string) => actions[action]?.[0] ?? action;
export const actionIcon = (action: string) => actions[action]?.[1] ?? 'pi-circle';

/** "Alert.Manage" → "sửa cảnh báo". Permissions of other systems are only counted. */
export function permissionWords(codes: string[]): string {
  const words = areas.flatMap(area => (['Read', 'Manage'] as const)
    .filter(kind => area.prefixes.some(prefix => codes.includes(`${prefix}.${kind}`)))
    .map(kind => `${kind === 'Read' ? 'xem' : 'sửa'} ${area.short}`));
  const known = areas.flatMap(area => area.prefixes.flatMap(prefix => [`${prefix}.Read`, `${prefix}.Manage`]));
  const others = codes.filter(code => !known.includes(code)).length;
  return [...words, ...(others ? [`${others} quyền của hệ thống khác`] : [])].join(', ');
}

export function fieldLines(change: Pick<Change, 'fields'>): string[] {
  return change.fields.map(({ field, removed, added }) => {
    if (field === 'password') return 'Đổi mật khẩu';
    const name = fieldNames[field] ?? field;
    if (field === 'roles' || field === 'permissions') {
      const words = field === 'roles' ? (list: string[]) => list.join(', ') : permissionWords;
      return `${name}: ${[added.length && `thêm ${words(added)}`, removed.length && `bỏ ${words(removed)}`].filter(Boolean).join('; ')}`;
    }
    return `${name}: ${removed[0] ?? 'trống'} → ${added[0] ?? 'trống'}`;
  });
}
