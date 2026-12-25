/** Datasets, releases and exams in words. Pure, so it can be tested without a browser. */
import type { Tone } from '../../../core/labels';
import type { Box } from './boxes';

export type Filter = 'all' | 'new' | 'doubt' | 'unsure' | 'approved';
export type State = 'NEW' | 'APPROVED' | 'UNSURE';
export type Part = 'LEARN' | 'CHECK' | 'EXAM';
export type Counts = Record<Filter, number> & { sizeBytes: number; sources: number };
export interface Dataset { id: string; name: string; classes: string[]; origin: string; license: string; createdBy: string; createdAt: string; counts: Counts }
export interface DatasetList { items: Dataset[]; usedBytes: number; maxBytes: number }
export interface Picture {
  id: string; position: number; state: State; source: string; width: number; height: number;
  boxes: Box[]; doubt: number | null; revision: number; reviewedBy: string | null; reviewedAt: string | null;
}
export interface PartCount { pictures: number; sources: number; boxes: number[] }
export interface Release {
  id: string; number: number; classes: string[]; parts: Record<Part, PartCount>; createdBy: string; createdAt: string;
  lacking: { part: Part; kinds: number[] }[];
}
export interface Score { real: number; found: number; said: number; foundPercent: number | null; rightPercent: number | null }
export interface Job {
  id: string; kind: 'LABEL' | 'EXAM'; releaseId: string | null; modelId: string; modelName: string; mapping: Record<string, number>;
  confidence: number; state: 'RUNNING' | 'DONE' | 'STOPPED' | 'FAILED'; total: number; done: number; problem: string | null;
  result: (Score & { kinds: (Score & { kind: number })[] }) | null; createdBy: string; createdAt: string; finishedAt: string | null;
}
export interface DatasetDetail extends Dataset { sourceNames: string[]; releases: Release[]; labelling: Job | null; exams: Job[] }

export const filters: { value: Filter; text: string }[] = [
  { value: 'all', text: 'Tất cả' }, { value: 'new', text: 'Chưa duyệt' }, { value: 'doubt', text: 'AI phân vân' },
  { value: 'unsure', text: 'Không chắc' }, { value: 'approved', text: 'Đã duyệt' }];

export function stateOf(picture: Pick<Picture, 'state' | 'boxes'>): { text: string; tone: Tone } {
  if (picture.state === 'APPROVED') return { text: picture.boxes.length ? 'Đã duyệt' : 'Không có gì', tone: 'ok' };
  return picture.state === 'UNSURE' ? { text: 'Không chắc', tone: 'warning' } : { text: 'Chưa duyệt', tone: 'muted' };
}

/** Names the usual models use for things people want to find here. */
const inVietnamese: Record<string, string[]> = {
  'cell phone': ['dien thoai', 'dien thoai di dong'], phone: ['dien thoai'], person: ['nguoi'], book: ['sach'], bottle: ['chai', 'chai nuoc'],
  cup: ['coc', 'ly'], laptop: ['may tinh xach tay'], chair: ['ghe'], car: ['o to', 'xe hoi'], motorcycle: ['xe may'], bicycle: ['xe dap'],
  truck: ['xe tai'], backpack: ['ba lo'], helmet: ['mu bao ho', 'mu bao hiem'], 'fire hydrant': ['tru cuu hoa'], dog: ['cho'], cat: ['meo'],
};
const plain = (text: string) => text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/[^a-z0-9]+/g, ' ').trim();

/** For each class of the dataset the class of the model that most likely means the same, or ''. */
export function matching(ours: string[], theirs: string[]): string[] {
  const free = new Set(theirs);
  return ours.map(name => {
    const wanted = plain(name);
    const match = [...free].find(theirName => plain(theirName) === wanted) ?? [...free].find(theirName => inVietnamese[theirName.toLowerCase()]?.includes(wanted));
    if (match) free.delete(match);
    return match ?? '';
  });
}

/** `chosen`: for each class of the dataset the class of the model, '' for none. */
export function mappingOf(chosen: string[]): { mapping: Record<string, number>; problem: string } {
  const mapping: Record<string, number> = {};
  for (const [kind, name] of chosen.entries()) {
    if (!name) continue;
    if (name in mapping) return { mapping: {}, problem: `“${name}” đang được chọn cho hai loại. Mỗi loại của model chỉ dùng một lần.` };
    mapping[name] = kind;
  }
  return { mapping, problem: Object.keys(mapping).length ? '' : 'Hãy chọn ít nhất một loại để AI tìm.' };
}

const partNames: Record<Part, string> = { LEARN: 'Phần học', CHECK: 'Phần chỉnh', EXAM: 'Phần thi' };
export const lackingText = (release: Release) => release.lacking.map(item =>
  `${partNames[item.part]} không có khung nào của ${item.kinds.map(kind => release.classes[kind]).join(', ')}.`);

/** With few real things in the exam one more or less changes the score a lot. */
export const FEW = 50;
export function examNotes(exams: Job[]): string[] {
  const done = exams.filter(exam => exam.state === 'DONE' && exam.result);
  const real = done.length ? done[0].result!.real : null;
  return [
    ...(real !== null && real < FEW ? [`Phần thi mới có ${real} vật, nên điểm còn dao động nhiều. Nên có từ ${FEW} vật trở lên.`] : []),
    ...(done.length >= 5 ? [`Phần thi này đã dùng ${done.length} lần. Thi nhiều lần rồi chọn bản cao nhất thì điểm sẽ đẹp hơn thực tế.`] : []),
  ];
}

export const donePercent = (job: Job) => job.total ? Math.floor(100 * job.done / job.total) : 0;

export const MOST_SHOTS = 2000;
/** Where to take pictures out of a video. The very end often has no picture any more. */
export function shotTimes(duration: number, every: number): number[] {
  if (!(duration > 0) || !Number.isFinite(duration) || !(every > 0)) return [];
  return Array.from({ length: Math.max(1, Math.ceil((duration - .1) / every)) }, (_, index) => index * every).slice(0, MOST_SHOTS);
}

/** "12 ảnh: the reason", once per reason. */
export function reasons(failures: { name: string; reason: string }[]): string[] {
  const names = new Map<string, string[]>();
  for (const { name, reason } of failures) names.set(reason, [...(names.get(reason) ?? []), name]);
  return [...names].map(([reason, all]) => `${all.slice(0, 3).join(', ')}${all.length > 3 ? ` và ${all.length - 3} ảnh khác` : ''}: ${reason}`);
}
