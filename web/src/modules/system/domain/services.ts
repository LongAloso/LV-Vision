import type { Outside } from '../../../core/api/types';
import type { Tone } from '../../../core/labels';

/** What each service does for the person reading the page, and what stops when it stops. */
const services: Record<string, { name: string; impact: string }> = {
  identity: { name: 'Đăng nhập', impact: 'Không ai đăng nhập được.' },
  gateway: { name: 'Cổng kết nối', impact: 'Trang web không lấy được dữ liệu.' },
  'camera-service': { name: 'Quản lý camera', impact: 'Không xem hoặc sửa được camera và vùng giám sát.' },
  'detection-pose': { name: 'Phát hiện hành vi', impact: 'Không phát hiện được vi phạm mới.' },
  'alert-service': { name: 'Cảnh báo', impact: 'Không lưu và không xem được cảnh báo.' },
  'report-service': { name: 'Báo cáo', impact: 'Không mở được các trang báo cáo.' },
  'notification-service': { name: 'Thông báo', impact: 'Không có thông báo tức thời trên web.' },
  'model-service': { name: 'Model AI', impact: 'Không xem và không đổi được model. Camera vẫn được giám sát.' },
  redis: { name: 'Hàng đợi (Redis)', impact: 'Cảnh báo và clip bị chậm hoặc dừng.' },
  postgres: { name: 'Cơ sở dữ liệu', impact: 'Không đọc và không lưu được dữ liệu.' },
};
export const serviceInfo = (key: string) => services[key] || { name: key, impact: '' };

const queues: Record<string, string> = {
  'analytics:events': 'Sự kiện phát hiện', 'vision:clip:jobs': 'Yêu cầu cắt clip', 'notifications:events': 'Thông báo',
  'behavior:dryrun:jobs': 'Chạy thử hành vi', 'plc:commands': 'Lệnh thiết bị PLC',
};
export const queueName = (key: string) => queues[key] || key;

export function outsideState(outside: Outside): { text: string; tone: Tone; detail: string } {
  if (!outside.configured) return outside.problem === 'Địa chỉ báo không đúng dạng.' ? { text: 'Sai địa chỉ', tone: 'critical', detail: outside.problem }
    : { text: 'Chưa bật', tone: 'warning', detail: 'Máy này tắt, ngủ hoặc mất mạng thì không ai được báo.' };
  if (outside.problem) return { text: 'Có lỗi', tone: 'critical', detail: outside.problem };
  if (!outside.lastSentAt) return { text: 'Đang chờ lần đầu', tone: 'warning', detail: '' };
  return { text: 'Đang bật', tone: 'ok', detail: outside.broken.length ? `Đang hỏng: ${outside.broken.join(', ')}. Hỏng quá 5 phút thì có email.` : '' };
}

export function loadLevel(percent: number): { text: string; tone: 'ok' | 'warning' | 'critical' } {
  if (percent >= 90) return { text: 'Quá cao', tone: 'critical' };
  if (percent >= 75) return { text: 'Khá cao', tone: 'warning' };
  return { text: 'Bình thường', tone: 'ok' };
}
