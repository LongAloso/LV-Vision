/** Phones that get alerts through a Zalo bot. */
export type Wanted = 'CRITICAL' | 'WARNING';
export interface Phone { id: string; name: string; minSeverity: Wanted; withPhoto: boolean; problem: string | null }
export interface PhoneList { bot: { ready: boolean; name: string | null; problem: string | null; setup: boolean }; usage: { sent: number; limit: number }; people: Phone[] }
export interface Pairing { state: 'NONE' | 'WAITING' | 'PAIRED' | 'EXPIRED' | 'REFUSED'; name?: string | null; problem?: string | null; code?: string; until?: string }

export const wantedText: Record<Wanted, string> = { CRITICAL: 'Chỉ nghiêm trọng', WARNING: 'Tất cả cảnh báo' };

/** The free plan of the bot has a number of messages for each month. */
export function usageWarning(sent: number, limit: number): string {
  if (sent >= limit * .95) return 'Sắp hết số tin của tháng. Từ giờ chỉ gửi chữ, và chỉ cho cảnh báo nghiêm trọng.';
  if (sent >= limit * .8) return 'Đã dùng hơn 80% số tin của tháng. Hãy cho bớt người nhận “Tất cả cảnh báo”, hoặc tắt ảnh.';
  return '';
}

export function timeLeft(until: string, now: number): string {
  const seconds = Math.max(0, Math.round((Date.parse(until) - now) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

export const endedText: Partial<Record<Pairing['state'], string>> = {
  EXPIRED: 'Mã đã hết hạn. Hãy tạo mã mới.',
  REFUSED: 'Có người gửi sai mã 5 lần nên mã này đã bị hủy. Hãy tạo mã mới.',
  NONE: 'Mã này không còn dùng được. Hãy tạo mã mới.',
};
