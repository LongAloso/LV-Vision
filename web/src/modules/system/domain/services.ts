/** What each service does for the person reading the page, and what stops when it stops. */
const services: Record<string, { name: string; impact: string }> = {
  identity: { name: 'Đăng nhập', impact: 'Không ai đăng nhập được.' },
  gateway: { name: 'Cổng kết nối', impact: 'Trang web không lấy được dữ liệu.' },
  'camera-service': { name: 'Quản lý camera', impact: 'Không xem hoặc sửa được camera và vùng giám sát.' },
  'detection-sitting': { name: 'Phát hiện người ngồi', impact: 'Không phát hiện được vi phạm mới.' },
  'alert-service': { name: 'Cảnh báo', impact: 'Không lưu và không xem được cảnh báo.' },
  'report-service': { name: 'Báo cáo', impact: 'Không mở được các trang báo cáo.' },
  'notification-service': { name: 'Thông báo', impact: 'Không có thông báo tức thời trên web.' },
  redis: { name: 'Hàng đợi (Redis)', impact: 'Cảnh báo và clip bị chậm hoặc dừng.' },
  postgres: { name: 'Cơ sở dữ liệu', impact: 'Không đọc và không lưu được dữ liệu.' },
};
export const serviceInfo = (key: string) => services[key] || { name: key, impact: '' };

const queues: Record<string, string> = {
  'analytics:events': 'Sự kiện phát hiện', 'vision:clip:jobs': 'Yêu cầu cắt clip', 'notifications:events': 'Thông báo',
  'behavior:dryrun:jobs': 'Chạy thử hành vi', 'plc:commands': 'Lệnh thiết bị PLC',
};
export const queueName = (key: string) => queues[key] || key;

export function loadLevel(percent: number): { text: string; tone: 'ok' | 'warning' | 'critical' } {
  if (percent >= 90) return { text: 'Quá cao', tone: 'critical' };
  if (percent >= 75) return { text: 'Khá cao', tone: 'warning' };
  return { text: 'Bình thường', tone: 'ok' };
}
