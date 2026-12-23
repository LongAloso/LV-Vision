import { onUnmounted, reactive } from 'vue';
import { http } from '../../../core/api/http';
import type { Alert } from '../../../core/api/types';
import { cropAround } from '../domain/alerts';

const width = 144; const height = 108;

/** Small pictures of the person in each alert. Full frames are dropped at once, so a long list stays light. */
export function useThumbnails() {
  const thumbnails = reactive<Record<string, string>>({});
  let stopped = false;
  let queue: Alert[] = [];
  let active = 0;

  async function make(alert: Alert) {
    const { data } = await http.get<Blob>(alert.snapshotUrl, { responseType: 'blob' });
    const image = await createImageBitmap(data);
    const crop = cropAround(alert.bbox, image.width, image.height, width / height);
    const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
    canvas.getContext('2d')!.drawImage(image, crop.x, crop.y, crop.width, crop.height, 0, 0, width, height);
    image.close();
    const small = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg', .82));
    if (small && !stopped) thumbnails[alert.id] = URL.createObjectURL(small);
  }
  async function next() {
    const alert = active < 3 && !stopped ? queue.shift() : undefined;
    if (!alert) return;
    active++;
    try { await make(alert); } catch { /* the row keeps its placeholder; the detail panel reports the problem */ }
    active--; next();
  }
  function request(alerts: Alert[]) {
    queue = alerts.filter(item => !thumbnails[item.id]);
    for (let i = 0; i < 3; i++) next();
  }
  onUnmounted(() => { stopped = true; Object.values(thumbnails).forEach(url => URL.revokeObjectURL(url)); });
  return { thumbnails, request };
}
