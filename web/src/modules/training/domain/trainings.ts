/** Trainings in words and numbers. Pure, so it can be tested without a browser. */
import type { Tone } from '../../../core/labels';
import type { PartCount, Score } from '../../datasets/domain/datasets';

export interface Round { round: number; seconds: number; score: number }
export interface ExamResult extends Score {
  modelName: string; confidence: number; kinds: (Score & { kind: number })[]; sources: (Score & { name: string; pictures: number })[];
}
export interface Training {
  id: string; datasetId: string; dataset: string; release: number; classes: string[]; pictures: number; purpose: string; size: number;
  roundsWanted: number; state: 'WAITING' | 'RUNNING' | 'PAUSED' | 'EXAMINING' | 'DONE' | 'STOPPED' | 'FAILED'; pausing: boolean;
  step: 'PREPARING' | 'LEARNING' | 'SENDING' | 'PAUSED' | 'FAILED' | null; rounds: Round[]; share: number; speed: number | null; batch: number | null;
  problem: string | null; modelId: string | null; createdBy: string; createdAt: string; finishedAt: string | null; secondsLeft: number | null;
  exam: ExamResult | null; before: ExamResult | null;
}
export interface WorkerState { on: boolean; card: string | null }
export interface TrainingList { items: Training[]; worker: WorkerState; speeds: Record<string, number>; roundExtraSeconds: number }

export const sizes = [{ value: 416, text: 'Nhanh', hint: 'Đủ cho vật gần hoặc vừa.' }, { value: 640, text: 'Kỹ', hint: 'Thấy vật nhỏ và xa tốt hơn, học lâu hơn khoảng hai lần rưỡi.' }] as const;
export const isOpen = (item: Training) => ['WAITING', 'RUNNING', 'PAUSED', 'EXAMINING'].includes(item.state);

export function stateOf(item: Training, worker: WorkerState): { text: string; tone: Tone } {
  const ready = worker.on && !!worker.card;
  if (item.state === 'WAITING') return ready ? { text: 'Sắp bắt đầu', tone: 'info' } : { text: 'Chờ máy huấn luyện', tone: 'warning' };
  if (item.state === 'RUNNING') {
    if (!ready) return { text: 'Máy huấn luyện đang tắt', tone: 'warning' };
    if (item.pausing) return { text: 'Sắp tạm dừng', tone: 'warning' };
    return { text: item.step === 'LEARNING' ? 'Đang học' : item.step === 'SENDING' ? 'Đang gửi model' : 'Đang chuẩn bị ảnh', tone: 'info' };
  }
  return { PAUSED: { text: 'Đang tạm dừng', tone: 'warning' as Tone }, EXAMINING: { text: 'Đang chấm điểm', tone: 'info' as Tone },
    DONE: { text: 'Xong', tone: 'ok' as Tone }, STOPPED: { text: 'Đã dừng hẳn', tone: 'muted' as Tone }, FAILED: { text: 'Bị lỗi', tone: 'critical' as Tone } }[item.state];
}

/** Rounded on purpose: it is an estimate. */
export function durationText(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 1) return 'chưa tới 1 phút';
  if (minutes < 60) return `${minutes} phút`;
  const quarter = Math.round(minutes / 15) * 15; const hours = Math.floor(quarter / 60); const rest = quarter % 60;
  return rest ? `${hours} giờ ${rest} phút` : `${hours} giờ`;
}
export function expectedSeconds(pictures: number, size: number, rounds: number, list: Pick<TrainingList, 'speeds' | 'roundExtraSeconds'>): number {
  return rounds * (pictures / list.speeds[size] + list.roundExtraSeconds);
}

export const donePercent = (item: Training) => Math.min(100, Math.floor(100 * (item.rounds.length + (item.state === 'RUNNING' ? item.share : 0)) / item.roundsWanted));
export function secondsOfRound(item: Training): number | null {
  if (!item.rounds.length) return item.secondsLeft === null ? null : item.secondsLeft / Math.max(.01, item.roundsWanted - item.share) * (1 - item.share);
  return item.rounds.reduce((sum, round) => sum + round.seconds, 0) / item.rounds.length * (1 - item.share);
}
export const bestRound = (rounds: Round[]) => rounds.reduce<Round | null>((best, round) => !best || round.score > best.score ? round : best, null);
export const scoreText = (score: number) => `${Math.round(score * 100)}%`;

export const FEW_PICTURES = 300;
/** What to know before spending hours on it. */
export function beforeStarting(parts: Record<'LEARN' | 'CHECK' | 'EXAM', PartCount>, classes: string[]): string[] {
  const things = parts.EXAM.boxes.reduce((sum, count) => sum + count, 0);
  const rare = classes.filter((_, kind) => parts.LEARN.boxes[kind] < 50);
  return [
    ...(parts.LEARN.pictures < FEW_PICTURES ? [`Phần học mới có ${parts.LEARN.pictures} ảnh. Dưới ${FEW_PICTURES} ảnh thì model thường chỉ nhận đúng ở cảnh giống ảnh đã học.`] : []),
    ...(rare.length ? [`Còn ít khung để học: ${rare.join(', ')}. Mỗi loại nên có vài trăm khung.`] : []),
    ...(!things ? ['Phần thi không có vật nào, nên học xong sẽ không chấm được là model tìm ra bao nhiêu.'] : []),
  ];
}

/** One sentence: is the new version better than the one in use? */
export function verdict(item: Training): string {
  const now = item.exam; const old = item.before;
  if (!now) return '';
  if (now.foundPercent === null) return 'Phần thi không có vật nào nên chưa so được.';
  if (!old || old.foundPercent === null) return 'Chưa có bản nào đang được chọn để so.';
  const better = (['foundPercent', 'rightPercent'] as const).map(key => Math.sign((now[key] ?? 0) - (old[key] ?? 0)));
  if (better.every(sign => sign === 0)) return 'Bằng bản đang chọn.';
  if (better.every(sign => sign >= 0)) return 'Tốt hơn bản đang chọn.';
  if (better.every(sign => sign <= 0)) return 'Kém hơn bản đang chọn.';
  return better[0] > 0 ? 'Tìm ra nhiều hơn bản đang chọn, nhưng báo nhầm cũng nhiều hơn.' : 'Báo nhầm ít hơn bản đang chọn, nhưng bỏ sót nhiều hơn.';
}
