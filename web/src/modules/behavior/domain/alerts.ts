import type { Alert } from '../../../core/api/types';

export const isOpen = (alert: Pick<Alert, 'status'>) => !['CLOSED', 'FALSE_POSITIVE'].includes(alert.status);

/** Zones that reported the same person at the same moment, because the zones overlap. */
export function samePerson(alert: Alert, others: Alert[]): string[] {
  const track = alert.metrics?.trackId;
  if (track === undefined) return [];
  return others.filter(item => item.id !== alert.id && item.cameraId === alert.cameraId && item.zoneId !== alert.zoneId
    && item.behaviorCode === alert.behaviorCode && item.metrics?.trackId === track
    && Math.abs(new Date(item.detectedAt).getTime() - new Date(alert.detectedAt).getTime()) < 3000)
    .map(item => item.zoneId);
}

/** The part of the picture around the person, padded and kept inside the frame. */
export function cropAround(bbox: number[], width: number, height: number, ratio: number) {
  const [x, y, boxWidth, boxHeight] = bbox;
  let cropHeight = Math.min(height, Math.max(boxHeight * 1.25, boxWidth * 1.25 / ratio, 40));
  let cropWidth = cropHeight * ratio;
  if (cropWidth > width) { cropWidth = width; cropHeight = cropWidth / ratio; }
  const place = (center: number, size: number, max: number) => Math.max(0, Math.min(max - size, center - size / 2));
  return { x: Math.round(place(x + boxWidth / 2, cropWidth, width)), y: Math.round(place(y + boxHeight / 2, cropHeight, height)),
    width: Math.round(cropWidth), height: Math.round(cropHeight) };
}

/** Measurements for people who tune the detector, with readable names. */
const metricNames: Record<string, string> = {
  torsoAngleDeg: 'Góc thân người', hipKneeAngleDeg: 'Góc hông và gối', motionPx: 'Độ dịch chuyển', maxMotionPx: 'Dịch chuyển lớn nhất',
  trackId: 'Số theo dõi người', episodeId: 'Mã lượt vi phạm', dwellSec: 'Thời gian vi phạm', repeat: 'Số lần nhắc lại',
  zoneMode: 'Cách xét vùng', template: 'Mẫu phát hiện',
};
export function metricRow(key: string, value: unknown): { name: string; value: string } {
  const unit = key.endsWith('Deg') ? '°' : key.endsWith('Px') ? ' điểm ảnh' : key.endsWith('Sec') ? ' giây' : '';
  const text = typeof value === 'number' && !key.endsWith('Id') ? value.toLocaleString('vi-VN') : typeof value === 'object' ? JSON.stringify(value) : String(value);
  return { name: metricNames[key] || key, value: `${text}${unit}` };
}
