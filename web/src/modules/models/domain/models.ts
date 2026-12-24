/** Model versions in words. Pure, so it can be tested without a browser. */
import type { Tone } from '../../../core/labels';

export interface ModelVersion {
  id: string; purpose: string; purposeName: string; version: number; state: 'WAITING' | 'ACTIVE' | 'RETIRED';
  classes: string[]; width: number; height: number; sha256: string; sizeBytes: number;
  learnedFrom: string; license: string; note: string; foundPercent: number | null; rightPercent: number | null;
  createdBy: string; createdAt: string; usedBy: string | null; usedSince: string | null; fileMissing: boolean;
}
export interface BuiltIn { name: string; model: string; license: string; usedFor: string }
export interface ModelList { items: ModelVersion[]; builtIn: BuiltIn[]; maxBytes: number }
export interface Found { name: string; confidence: number; box: [number, number, number, number] }
export interface Trial { width: number; height: number; ms: number; boxes: Found[] }

export function byPurpose(items: ModelVersion[]): { purpose: string; name: string; versions: ModelVersion[] }[] {
  const groups = new Map<string, ModelVersion[]>();
  for (const item of items) groups.set(item.purpose, [...(groups.get(item.purpose) ?? []), item]);
  return [...groups].map(([purpose, versions]) => ({ purpose, name: versions[0].purposeName, versions }));
}

export function stateOf(item: ModelVersion): { text: string; tone: Tone } {
  if (item.fileMissing) return { text: 'Mất file', tone: 'critical' };
  return { ACTIVE: { text: 'Đang chọn', tone: 'ok' as Tone }, WAITING: { text: 'Chờ duyệt', tone: 'warning' as Tone },
    RETIRED: { text: 'Bản cũ', tone: 'muted' as Tone } }[item.state];
}

export const percent = (value: number | null) => value === null ? 'Chưa thi' : `${value.toLocaleString('vi-VN')}%`;

export function classesText(classes: string[], most = 4): string {
  const rest = classes.length - most;
  return classes.slice(0, most).join(', ') + (rest > 0 ? ` và ${rest} loại khác` : '');
}

/** What somebody should know before choosing `next` instead of `current`. */
export function choosing(next: ModelVersion, current?: ModelVersion): string {
  const worse = (['foundPercent', 'rightPercent'] as const).filter(key =>
    next[key] !== null && current && current[key] !== null && next[key]! < current[key]!);
  const words = { foundPercent: 'tìm ra', rightPercent: 'báo đúng' };
  if (next.foundPercent === null || next.rightPercent === null) return 'Bản này chưa đủ điểm thi, nên chưa biết nó nhận đúng tới đâu.';
  return worse.length ? `Bản này kém hơn bản đang chọn: ${worse.map(key =>
    `${words[key]} ${percent(next[key])}, bản đang chọn ${percent(current![key])}`).join('; ')}.` : '';
}
