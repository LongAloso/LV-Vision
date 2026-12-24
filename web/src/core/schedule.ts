/** The hours a zone is watched, in Vietnamese time whatever this browser's time zone is. */
export interface Schedule {
  /** 1 is Monday, 7 is Sunday. */
  days: number[];
  start: string;
  /** Earlier than `start` means the next morning; the same as `start` means 24 hours. */
  end: string;
}

const VIETNAM_MS = 7 * 3600000;
export const dayNames = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
export const usualHours = (): Schedule => ({ days: [1, 2, 3, 4, 5, 6, 7], start: '18:00', end: '06:00' });

/** Same rule as the detector (scenario_runtime.on_duty): a night belongs to the day it starts. */
export function onDuty(schedule: Schedule | null | undefined, now = Date.now()): boolean {
  if (!schedule) return true;
  const moment = new Date(now + VIETNAM_MS);
  const clock = moment.toISOString().slice(11, 16);
  const today = moment.getUTCDay() || 7;
  const { days, start, end } = schedule;
  if (start < end) return days.includes(today) && clock >= start && clock < end;
  return (days.includes(today) && clock >= start) || (days.includes(today - 1 || 7) && clock < end);
}

export function scheduleProblem(schedule: Schedule | null): string {
  if (!schedule) return '';
  if (!schedule.start || !schedule.end) return 'Hãy chọn cả giờ bắt đầu và giờ kết thúc.';
  return schedule.days.length ? '' : 'Hãy chọn ít nhất một ngày trong tuần.';
}

export function scheduleText(schedule: Schedule | null | undefined): string {
  if (!schedule) return 'Suốt ngày đêm';
  const { start, end } = schedule;
  const days = [...schedule.days].sort((a, b) => a - b);
  const inRow = days.length > 2 && days[days.length - 1] - days[0] === days.length - 1;
  const dayText = days.length === 7 ? 'hằng ngày' : inRow ? `${dayNames[days[0] - 1]} đến ${dayNames[days[days.length - 1] - 1]}`
    : days.map(day => dayNames[day - 1]).join(', ');
  const hours = start === end ? (start === '00:00' ? 'Cả ngày' : `24 giờ từ ${start}`) : `${start} đến ${end}${end < start ? ' hôm sau' : ''}`;
  return `${hours}, ${dayText}`;
}
