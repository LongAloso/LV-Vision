import assert from 'node:assert/strict';
import test from 'node:test';
import { deflateRawSync } from 'node:zlib';
import { boxCount, classNames, crc32, envelope, groups, importProblems, labelName, listZip, openPackage, readEntry, readLabels, type Shot } from '../src/modules/datasets/domain/zip.ts';

/** Written by Python's zipfile, laid out like the file behind "Tải về". */
const OURS = 'UEsDBBQAAAAAAKVMmV1LDsriCQAAAAkAAAASAAAAaW1hZ2VzL3RyYWluL2EuanBncGljdHVyZSBhUEsDBBQAAAAIAKVMmV1Gfd/uHQAAADgAAAASAAAAbGFiZWxzL3RyYWluL2EudHh0M1Aw0DM1AAEgw8gUyjCEi4AZXIYgVVAMYhtyAQBQSwMEFAAAAAgApUyZXeK8LrMQAAAAaAEAABEAAABpbWFnZXMvdGVzdC9iLmpwZyvITC4pLUpVSCoYZdCSAQBQSwMEFAAAAAAApUyZXQAAAAAAAAAAAAAAABEAAABsYWJlbHMvdGVzdC9iLnR4dFBLAwQUAAAAAAClTJld6/sgnE8AAABPAAAACQAAAGRhdGEueWFtbHBhdGg6IC4KdHJhaW46IGltYWdlcy90cmFpbgpuYW1lczoKICAwOiAixJBp4buHbiB0aG/huqFpIgogIDE6ICJTw6FjaCBcImhheVwiIgpQSwMEFAAAAAAApUyZXaXmS+cvAAAALwAAAAwAAABzb3VyY2VzLmpzb257ImEiOiAiUGhcdTAwZjJuZyBraFx1MDBlMWNoIiwgImIiOiAiQlx1MWViZnAifVBLAwQUAAAAAAClTJldq3KXXVoAAABaAAAACgAAAGFib3V0Lmpzb257Im5hbWUiOiAiXHUxZWRlIG5oXHUwMGUwIiwgIm9yaWdpbiI6ICJUXHUxZWYxIGNoXHUxZWU1cCIsICJsaWNlbnNlIjogIkNcdTFlZTdhIHRcdTAwZjRpIn1QSwECFAAUAAAAAAClTJldSw7K4gkAAAAJAAAAEgAAAAAAAAAAAAAAgAEAAAAAaW1hZ2VzL3RyYWluL2EuanBnUEsBAhQAFAAAAAgApUyZXUZ93+4dAAAAOAAAABIAAAAAAAAAAAAAAIABOQAAAGxhYmVscy90cmFpbi9hLnR4dFBLAQIUABQAAAAIAKVMmV3ivC6zEAAAAGgBAAARAAAAAAAAAAAAAACAAYYAAABpbWFnZXMvdGVzdC9iLmpwZ1BLAQIUABQAAAAAAKVMmV0AAAAAAAAAAAAAAAARAAAAAAAAAAAAAACAAcUAAABsYWJlbHMvdGVzdC9iLnR4dFBLAQIUABQAAAAAAKVMmV3r+yCcTwAAAE8AAAAJAAAAAAAAAAAAAACAAfQAAABkYXRhLnlhbWxQSwECFAAUAAAAAAClTJldpeZL5y8AAAAvAAAADAAAAAAAAAAAAAAAgAFqAQAAc291cmNlcy5qc29uUEsBAhQAFAAAAAAApUyZXatyl11aAAAAWgAAAAoAAAAAAAAAAAAAAIABwwEAAGFib3V0Lmpzb25QSwUGAAAAAAcABwCnAQAARQIAAAAA';
const blob = (base64: string) => new Blob([Buffer.from(base64, 'base64')]);
const text = async (content: Blob) => new TextDecoder().decode(await content.arrayBuffer());

interface Made { name: string; data: string; deflate?: boolean; says?: number; method?: number; flags?: number }
/** A zip by hand, so that it can be wrong, or of the kind for more than 65,534 files. */
function zip(files: Made[], large = false): Blob {
  const chunks: Buffer[] = []; const list: Buffer[] = []; let at = 0;
  for (const { name, data, deflate, says, method, flags } of files) {
    const plain = Buffer.from(data); const packed = deflate ? deflateRawSync(plain) : plain; const title = Buffer.from(name);
    const head = Buffer.alloc(30); head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(title.length, 26);
    const entry = Buffer.alloc(46); entry.writeUInt32LE(0x02014b50, 0); entry.writeUInt16LE(flags ?? 0, 8); entry.writeUInt16LE(method ?? (deflate ? 8 : 0), 10);
    entry.writeUInt32LE(crc32(plain), 16); entry.writeUInt32LE(large ? 0xffffffff : packed.length, 20); entry.writeUInt32LE(large ? 0xffffffff : says ?? plain.length, 24);
    entry.writeUInt16LE(title.length, 28); entry.writeUInt32LE(large ? 0xffffffff : at, 42);
    const extra = Buffer.alloc(large ? 28 : 0);
    if (large) { extra.writeUInt16LE(1, 0); extra.writeUInt16LE(24, 2); extra.writeBigUInt64LE(BigInt(plain.length), 4); extra.writeBigUInt64LE(BigInt(packed.length), 12); extra.writeBigUInt64LE(BigInt(at), 20); entry.writeUInt16LE(28, 30); }
    chunks.push(head, title, packed); list.push(entry, title, extra); at += 30 + title.length + packed.length;
  }
  const directory = Buffer.concat(list); const end = Buffer.alloc(22); end.writeUInt32LE(0x06054b50, 0);
  if (!large) { end.writeUInt16LE(files.length, 10); end.writeUInt32LE(directory.length, 12); end.writeUInt32LE(at, 16); return new Blob([...chunks, directory, end]); }
  end.writeUInt16LE(0xffff, 10); end.writeUInt32LE(0xffffffff, 12); end.writeUInt32LE(0xffffffff, 16);
  const record = Buffer.alloc(56); record.writeUInt32LE(0x06064b50, 0); record.writeBigUInt64LE(BigInt(files.length), 32); record.writeBigUInt64LE(BigInt(directory.length), 40); record.writeBigUInt64LE(BigInt(at), 48);
  const pointer = Buffer.alloc(20); pointer.writeUInt32LE(0x07064b50, 0); pointer.writeBigUInt64LE(BigInt(at + directory.length), 8);
  return new Blob([...chunks, directory, record, pointer, end]);
}

test('our own download is read back: names, places, parts and labels', async () => {
  const file = blob(OURS); const found = await openPackage(file);
  assert.deepEqual([found.classes, found.about, found.badLines], [['Điện thoại', 'Sách "hay"'], { name: 'Ở nhà', origin: 'Tự chụp', license: 'Của tôi' }, 0]);
  assert.deepEqual(found.shots.map(({ entry: _, ...shot }) => shot), [
    { part: 'LEARN', source: 'Phòng khách', bad: 0, labels: [[0, .5, .25, .1, .2], [1, .5, .5, .1, .1]] },
    { part: 'EXAM', source: 'Bếp', bad: 0, labels: [] }]);
  const { content, unreadable } = await envelope(file, found.shots, [3, null]);
  const [head, rest] = (await text(content)).split('\n');
  assert.deepEqual(JSON.parse(head), [{ size: 9, source: 'Phòng khách', part: 'LEARN', sure: true, labels: [[3, .5, .25, .1, .2]] }, { size: 360, source: 'Bếp', part: 'EXAM', sure: true, labels: [] }]);
  assert.equal(rest, 'picture a' + 'picture b'.repeat(40)); assert.deepEqual(unreadable, []);
});

test('the kind of zip for very many files', async () => {
  const file = zip([{ name: 'a.txt', data: 'one' }, { name: 'b.txt', data: 'two two two two', deflate: true }], true); const entries = await listZip(file);
  assert.deepEqual(await Promise.all(entries.map(async entry => new TextDecoder().decode(await readEntry(file, entry, 100)))), ['one', 'two two two two']);
});

test('damaged, swollen, locked or strange files are refused, not half read', async () => {
  const whole = Buffer.from(OURS, 'base64');
  await assert.rejects(listZip(new Blob([whole.subarray(0, 600)])), /chưa tải về hết/);
  await assert.rejects(listZip(new Blob(['x'])), /không phải file zip/);
  await assert.rejects(listZip(zip([{ name: 'a', data: 'a', flags: 1 }])), /mật khẩu/);
  await assert.rejects(listZip(zip([{ name: 'a', data: 'a', method: 12 }])), /kiểu lạ/);
  const bomb = zip([{ name: 'a', data: 'a'.repeat(5_000_000), deflate: true, says: 10 }]);
  await assert.rejects(readEntry(bomb, (await listZip(bomb))[0], 100), /hỏng/);
  const big = zip([{ name: 'a', data: 'a'.repeat(200) }]);
  await assert.rejects(readEntry(big, (await listZip(big))[0], 100), /quá lớn/);
  const changed = Buffer.from(whole); changed[changed.indexOf('picture a')] ^= 1;
  const file = new Blob([changed]); const { shots } = await openPackage(file);
  assert.deepEqual((await envelope(file, shots, [0, 1])).unreadable, ['images/train/a.jpg']);
  await assert.rejects(openPackage(zip([{ name: 'readme.txt', data: 'x' }])), /Không thấy ảnh/);
});

test('joined lines are taken apart, wrong ones counted', () => {
  assert.deepEqual(readLabels('0 .5 .5 .1 .1 1 .2 .2 .1 .1\n\n1 .5 .5 .2 .2\r\n'), { labels: [[0, .5, .5, .1, .1], [1, .2, .2, .1, .1], [1, .5, .5, .2, .2]], bad: 0 });
  for (const wrong of ['0 .5 .5 .1', 'phone .5 .5 .1 .1', '0 1.5 .5 .1 .1', '0 .5 .5 0 .1', '-1 .5 .5 .1 .1', '0.5 .5 .5 .1 .1', '0 .1 .1 .2 .1 .2 .2 .1 .2'])
    assert.deepEqual(readLabels(wrong), { labels: [], bad: 1 }, wrong);
  assert.equal(readLabels('0 .5 .5 .1 .1\n'.repeat(310)).bad, 10);
});

test('names in all the ways they are written', () => {
  assert.deepEqual(classNames('nc: 2\nnames: [phone, "a, b"]'), ['phone', 'a, b']);
  assert.deepEqual(classNames("names: ['it''s', x]"), ["it's", 'x']);
  assert.deepEqual(classNames('names:\n- phone\n- book # old\nnc: 2'), ['phone', 'book']);
  assert.deepEqual(classNames('names:\n  0: phone\n  2: book\nroboflow:\n  1: x'), ['phone', 'Loại 1', 'book']);
  assert.deepEqual(classNames('names: {0: phone, 1: "a, b"}'), ['phone', 'a, b']);
  assert.deepEqual(classNames('train: x'), []);
});

test('other layouts: parts outside the folder of pictures, no names, no labels, no parts', async () => {
  const file = Object.assign(zip([{ name: 'set/train/images/1.JPG', data: 'x' }, { name: 'set/train/labels/1.txt', data: '2 .5 .5 .1 .1' }, { name: 'set/valid/images/2.png', data: 'y' },
    { name: 'other/3.webp', data: 'z' }, { name: '__MACOSX/set/._1.jpg', data: '' }, { name: 'set/readme.md', data: 'hi' }]), { name: 'FPI-Det.zip' });
  const { shots, classes } = await openPackage(file);
  assert.deepEqual(classes, ['Loại 0', 'Loại 1', 'Loại 2']);
  assert.deepEqual(shots.map(shot => [shot.part, shot.source, shot.labels]), [['LEARN', 'FPI-Det, phần học', [[2, .5, .5, .1, .1]]], ['CHECK', 'FPI-Det, phần chỉnh', null], [null, 'FPI-Det', null]]);
  assert.equal(labelName('images/images/train/a.b.jpg'), 'images/labels/train/a.b.txt');
});

test('leaving out every class is stopped, a class without labels is warned of', async () => {
  const found = await openPackage(blob(OURS));
  assert.match(importProblems(found, ['', ''], ['Điện thoại']).stop, /ít nhất một loại/);
  assert.deepEqual(importProblems(found, ['0', ''], ['Điện thoại']), { stop: '', warn: '' });
  assert.match(importProblems(found, ['1', ''], ['Điện thoại', 'Sách']).warn, /nhãn cho: Điện thoại\./);
  assert.deepEqual([boxCount(found, 0), boxCount(found, 5)], [1, 0]);
});

test('groups stay small in number and in size', () => {
  const shots = (count: number, size: number) => Array.from({ length: count }, () => ({ entry: { size } }) as Shot);
  assert.deepEqual(groups(shots(70, 10)).map(group => group.length), [32, 32, 6]);
  assert.deepEqual(groups(shots(5, 15 * 1024 ** 2)).map(group => group.length), [2, 2, 1]);
  assert.deepEqual(groups([]), []);
});
