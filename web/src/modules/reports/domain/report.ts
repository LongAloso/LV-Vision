export interface Bucket { from: string; to: string; count: number }

const vietnamDay = (time: number) => new Date(time + 7 * 3600000).toISOString().slice(0, 10);

/** The report service counts Vietnamese days, whatever time zone this browser is in. */
export function lastDays(count: number, now = new Date()): { from: string; to: string } {
  return { from: vietnamDay(now.getTime() - (count - 1) * 86400000), to: vietnamDay(now.getTime()) };
}

export function periodProblem(from: string, to: string): string {
  if (!from || !to) return 'Hãy chọn cả ngày bắt đầu và ngày kết thúc.';
  const days = (Date.parse(to) - Date.parse(from)) / 86400000;
  if (days < 0) return 'Ngày bắt đầu phải trước ngày kết thúc.';
  if (days > 365) return 'Chỉ xem được tối đa 366 ngày một lần.';
  return '';
}

export const falseAlarmRate = ({ handled, falsePositive }: { handled: number; falsePositive: number }): string =>
  handled ? `${Math.round(falsePositive / handled * 100)}%` : 'Chưa đủ dữ liệu';

/** One bar a day up to three months, then one bar a week, so bars stay wide enough to read. */
export function toBuckets(daily: { day: string; count: number }[]): Bucket[] {
  const size = daily.length > 92 ? 7 : 1;
  const buckets: Bucket[] = [];
  for (let i = 0; i < daily.length; i += size) {
    const days = daily.slice(i, i + size);
    buckets.push({ from: days[0].day, to: days[days.length - 1].day, count: days.reduce((sum, item) => sum + item.count, 0) });
  }
  return buckets;
}

/** Round top of the scale with whole-number steps. */
export function scaleTop(peak: number): number {
  if (peak <= 4) return 4;
  const unit = 10 ** Math.floor(Math.log10(peak));
  for (const step of [1, 2, 3, 4, 5, 6, 8, 10]) if (step * unit >= peak && (step * unit) % 2 === 0) return step * unit;
  return 10 * unit;
}

const [weekday, short] = [{ weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' }, { day: '2-digit', month: '2-digit' }]
  .map(options => new Intl.DateTimeFormat('vi-VN', { ...options, timeZone: 'UTC' } as Intl.DateTimeFormatOptions));
export const shortDay = (day: string) => short.format(new Date(day)).replace('-', '/');
export const fullDay = (day: string) => weekday.format(new Date(day));
export const bucketName = (bucket: Bucket) =>
  bucket.from === bucket.to ? fullDay(bucket.from) : `${shortDay(bucket.from)} đến ${shortDay(bucket.to)}`;
