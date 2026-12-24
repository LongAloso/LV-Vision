import axios from 'axios';

export const http = axios.create({ timeout: 20000 });
http.interceptors.request.use(config => {
  const token = sessionStorage.getItem('lv-vision-token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/** Called when the server no longer accepts the session (expired, or opened on another device). */
export function onSessionLost(handler: () => void): void {
  http.interceptors.response.use(undefined, error => {
    // 'reauth…': the session is fine, only the password typed to confirm an action was wrong.
    const confirming = String(error?.response?.data?.code ?? '').startsWith('reauth');
    if (error?.response?.status === 401 && !confirming && !String(error.config?.url).includes('/auth/')) handler();
    return Promise.reject(error);
  });
}

const statusText: Record<number, string> = {
  401: 'Phiên đăng nhập đã hết. Hãy đăng nhập lại.',
  403: 'Tài khoản của bạn không có quyền làm việc này.',
  404: 'Không tìm thấy dữ liệu. Có thể mục này đã bị xóa.',
  502: 'Dịch vụ đang khởi động hoặc bị dừng. Thử lại sau ít phút.',
  503: 'Dịch vụ đang khởi động hoặc bị dừng. Thử lại sau ít phút.',
  504: 'Máy chủ phản hồi quá lâu. Hãy thử lại.',
};

export function errorText(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (error.code === 'ECONNABORTED') return 'Máy chủ phản hồi quá lâu. Hãy thử lại.';
    if (!error.response) return 'Không kết nối được máy chủ LV-Vision. Kiểm tra mạng rồi thử lại.';
    const { data, status } = error.response;
    const message = data?.message ?? data?.detail;
    if (typeof message === 'string' && message) return message;
    if (Array.isArray(message) && message[0]?.msg) {
      return `Dữ liệu chưa hợp lệ: ${String(message[0].msg).replace(/^Value error, /, '')}`;
    }
    return statusText[status] || `Máy chủ báo lỗi ${status}. Hãy thử lại.`;
  }
  return error instanceof Error ? error.message : 'Không làm được việc này. Hãy thử lại.';
}

/** Evidence and previews need the bearer token, so they are fetched and shown as object URLs. */
export async function evidenceUrl(path: string): Promise<string> {
  const response = await http.get(path, { responseType: 'blob' });
  return URL.createObjectURL(response.data);
}
