/** Model versions in words. Pure, so it can be tested without a browser. */
import type { Tone } from '../../../core/labels';

export interface ModelVersion {
  id: string; purpose: string; purposeName: string; version: number; state: 'WAITING' | 'ACTIVE' | 'RETIRED';
  classes: string[]; width: number; height: number; sha256: string; sizeBytes: number;
  learnedFrom: string; license: string; note: string; foundPercent: number | null; rightPercent: number | null;
  createdBy: string; createdAt: string; usedBy: string | null; usedSince: string | null; fileMissing: boolean;
  exam: Exam | null;
}
/** Measured by this system on the exam part of a dataset, unlike the percentages somebody typed in. */
export interface Exam { foundPercent: number | null; rightPercent: number | null; confidence: number; releaseId: string; release: number; dataset: string }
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

export const scoreOf = (item: ModelVersion): { foundPercent: number | null; rightPercent: number | null } => item.exam ?? item;
/** Where the score comes from, for below the numbers. */
export const scoreSource = (item: ModelVersion) => item.exam ? `Đo trên ${item.exam.dataset}, bản ${item.exam.release}`
  : item.foundPercent === null && item.rightPercent === null ? '' : 'Tự nhập';
const sameExam = (one: ModelVersion, other: ModelVersion) => one.exam?.releaseId === other.exam?.releaseId;

/** What somebody should know before choosing `next` instead of `current`. */
export function choosing(next: ModelVersion, current?: ModelVersion): string {
  const mine = scoreOf(next); const theirs = current && scoreOf(current);
  const worse = (['foundPercent', 'rightPercent'] as const).filter(key =>
    mine[key] !== null && theirs && theirs[key] !== null && mine[key]! < theirs[key]!);
  const words = { foundPercent: 'tìm ra', rightPercent: 'báo đúng' };
  if (mine.foundPercent === null || mine.rightPercent === null) return 'Bản này chưa đủ điểm thi, nên chưa biết nó nhận đúng tới đâu.';
  return worse.length ? `Bản này kém hơn bản đang chọn: ${worse.map(key =>
    `${words[key]} ${percent(mine[key])}, bản đang chọn ${percent(theirs![key])}`).join('; ')}.${
    sameExam(next, current!) ? '' : ' Hai bản không được chấm trên cùng phần thi, nên con số chỉ để tham khảo.'}` : '';
}
