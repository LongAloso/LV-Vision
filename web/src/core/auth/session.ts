import { reactive } from 'vue';
import { http } from '../api/http';

export interface User { userId: string; userName?: string; fullName?: string; permissions: string[]; isActive: boolean }
const tokenKey = 'lv-vision-token';
export const session = reactive<{ token: string; user: User | null }>({
  token: sessionStorage.getItem(tokenKey) || '', user: null,
});

export function can(permission: string): boolean {
  return !!session.user?.permissions.includes(permission);
}

/** A screen opens with its Read permission, or with the matching Manage permission. */
export function canOpen(permission?: string): boolean {
  return !permission || can(permission) || can(permission.replace('.Read', '.Manage'));
}

/**
 * Signs in. With a first or expired password (90 days) the server accepts nothing but a new one: then
 * nobody is signed in yet and the answer is a token that is only good for changing the password.
 */
export async function login(name: string, password: string): Promise<string> {
  const { data } = await http.post('/identityservice/api/auth/login',
    { userNameOrEmail: name, password });
  const token = data.accessToken || data.token;
  if (data.mustChangePassword) return token;
  session.token = token;
  sessionStorage.setItem(tokenKey, token);
  await loadUser();
  return '';
}

export async function loadUser(): Promise<User | null> {
  if (!session.token) return null;
  try {
    const { data } = await http.get<User>('/identityservice/api/auth/me');
    session.user = data;
    return data;
  } catch {
    logout();
    return null;
  }
}

export function logout(): void {
  session.token = '';
  session.user = null;
  sessionStorage.removeItem(tokenKey);
}
