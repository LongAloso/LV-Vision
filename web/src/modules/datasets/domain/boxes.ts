/** Boxes on a picture, in points of the picture itself. Pure, so it can be tested without a browser. */
export type Corners = [x1: number, y1: number, x2: number, y2: number];
export type Spot = [x: number, y: number];
export interface Box { kind: number; box: Corners; by: 'AI' | 'PERSON'; confidence: number | null }
export interface Size { width: number; height: number }
export interface View { x: number; y: number; width: number; height: number }

export const SMALLEST = 4;
const within = (value: number, max: number) => Math.max(0, Math.min(max, value));
const round = (value: number) => Math.round(value * 10) / 10;

/** Between two spots, whichever way the hand went; null when it was a click rather than a drag. */
export function drawn(from: Spot, to: Spot, size: Size, smallest = SMALLEST): Corners | null {
  const [x1, x2] = [within(from[0], size.width), within(to[0], size.width)].sort((a, b) => a - b);
  const [y1, y2] = [within(from[1], size.height), within(to[1], size.height)].sort((a, b) => a - b);
  return x2 - x1 < smallest || y2 - y1 < smallest ? null : [round(x1), round(y1), round(x2), round(y2)];
}

/** Keeps its size and stays on the picture. */
export function moved([x1, y1, x2, y2]: Corners, dx: number, dy: number, size: Size): Corners {
  const x = Math.max(-x1, Math.min(size.width - x2, dx)); const y = Math.max(-y1, Math.min(size.height - y2, dy));
  return [round(x1 + x), round(y1 + y), round(x2 + x), round(y2 + y)];
}

/** Corners count clockwise from the top left. The opposite corner stays where it is. */
export function stretched(box: Corners, corner: number, to: Spot, size: Size): Corners {
  const [x1, y1, x2, y2] = box; const x = within(to[0], size.width); const y = within(to[1], size.height);
  const left = corner === 0 || corner === 3; const top = corner < 2;
  return [round(left ? Math.max(0, Math.min(x, x2 - SMALLEST)) : x1), round(top ? Math.max(0, Math.min(y, y2 - SMALLEST)) : y1),
    round(left ? x2 : Math.min(size.width, Math.max(x, x1 + SMALLEST))), round(top ? y2 : Math.min(size.height, Math.max(y, y1 + SMALLEST)))];
}
export const cornersOf = ([x1, y1, x2, y2]: Corners): Spot[] => [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];

/** For drawing without a mouse: a box in the middle of what is on screen. */
export function middleOf(view: View): Corners {
  return [view.x + view.width * .4, view.y + view.height * .4, view.x + view.width * .6, view.y + view.height * .6].map(round) as Corners;
}

/** Large boxes lie below small ones, so that a small one inside can still be reached. */
export const byArea = (boxes: Box[]) => boxes.map((_, index) => index).sort((a, b) => area(boxes[b].box) - area(boxes[a].box));
const area = ([x1, y1, x2, y2]: Corners) => (x2 - x1) * (y2 - y1);

/** Closer to or further from one spot, which stays in place; never beyond the picture. */
export function zoomed(view: View, at: Spot, factor: number, size: Size): View {
  const scale = Math.max(1, Math.min(8, size.width / view.width * factor));
  const width = size.width / scale; const height = size.height / scale;
  const place = (spot: number, start: number, was: number, now: number, max: number) => within(spot - (spot - start) * now / was, max - now);
  return { x: place(at[0], view.x, view.width, width, size.width), y: place(at[1], view.y, view.height, height, size.height), width, height };
}

/** What was done to one picture, for undo and redo. */
export class Steps {
  private past: Box[][] = [];
  private future: Box[][] = [];
  private last = '';
  now: Box[];
  constructor(boxes: Box[]) { this.now = boxes; }
  /** Steps in a row with the same `run`, such as one box moved key by key, are undone together. */
  do(boxes: Box[], run = '') {
    if (!run || run !== this.last) this.past.push(this.now);
    this.last = run; this.future = []; this.now = boxes;
  }
  undo() { return this.step(this.past, this.future); }
  redo() { return this.step(this.future, this.past); }
  private step(from: Box[][], to: Box[][]) {
    const boxes = from.pop();
    if (!boxes) return false;
    this.last = '';
    to.push(this.now); this.now = boxes;
    return true;
  }
}
