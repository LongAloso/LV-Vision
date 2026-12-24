/** How a camera's condition is put into words. Pure, so it can be tested without a browser. */
export type CameraState = 'live' | 'connecting' | 'unreachable' | 'stopped' | 'unknown';
export type Tone = 'ok' | 'warning' | 'critical' | 'muted';

export const stateLabels: Record<CameraState, { text: string; tone: Tone }> = {
  live: { text: 'Đang giám sát', tone: 'ok' },
  connecting: { text: 'Đang kết nối', tone: 'warning' },
  unreachable: { text: 'Không kết nối được', tone: 'critical' },
  stopped: { text: 'Đang dừng', tone: 'critical' },
  unknown: { text: 'Chưa rõ tình trạng', tone: 'muted' },
};
export const blindAdvice = 'Hình không có chi tiết nào nên hệ thống không phát hiện được gì. Kiểm tra camera có bị che, bị mờ, hoặc phòng quá tối.';

export const movedAdvice = 'Camera không còn nhìn đúng chỗ cũ nên vùng giám sát có thể đã lệch. Chỉnh lại camera, hoặc sửa vùng rồi bấm "Góc nhìn này là đúng".';

/** `onDuty` counts the zones inside their watching hours right now; without it all of them are. */
interface Condition { state: CameraState; zones: number; onDuty?: number; blind?: boolean; moved?: boolean; problem?: string }

/** Someone could really be noticed: there is a picture, it shows something, and a zone is on. */
export const isWatching = ({ state, zones, onDuty = zones, blind }: Condition) => state === 'live' && !blind && onDuty > 0;

export function describeCamera({ state, zones, onDuty = zones, blind, moved, problem }: Condition): { text: string; tone: Tone } {
  if (state === 'unreachable' && problem) return { text: problem, tone: 'critical' };
  if (state !== 'live') return stateLabels[state];
  if (blind) return { text: 'Không nhìn thấy gì', tone: 'critical' };
  if (moved && zones) return { text: 'Có thể đã bị xê dịch', tone: 'warning' };
  if (zones && !onDuty) return { text: 'Ngoài giờ giám sát', tone: 'muted' };
  return zones ? stateLabels.live : { text: 'Có hình, chưa có vùng', tone: 'warning' };
}
