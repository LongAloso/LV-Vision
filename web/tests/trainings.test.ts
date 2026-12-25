import assert from 'node:assert/strict';
import test from 'node:test';
import { beforeStarting, bestRound, donePercent, durationText, expectedSeconds, secondsOfRound, stateOf, verdict, type Training } from '../src/modules/training/domain/trainings.ts';

const training = (changes: object) => ({ state: 'RUNNING', step: 'LEARNING', pausing: false, rounds: [], share: 0, roundsWanted: 10, secondsLeft: null, exam: null, before: null, ...changes }) as unknown as Training;
const on = { on: true, card: 'GTX' }; const off = { on: false, card: null };

test('a training computer that is off is not mistaken for one that works', () => {
  assert.equal(stateOf(training({}), on).text, 'Đang học');
  assert.equal(stateOf(training({}), off).text, 'Máy huấn luyện đang tắt');
  assert.equal(stateOf(training({ state: 'WAITING' }), { on: true, card: null }).text, 'Chờ máy huấn luyện');
  assert.equal(stateOf(training({ state: 'DONE' }), off).text, 'Xong');
  assert.equal(stateOf(training({ pausing: true }), on).text, 'Sắp tạm dừng');
});

test('times are said roughly', () => {
  assert.deepEqual([20, 60, 3540, 3600, 5000, 7300, 86400].map(durationText),
    ['chưa tới 1 phút', '1 phút', '59 phút', '1 giờ', '1 giờ 30 phút', '2 giờ', '24 giờ']);
  assert.equal(expectedSeconds(2000, 416, 30, { speeds: { 416: 20 }, roundExtraSeconds: 15 }), 3450);
});

test('progress counts the round it is in', () => {
  const rounds = [{ round: 1, seconds: 100, score: .2 }, { round: 2, seconds: 60, score: .5 }];
  assert.equal(donePercent(training({ rounds, share: .5 })), 25);
  assert.equal(donePercent(training({ rounds, share: .5, state: 'PAUSED' })), 20);
  assert.equal(secondsOfRound(training({ rounds, share: .5 })), 40);
  assert.equal(secondsOfRound(training({ share: .5, secondsLeft: 950 })), 50);
  assert.equal(secondsOfRound(training({})), null);
  assert.equal(bestRound(rounds)!.round, 2);
  assert.equal(bestRound([]), null);
});

test('what is lacking is said before hours are spent', () => {
  const part = (pictures: number, ...boxes: number[]) => ({ pictures, sources: 1, boxes });
  assert.deepEqual(beforeStarting({ LEARN: part(900, 500, 60), CHECK: part(9, 1, 1), EXAM: part(9, 5, 0) }, ['A', 'B']), []);
  const lines = beforeStarting({ LEARN: part(20, 30, 60), CHECK: part(9, 1, 1), EXAM: part(9, 0, 0) }, ['A', 'B']);
  assert.equal(lines.length, 3);
  assert.match(lines[1], /: A\./);
});

test('better, worse or a bit of both', () => {
  const said = (now: number[], old: number[] | null) => verdict(training({ exam: { foundPercent: now[0], rightPercent: now[1] }, before: old && { foundPercent: old[0], rightPercent: old[1] } }));
  assert.equal(said([80, 90], [70, 90]), 'Tốt hơn bản đang chọn.');
  assert.equal(said([60, 90], [70, 90]), 'Kém hơn bản đang chọn.');
  assert.equal(said([70, 90], [70, 90]), 'Bằng bản đang chọn.');
  assert.match(said([80, 50], [70, 90]), /báo nhầm cũng nhiều hơn/);
  assert.match(said([50, 95], [70, 90]), /bỏ sót nhiều hơn/);
  assert.match(said([80, 90], null), /Chưa có bản nào/);
  assert.equal(verdict(training({})), '');
});
