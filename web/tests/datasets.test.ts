import assert from 'node:assert/strict';
import { test } from 'node:test';
import { navGroups } from '../src/layout/navigation.ts';
import { byArea, drawn, middleOf, moved, Steps, stretched, zoomed, type Box, type Corners } from '../src/modules/datasets/domain/boxes.ts';
import { examNotes, lackingText, mappingOf, matching, MOST_SHOTS, reasons, shotTimes, stateOf, type Job, type Release } from '../src/modules/datasets/domain/datasets.ts';

const size = { width: 1000, height: 500 };
const box = (...corners: Corners): Box => ({ kind: 0, box: corners, by: 'PERSON', confidence: null });

test('a box is drawn whichever way the hand goes, and never leaves the picture', () => {
  assert.deepEqual(drawn([100, 200], [40, 60], size), [40, 60, 100, 200]);
  assert.deepEqual(drawn([900, 400], [1200, -50], size), [900, 0, 1000, 400]);
  assert.equal(drawn([100, 100], [102, 300], size), null);
  assert.equal(drawn([1100, 100], [1300, 300], size), null);
});

test('moving keeps the size, stretching keeps the opposite corner', () => {
  assert.deepEqual(moved([10, 10, 60, 40], -50, 900, size), [0, 470, 50, 500]);
  assert.deepEqual(stretched([100, 100, 200, 200], 0, [50, 60], size), [50, 60, 200, 200]);
  assert.deepEqual(stretched([100, 100, 200, 200], 1, [250, 60], size), [100, 60, 250, 200]);
  assert.deepEqual(stretched([100, 100, 200, 200], 2, [2000, 2000], size), [100, 100, 1000, 500]);
  assert.deepEqual(stretched([100, 100, 200, 200], 3, [900, 0], size), [196, 100, 200, 104]);  // never inside out
});

test('zooming keeps the spot under the mouse and stays on the picture', () => {
  const whole = { x: 0, y: 0, width: 1000, height: 500 };
  const near = zoomed(whole, [250, 125], 2, size);
  assert.deepEqual(near, { x: 125, y: 62.5, width: 500, height: 250 });
  assert.deepEqual(zoomed(near, [130, 70], .1, size), whole);
  assert.equal(zoomed(whole, [1000, 500], 100, size).x, 875);
  assert.deepEqual(middleOf(near), [325, 162.5, 425, 212.5]);
});

test('a small box inside a large one stays within reach', () => {
  assert.deepEqual(byArea([box(10, 10, 20, 20), box(0, 0, 100, 100), box(5, 5, 50, 50)]), [1, 2, 0]);
});

test('undo and redo', () => {
  const steps = new Steps([]); const one = [box(0, 0, 9, 9)]; const two = [...one, box(1, 1, 8, 8)];
  assert.equal(steps.undo(), false);
  steps.do(one); steps.do(two);
  assert.ok(steps.undo()); assert.equal(steps.now, one);
  assert.ok(steps.redo()); assert.equal(steps.now, two);
  steps.undo(); steps.do([]);
  assert.equal(steps.redo(), false);
  steps.undo(); assert.equal(steps.now, one);
});

test('a box moved key by key is one step back, another box is another step', () => {
  const start = [box(0, 0, 9, 9)]; const at = (x: number) => [box(x, 0, x + 9, 9)]; const steps = new Steps(start);
  steps.do(at(1), 'a'); steps.do(at(2), 'a'); const first = steps.now; steps.do(at(3), 'b');
  steps.undo(); assert.equal(steps.now, first);
  steps.do(at(4), 'a'); steps.undo(); assert.equal(steps.now, first);
  steps.undo(); assert.equal(steps.now, start);
});

test('classes of a model find their Vietnamese names', () => {
  assert.deepEqual(matching(['Điện thoại', 'Người', 'Bút'], ['person', 'cell phone', 'book']), ['cell phone', 'person', '']);
  assert.deepEqual(matching(['Điện thoại', 'điện-thoại 2'], ['Dien thoai', 'phone']), ['Dien thoai', '']);
  assert.deepEqual(mappingOf(['cell phone', '', 'book']), { mapping: { 'cell phone': 0, book: 2 }, problem: '' });
  assert.match(mappingOf(['book', 'book']).problem, /hai loại/);
  assert.match(mappingOf(['', '']).problem, /ít nhất một/);
});

test('pictures out of a video', () => {
  assert.deepEqual(shotTimes(7, 2), [0, 2, 4, 6]);
  assert.deepEqual(shotTimes(6, 2), [0, 2, 4]);
  assert.deepEqual(shotTimes(.05, 2), [0]);
  assert.equal(shotTimes(1e6, 1).length, MOST_SHOTS);
  for (const [duration, every] of [[Infinity, 2], [NaN, 2], [0, 2], [10, 0]]) assert.deepEqual(shotTimes(duration, every), []);
});

test('an empty approved picture says so, and what is missing is named', () => {
  assert.equal(stateOf({ state: 'APPROVED', boxes: [] }).text, 'Không có gì');
  assert.equal(stateOf({ state: 'NEW', boxes: [box(0, 0, 9, 9)] }).text, 'Chưa duyệt');
  assert.deepEqual(lackingText({ classes: ['Bút', 'Sách'], lacking: [{ part: 'EXAM', kinds: [0, 1] }] } as unknown as Release), ['Phần thi không có khung nào của Bút, Sách.']);
  assert.deepEqual(reasons([{ name: 'a', reason: 'x' }, { name: 'b', reason: 'y' }, ...['c', 'd', 'e', 'f'].map(name => ({ name, reason: 'x' }))]),
    ['a, c, d và 2 ảnh khác: x', 'b: y']);
});

test('a small or worn-out exam is never silent', () => {
  const exam = (real: number, state = 'DONE') => ({ state, result: state === 'DONE' ? { real } : null }) as unknown as Job;
  assert.deepEqual(examNotes([exam(80)]), []);
  assert.match(examNotes([exam(12)])[0], /12 vật/);
  assert.match(examNotes(Array(5).fill(exam(80)))[0], /5 lần/);
  assert.deepEqual(examNotes([...Array(4).fill(exam(80)), exam(0, 'STOPPED')]), []);
});

test('the page needs the same right as the models', () => {
  assert.equal(navGroups.flatMap(group => group.items).find(item => item.to === '/datasets')?.permission, 'Model.Read');
});
