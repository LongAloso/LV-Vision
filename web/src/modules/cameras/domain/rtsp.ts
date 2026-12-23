/** Builds the camera address from fields a person can read off the camera or its app. */
export interface CameraBrand {
  id: string; name: string; user: string; userLocked?: boolean; path: string;
  secretLabel: string; secretHint: string;
}

export const cameraBrands: CameraBrand[] = [
  { id: 'ezviz', name: 'EZVIZ', user: 'admin', userLocked: true, path: '/ch1/main',
    secretLabel: 'Mã xác minh của camera',
    secretHint: 'Thường là 6 chữ in hoa trên tem dán ở camera. Đây không phải mật khẩu ứng dụng EZVIZ.' },
  { id: 'hikvision', name: 'Hikvision', user: 'admin', path: '/Streaming/Channels/101',
    secretLabel: 'Mật khẩu camera', secretHint: 'Mật khẩu đặt khi kích hoạt camera lần đầu.' },
  { id: 'dahua', name: 'Dahua, KBVision', user: 'admin', path: '/cam/realmonitor?channel=1&subtype=0',
    secretLabel: 'Mật khẩu camera', secretHint: 'Mật khẩu đặt khi kích hoạt camera lần đầu.' },
  { id: 'imou', name: 'Imou', user: 'admin', path: '/cam/realmonitor?channel=1&subtype=0',
    secretLabel: 'Mã an toàn (Safety Code)', secretHint: 'In trên tem dán ở camera, trừ khi bạn đã đổi mật khẩu thiết bị.' },
  { id: 'tapo', name: 'TP-Link Tapo', user: '', path: '/stream1',
    secretLabel: 'Mật khẩu tài khoản camera',
    secretHint: 'Tạo trong ứng dụng Tapo: Cài đặt camera, Nâng cao, Tài khoản camera.' },
  { id: 'other', name: 'Hãng khác', user: 'admin', path: '',
    secretLabel: 'Mật khẩu camera', secretHint: 'Để trống nếu camera không đặt mật khẩu.' },
];

export interface CameraAddress { host: string; port: number; user: string; secret: string; path: string }

export function buildRtspUrl({ host, port, user, secret, path }: CameraAddress): string {
  const login = user ? `${encodeURIComponent(user)}${secret ? `:${encodeURIComponent(secret)}` : ''}@` : '';
  const route = path.trim();
  return `rtsp://${login}${host.trim()}:${port}${route && !route.startsWith('/') ? '/' : ''}${route}`;
}

/** What is wrong with the address of the camera, or '' when it looks right. */
export function hostProblem(host: string): string {
  const value = host.trim();
  if (!value) return 'Hãy nhập địa chỉ IP của camera.';
  if (/^[a-z]+:\/\//i.test(value)) return 'Chỉ nhập địa chỉ IP, ví dụ 192.168.1.50. Nếu có sẵn cả đường dẫn, chọn “Dán đường dẫn có sẵn”.';
  if (/[\s/@:]/.test(value)) return 'Chỉ nhập địa chỉ IP, không kèm cổng hay dấu gạch chéo.';
  if (/^[\d.]+$/.test(value)) {
    const parts = value.split('.');
    if (parts.length !== 4 || parts.some(part => !/^\d{1,3}$/.test(part) || Number(part) > 255)) {
      return 'Địa chỉ IP gồm 4 số từ 0 đến 255, ví dụ 192.168.1.50.';
    }
  }
  return '';
}
