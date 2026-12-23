import { onUnmounted, reactive, type Ref } from 'vue';
import { evidenceUrl } from '../../../core/api/http';

/** Keeps the newest frame of each listed camera. One round finishes before the next one starts.
 *  With overlay off, the frame has no skeletons or zone lines drawn on it. */
export function usePreviews(cameraIds: Ref<string[]>, intervalMs: Ref<number>, overlay = true) {
  const frames = reactive<Record<string, string>>({});
  let stopped = false;
  let timer = 0;

  function drop(id: string) { URL.revokeObjectURL(frames[id]); delete frames[id]; }
  async function refresh(id: string) {
    try {
      const url = await evidenceUrl(`/detect/sitting/streams/${id}/preview${overlay ? '' : '?overlay=false'}`);
      if (stopped || !cameraIds.value.includes(id)) { URL.revokeObjectURL(url); return; }
      const previous = frames[id];
      frames[id] = url;
      if (previous) URL.revokeObjectURL(previous);
    } catch { /* the first frame may not have arrived yet */ }
  }
  async function round() {
    const started = performance.now();
    if (!document.hidden) {
      Object.keys(frames).filter(id => !cameraIds.value.includes(id)).forEach(drop);
      await Promise.all(cameraIds.value.map(refresh));
    }
    if (!stopped) timer = window.setTimeout(round, Math.max(0, intervalMs.value - (performance.now() - started)));
  }
  round();
  onUnmounted(() => { stopped = true; window.clearTimeout(timer); Object.keys(frames).forEach(drop); });
  return frames;
}
