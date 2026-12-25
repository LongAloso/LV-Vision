/**
 * Reads a dataset in YOLO layout out of a zip file, here in the browser: the file can be larger than one upload may be,
 * and the server never opens a strange zip. Only what is asked for is read, so the whole never has to fit in memory.
 */
export interface Entry { name: string; size: number; packed: number; deflated: boolean; crc: number; at: number }
type PartName = 'LEARN' | 'CHECK' | 'EXAM';
export type Label = [kind: number, x: number, y: number, width: number, height: number]; // center and size, as shares of the picture
export interface Shot { entry: Entry; part: PartName | null; source: string; labels: Label[] | null; bad: number }
export interface Package { shots: Shot[]; classes: string[]; about: { name?: string; origin?: string; license?: string }; badLines: number }

export const MOST_PICTURE_BYTES = 15 * 1024 ** 2;
const MOST_TEXT_BYTES = 1024 ** 2; const MOST_ENTRIES = 1_000_000; const MOST_BOXES = 300;
const broken = () => new Error('File zip bị hỏng hoặc chưa tải về hết.');

const table = Uint32Array.from({ length: 256 }, (_, index) => {
  let value = index;
  for (let bit = 0; bit < 8; bit++) value = value & 1 ? value >>> 1 ^ 0xedb88320 : value >>> 1;
  return value;
});
export function crc32(bytes: Uint8Array): number {
  let value = 0xffffffff;
  for (let index = 0; index < bytes.length; index++) value = table[(value ^ bytes[index]) & 255] ^ value >>> 8;
  return ~value >>> 0;
}

const view = async (file: Blob, from: number, to: number) => {
  if (from < 0 || to > file.size || from > to) throw broken();
  return new DataView(await file.slice(from, to).arrayBuffer());
};
const long = (data: DataView, at: number) => Number(data.getBigUint64(at, true));

/** The list of contents, which stands at the end of the file. */
export async function listZip(file: Blob): Promise<Entry[]> {
  const start = Math.max(0, file.size - 65557); const tail = await view(file, start, file.size);
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error('Đây không phải file zip, hoặc file chưa tải về hết.');
  let count = tail.getUint16(end + 10, true); let size = tail.getUint32(end + 12, true); let at = tail.getUint32(end + 16, true);
  if (count === 0xffff || size === 0xffffffff || at === 0xffffffff) { // more than 65,534 files or 4 GB
    const pointer = await view(file, start + end - 20, start + end);
    if (pointer.getUint32(0, true) !== 0x07064b50) throw broken();
    const where = long(pointer, 8); const large = await view(file, where, where + 56);
    if (large.getUint32(0, true) !== 0x06064b50) throw broken();
    count = long(large, 32); size = long(large, 40); at = long(large, 48);
  }
  if (count > MOST_ENTRIES || size > 512 * 1024 ** 2) throw new Error('File zip có quá nhiều tệp.');
  const list = await view(file, at, at + size); const text = new TextDecoder(); const entries: Entry[] = [];
  for (let from = 0, index = 0; index < count; index++) {
    if (from + 46 > list.byteLength || list.getUint32(from, true) !== 0x02014b50) throw broken();
    const flags = list.getUint16(from + 8, true); const method = list.getUint16(from + 10, true);
    const nameLength = list.getUint16(from + 28, true); const extraLength = list.getUint16(from + 30, true);
    const extra = from + 46 + nameLength; const next = extra + extraLength + list.getUint16(from + 32, true);
    if (next > list.byteLength) throw broken();
    let packed = list.getUint32(from + 20, true); let whole = list.getUint32(from + 24, true); let offset = list.getUint32(from + 42, true);
    for (let field = extra; field + 4 <= extra + extraLength; field += 4 + list.getUint16(field + 2, true)) {
      if (list.getUint16(field, true) !== 1) continue;
      let value = field + 4; const last = value + list.getUint16(field + 2, true);
      const take = (now: number) => { if (now !== 0xffffffff) return now; if (value + 8 > last || last > list.byteLength) throw broken(); value += 8; return long(list, value - 8); };
      whole = take(whole); packed = take(packed); offset = take(offset);
    }
    const name = text.decode(new Uint8Array(list.buffer, from + 46, nameLength));
    if (!name.endsWith('/')) {
      if (flags & 1) throw new Error('File zip có mật khẩu nên không mở được.');
      if (method !== 0 && method !== 8) throw new Error('File zip nén theo kiểu lạ. Hãy nén lại bằng kiểu thường.');
      entries.push({ name, size: whole, packed, deflated: method === 8, crc: list.getUint32(from + 16, true), at: offset });
    }
    from = next;
  }
  return entries;
}

export async function readEntry(file: Blob, entry: Entry, most: number): Promise<Uint8Array<ArrayBuffer>> {
  if (entry.size > most) throw new Error('Tệp quá lớn.');
  const head = await view(file, entry.at, entry.at + 30);
  if (head.getUint32(0, true) !== 0x04034b50) throw broken();
  const from = entry.at + 30 + head.getUint16(26, true) + head.getUint16(28, true);
  if (from + entry.packed > file.size) throw broken();
  const data = file.slice(from, from + entry.packed); const bytes = new Uint8Array(entry.size);
  if (!entry.deflated) {
    if (entry.packed !== entry.size) throw broken();
    bytes.set(new Uint8Array(await data.arrayBuffer()));
  } else {
    const reader = data.stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(); let filled = 0;
    try {
      for (let step = await reader.read(); !step.done; step = await reader.read()) {
        if (filled + step.value.length > entry.size) throw broken(); // it says it is small, and is not
        bytes.set(step.value, filled); filled += step.value.length;
      }
    } catch { throw broken(); } finally { reader.cancel().catch(() => undefined); }
    if (filled !== entry.size) throw broken();
  }
  if (crc32(bytes) !== entry.crc) throw broken();
  return bytes;
}

/** The names in a data.yaml: a list, a list in brackets, or numbers with names. */
export function classNames(yaml: string): string[] {
  const clean = (raw: string) => {
    const value = raw.trim();
    if (value.startsWith('"')) { try { return String(JSON.parse(value.slice(0, value.lastIndexOf('"') + 1))); } catch { return value.replaceAll('"', ''); } }
    if (value.startsWith("'")) return value.slice(1, value.lastIndexOf("'")).replaceAll("''", "'");
    return value.replace(/\s+#.*$/, '');
  };
  const lines = yaml.split(/\r?\n/); const start = lines.findIndex(line => /^names\s*:/.test(line));
  if (start < 0) return [];
  const rest = lines[start].replace(/^names\s*:/, '').trim(); const names: string[] = [];
  if (/^[[{]/.test(rest)) {
    const inside = [rest, ...lines.slice(start + 1)].join(' '); const close = inside.search(/[\]}]/);
    const items = inside.slice(1, close < 0 ? undefined : close).match(/(?:\s*\d+\s*:)?\s*(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^,]+)/g) ?? [];
    if (rest[0] === '[') return items.map(clean).filter(Boolean);
    for (const item of items) { const pair = /^\s*(\d+)\s*:\s*(.+)$/.exec(item); if (pair) names[Number(pair[1])] = clean(pair[2]); }
  } else {
    for (const line of lines.slice(start + 1)) {
      if (!line.trim() || /^\s*#/.test(line)) continue;
      const item = /^\s*-\s+(.+)$/.exec(line); const pair = /^\s+['"]?(\d{1,4})['"]?\s*:\s*(.+)$/.exec(line);
      if (item) names.push(clean(item[1])); else if (pair) names[Number(pair[1])] = clean(pair[2]); else break;
    }
  }
  return Array.from(names, (name, kind) => name || `Loại ${kind}`);
}

/** Lines of five numbers. Some datasets lost line ends, so a line may hold several labels; anything else is counted, not guessed. */
export function readLabels(text: string): { labels: Label[]; bad: number } {
  const labels: Label[] = []; let bad = 0;
  for (const line of text.split(/\r?\n/)) {
    const values = line.trim().split(/\s+/).map(Number);
    if (!line.trim()) continue;
    const found = Array.from({ length: values.length / 5 }, (_, index) => values.slice(index * 5, index * 5 + 5) as Label);
    const fine = values.length % 5 === 0 && found.every(([kind, x, y, width, height]) => Number.isInteger(kind) && kind >= 0 && kind < 10000
      && [x, y].every(value => value >= 0 && value <= 1) && [width, height].every(value => value > 0 && value <= 1));
    if (fine) labels.push(...found); else bad++;
  }
  if (labels.length > MOST_BOXES) { bad += labels.length - MOST_BOXES; labels.length = MOST_BOXES; }
  return { labels, bad };
}

const parts: Record<string, PartName> = { train: 'LEARN', training: 'LEARN', val: 'CHECK', valid: 'CHECK', validation: 'CHECK', test: 'EXAM', testing: 'EXAM' };
const partNames: Record<PartName, string> = { LEARN: 'phần học', CHECK: 'phần chỉnh', EXAM: 'phần thi' };
const isPicture = (name: string) => /\.(jpe?g|png|webp)$/i.test(name) && !/(^|\/)(\.|__MACOSX\/)/.test(name);
/** Where YOLO looks for the labels of a picture: the last folder "images" becomes "labels". */
export const labelName = (picture: string) => picture.replace(/^(.*\/)?images\/(?!.*\bimages\/)/, '$1labels/').replace(/\.\w+$/, '.txt');

export async function openPackage(file: Blob & { name?: string }, progress: (done: number, total: number) => void = () => undefined): Promise<Package> {
  const entries = await listZip(file); const byName = new Map(entries.map(entry => [entry.name, entry]));
  const text = async (entry?: Entry) => entry ? new TextDecoder().decode(await readEntry(file, entry, 20 * MOST_TEXT_BYTES)) : '';
  const nearest = (name: string) => entries.filter(entry => entry.name === name || entry.name.endsWith(`/${name}`)).sort((one, other) => one.name.length - other.name.length)[0];
  const json = async (name: string) => { try { return JSON.parse(await text(nearest(name)) || '{}') as Record<string, string>; } catch { return {}; } };
  const pictures = entries.filter(entry => isPicture(entry.name));
  if (!pictures.length) throw new Error('Không thấy ảnh nào trong file zip.');
  let classes: string[] = [];
  for (const entry of entries.filter(item => /\.ya?ml$/i.test(item.name) && item.size < MOST_TEXT_BYTES)) if ((classes = classNames(await text(entry))).length) break;
  if (!classes.length) classes = (await text(nearest('classes.txt'))).split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const [about, sources] = [await json('about.json'), await json('sources.json')];
  const called = (about.name || file.name?.replace(/\.zip$/i, '') || 'Bộ ảnh').slice(0, 90);
  const shots: Shot[] = []; const used = new Set<number>(); let badLines = 0;
  for (const [index, entry] of pictures.entries()) {
    const folders = entry.name.split('/'); const base = folders.pop()!.replace(/\.\w+$/, '');
    const part = folders.map(folder => parts[folder.toLowerCase()]).filter(Boolean).pop() ?? null;
    const labelFile = byName.get(labelName(entry.name)); let labels: Label[] | null = null; let bad = 0;
    if (labelFile && labelFile !== entry && labelFile.size <= MOST_TEXT_BYTES) ({ labels, bad } = readLabels(await text(labelFile)));
    for (const [kind] of labels ?? []) used.add(kind);
    badLines += bad;
    // Pictures of a public dataset look alike within a part, and nobody knows more about them.
    shots.push({ entry, part, labels, bad, source: String(sources[base] || (part ? `${called}, ${partNames[part]}` : called)).slice(0, 120) });
    if (index % 200 === 0) progress(index, pictures.length);
  }
  for (const kind of used) for (let missing = classes.length; missing <= kind && missing < 1000; missing++) classes.push(`Loại ${missing}`);
  return { shots, classes, badLines, about };
}

/** `chosen`: for each class of the zip the number of the class of the dataset as text, or '' to leave its boxes out. */
export function importProblems(found: Package, chosen: string[], classes: string[]): { stop: string; warn: string } {
  const labelled = found.shots.some(shot => shot.labels); const taken = new Set(chosen.filter(Boolean).map(Number));
  // Without a single class every picture would count as "nothing here", and that would be learned.
  if (labelled && !taken.size) return { stop: 'Hãy chọn ít nhất một loại. Nếu bỏ hết khung, mọi ảnh sẽ bị coi là không có gì.', warn: '' };
  const missing = classes.filter((_, kind) => !taken.has(kind));
  return { stop: '', warn: labelled && missing.length ? `File này không có nhãn cho: ${missing.join(', ')}. Nếu trong ảnh có vật đó mà không được khoanh, model sẽ học sai.` : '' };
}
export const boxCount = (found: Package, kind: number) => found.shots.reduce((sum, shot) => sum + (shot.labels?.filter(label => label[0] === kind).length ?? 0), 0);

export const GROUP = 32; const GROUP_BYTES = 40 * 1024 ** 2;
export function groups(shots: Shot[]): Shot[][] {
  const made: Shot[][] = []; let bytes = Infinity;
  for (const shot of shots) {
    if (bytes + shot.entry.size > GROUP_BYTES || made[made.length - 1].length >= GROUP) { made.push([]); bytes = 0; }
    made[made.length - 1].push(shot); bytes += shot.entry.size;
  }
  return made;
}
/** One line that says what comes, then the pictures one after another. `kinds`: for each class of the zip the class of the dataset, or null. */
export async function envelope(file: Blob, group: Shot[], kinds: (number | null)[]): Promise<{ content: Blob; unreadable: string[] }> {
  const about: object[] = []; const contents: BlobPart[] = []; const unreadable: string[] = [];
  for (const shot of group) {
    let bytes; try { bytes = await readEntry(file, shot.entry, MOST_PICTURE_BYTES); } catch { unreadable.push(shot.entry.name); continue; }
    about.push({ size: bytes.length, source: shot.source, part: shot.part, sure: !shot.bad,
      labels: shot.labels?.flatMap(([kind, ...place]) => kinds[kind] === null || kinds[kind] === undefined ? [] : [[kinds[kind], ...place]]) ?? null });
    contents.push(bytes);
  }
  return { content: new Blob([`${JSON.stringify(about)}\n`, ...contents]), unreadable };
}
