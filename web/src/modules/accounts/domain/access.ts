/** Accounts and roles in the words of this app. The account service is shared, so a role may also hold
 *  permissions of other systems: those are never shown here and never changed. */
export type Level = 'none' | 'read' | 'manage';
export interface Area { id: string; label: string; short: string; prefixes: string[]; read: string; manage: string }

export const areas: Area[] = [
  { id: 'Camera', label: 'Camera, địa điểm, vùng giám sát', short: 'camera', prefixes: ['Camera'],
    read: 'Xem hình trực tiếp và danh sách', manage: 'Thêm, sửa, xóa, bật và tắt camera, vẽ vùng' },
  { id: 'Alert', label: 'Cảnh báo, khắc phục, báo cáo', short: 'cảnh báo', prefixes: ['Alert'],
    read: 'Xem cảnh báo, ảnh, clip và báo cáo', manage: 'Xử lý, đóng, đánh dấu báo nhầm, chọn điện thoại nhận tin' },
  { id: 'Behavior', label: 'Danh mục hành vi', short: 'danh mục hành vi', prefixes: ['Behavior'],
    read: 'Xem các hành vi và thông số', manage: 'Sửa thông số nhận diện' },
  { id: 'Model', label: 'Model AI', short: 'model AI', prefixes: ['Model'],
    read: 'Xem các bản model và điểm thi', manage: 'Thêm, thử, chọn và xóa model' },
  { id: 'Users', label: 'Người dùng và vai trò', short: 'tài khoản', prefixes: ['Users', 'Roles'],
    read: 'Xem danh sách tài khoản', manage: 'Thêm, sửa, khóa tài khoản và đặt quyền. Đây là quyền của người quản trị' },
];

export function levelOf(permissions: string[], area: Area): Level {
  const has = (kind: string) => area.prefixes.every(prefix => permissions.includes(`${prefix}.${kind}`));
  if (has('Manage')) return 'manage';
  return area.prefixes.every(prefix => permissions.includes(`${prefix}.Read`) || permissions.includes(`${prefix}.Manage`)) ? 'read' : 'none';
}

export function setLevel(permissions: string[], area: Area, level: Level): string[] {
  const names = (kind: string) => area.prefixes.map(prefix => `${prefix}.${kind}`);
  const all = [...names('Read'), ...names('Manage')];
  return [...permissions.filter(name => !all.includes(name)),
    ...(level === 'none' ? [] : names('Read')), ...(level === 'manage' ? names('Manage') : [])];
}

export function summary(permissions: string[]): string {
  const list = (level: Level) => areas.filter(area => levelOf(permissions, area) === level).map(area => area.short).join(', ');
  return [['Xem', list('read')], ['Sửa', list('manage')]].filter(([, names]) => names)
    .map(([word, names]) => `${word}: ${names}`).join('. ') || 'Chưa có quyền nào trong LV-Vision';
}

export const passwordRules = 'Từ 8 ký tự, có chữ hoa, chữ thường, số và ký tự đặc biệt như ! @ # -, không có khoảng trắng.';
/** The rules of the server (PasswordValidationExtensions), so the answer comes while typing. */
export function passwordProblem(password: string, userName = ''): string {
  if (password.length < 8 || password.length > 100 || /\s/.test(password) || !/[A-Z]/.test(password) || !/[a-z]/.test(password)
    || !/[0-9]/.test(password) || !/[!-/:-@[-`{-~]/.test(password)) return passwordRules;
  return password.toLowerCase() === userName.toLowerCase() ? 'Mật khẩu không được trùng tên đăng nhập.' : '';
}

/** The service writes the same id with or without dashes. */
export function isSame(one?: string, other?: string): boolean {
  const plain = (id = '') => id.replace(/-/g, '').toLowerCase();
  return !!plain(one) && plain(one) === plain(other);
}

const fields: Record<string, string> = {
  UserName: 'Tên đăng nhập cần từ 3 đến 50 ký tự.', FullName: 'Họ tên cần từ 2 ký tự trở lên.', Email: 'Email chưa đúng dạng.',
  Password: passwordRules, NewPassword: passwordRules, Name: 'Tên vai trò cần từ 2 đến 100 ký tự.', Description: 'Ghi chú dài quá 500 ký tự.',
};
/** What the account service refused, in Vietnamese; empty when it is not one of its own answers. */
export function accountError(cause: unknown): string {
  const data = (cause as { response?: { data?: Record<string, unknown> } })?.response?.data;
  const code = String(data?.code ?? data?.Code ?? '');
  if (code.startsWith('reauth')) return 'Mật khẩu của bạn chưa đúng. Hãy nhập lại mật khẩu bạn dùng để đăng nhập.';
  if (code === 'validation_error') {
    return Object.keys((data?.Errors ?? {}) as object).map(name => fields[name] || `Trường ${name} chưa đúng.`).join(' ') || 'Dữ liệu chưa hợp lệ.';
  }
  if (code === 'unauthorized') return 'Mật khẩu hiện tại chưa đúng.';
  return code === 'conflict' ? String(data?.Message ?? '') : '';
}
