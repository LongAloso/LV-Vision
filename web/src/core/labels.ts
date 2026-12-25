import { behaviorText } from './behaviors.ts';

export type Tone = 'ok' | 'warning' | 'critical' | 'info' | 'muted';
interface Label { text: string; tone: Tone }

const severities: Record<string, Label> = {
  CRITICAL: { text: 'Nghiêm trọng', tone: 'critical' },
  WARNING: { text: 'Cảnh báo', tone: 'warning' },
  INFO: { text: 'Thông tin', tone: 'info' },
};
const alertStatuses: Record<string, Label> = {
  NEW: { text: 'Mới', tone: 'critical' },
  ACKNOWLEDGED: { text: 'Đã nhận', tone: 'info' },
  ASSIGNED: { text: 'Đã giao', tone: 'info' },
  CLOSED: { text: 'Đã đóng', tone: 'muted' },
  FALSE_POSITIVE: { text: 'Báo nhầm', tone: 'muted' },
};
export const severityOptions = Object.entries(severities).map(([value, { text }]) => ({ value, text }));
export const alertStatusOptions = Object.entries(alertStatuses).map(([value, { text }]) => ({ value, text }));
export const severityLabel = (code: string): Label => severities[code] || { text: code, tone: 'muted' };
export const alertStatusLabel = (code: string): Label => alertStatuses[code] || { text: code, tone: 'muted' };

/** Two letters for a round picture: first and last word of the name. */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/);
  return (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.trim().slice(0, 2)).toUpperCase();
}

const dateTime = new Intl.DateTimeFormat('vi-VN', {
  hour: '2-digit', minute: '2-digit', second: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' });
const time = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
const day = new Intl.DateTimeFormat('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' });
export const formatDateTime = (value: string) => dateTime.format(new Date(value));
export const formatTime = (value: string) => time.format(new Date(value));

export function formatDay(value: string, now = new Date()): string {
  const date = new Date(value);
  const days = Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 86400000);
  if (days === 0) return 'Hôm nay';
  if (days === 1) return 'Hôm qua';
  const text = day.format(date);
  return text[0].toUpperCase() + text.slice(1);
}

export function timeAgo(value: string, now = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - new Date(value).getTime()) / 1000));
  if (seconds < 60) return 'Vừa xong';
  if (seconds < 3600) return `${Math.floor(seconds / 60)} phút trước`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} giờ trước`;
  return `${Math.floor(seconds / 86400)} ngày trước`;
}

export function formatDuration(seconds: number): string {
  const total = Math.round(seconds);
  if (total < 60) return `${total} giây`;
  const minutes = Math.floor(total / 60);
  if (minutes < 60) return total % 60 ? `${minutes} phút ${total % 60} giây` : `${minutes} phút`;
  return `${Math.floor(minutes / 60)} giờ ${minutes % 60} phút`;
}

export function formatBytes(bytes: number): string {
  const megabytes = bytes / 1024 ** 2;
  return megabytes < 1024
    ? `${megabytes.toLocaleString('vi-VN', { maximumFractionDigits: 0 })} MB`
    : `${(megabytes / 1024).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} GB`;
}

/** How long the person has been sitting, when the detector sent it. */
export function dwellText(alert: { behaviorCode: string; metrics: Record<string, unknown> }): string {
  const seconds = alert.metrics?.dwellSec;
  return typeof seconds === 'number' ? `đã ${behaviorText(alert.behaviorCode).doing} ${formatDuration(seconds)}` : '';
}
