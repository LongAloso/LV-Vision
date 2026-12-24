export type Point = [number, number];
export interface Size { width: number; height: number }

/** Move points to a picture of another size: the camera may have another resolution than when they were drawn. */
export function toPicture(points: Point[], drawnOn: Size | null, picture: Size): Point[] {
  if (!drawnOn?.width || !picture.width || (drawnOn.width === picture.width && drawnOn.height === picture.height)) return points;
  return points.map(([x, y]) => [Math.round(x * picture.width / drawnOn.width), Math.round(y * picture.height / drawnOn.height)]);
}

export function polygonArea(points: Point[]): number {
  return Math.abs(points.reduce((sum, [x, y], index) => {
    const [nextX, nextY] = points[(index + 1) % points.length];
    return sum + x * nextY - nextX * y;
  }, 0)) / 2;
}

export function insidePolygon([x, y]: Point, polygon: Point[]): boolean {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [x1, y1] = polygon[i]; const [x2, y2] = polygon[j];
    if ((y1 > y) !== (y2 > y) && x < (x2 - x1) * (y - y1) / (y2 - y1) + x1) inside = !inside;
  }
  return inside;
}

function bounds(points: Point[]) {
  const xs = points.map(point => point[0]); const ys = points.map(point => point[1]);
  return { left: Math.min(...xs), right: Math.max(...xs), top: Math.min(...ys), bottom: Math.max(...ys) };
}

/** Shared area as a part (0 to 1) of the smaller zone, measured on a grid so any shape works. */
export function overlapShare(a: Point[], b: Point[]): number {
  if (a.length < 3 || b.length < 3) return 0;
  const first = bounds(a); const second = bounds(b);
  const left = Math.max(first.left, second.left); const right = Math.min(first.right, second.right);
  const top = Math.max(first.top, second.top); const bottom = Math.min(first.bottom, second.bottom);
  const smaller = Math.min(polygonArea(a), polygonArea(b));
  if (left >= right || top >= bottom || smaller <= 0) return 0;
  const steps = 80;
  let hits = 0;
  for (let row = 0; row < steps; row++) for (let column = 0; column < steps; column++) {
    const point: Point = [left + (column + .5) * (right - left) / steps, top + (row + .5) * (bottom - top) / steps];
    if (insidePolygon(point, a) && insidePolygon(point, b)) hits++;
  }
  return Math.min(1, hits / steps ** 2 * (right - left) * (bottom - top) / smaller);
}

const turn = ([ax, ay]: Point, [bx, by]: Point, [cx, cy]: Point) =>
  Math.sign((bx - ax) * (cy - ay) - (by - ay) * (cx - ax));

/** True when two edges cross, which leaves a hole where nobody is watched. */
export function edgesCross(points: Point[]): boolean {
  const count = points.length;
  for (let i = 0; i < count; i++) for (let j = i + 2; j < count; j++) {
    if (i === 0 && j === count - 1) continue;
    const [a, b, c, d] = [points[i], points[i + 1], points[j], points[(j + 1) % count]];
    if (turn(a, b, c) * turn(a, b, d) < 0 && turn(c, d, a) * turn(c, d, b) < 0) return true;
  }
  return false;
}
