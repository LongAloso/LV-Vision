import { ref } from 'vue';
import type { Camera } from '../../../core/api/types';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { startCamera, stopCamera } from '../../../core/stores/fleet';

/** Turning a camera on and off, with the same wording on every screen. */
export function useCameraPower() {
  const busyIds = ref<string[]>([]);
  async function run(camera: Camera, action: (id: string) => Promise<void>, done: string) {
    busyIds.value.push(camera.id);
    try { await action(camera.id); toast(done); }
    catch (cause) { toastError(cause); }
    finally { busyIds.value = busyIds.value.filter(id => id !== camera.id); }
  }
  const start = (camera: Camera) => run(camera, startCamera, `Đã bật ${camera.name}. Đang chờ hình từ camera.`);
  async function stop(camera: Camera) {
    const yes = await confirmDanger({
      title: `Dừng ${camera.name}?`, action: 'Dừng camera',
      body: 'Khi camera dừng, hệ thống không có hình và không phát hiện được gì cho tới khi bạn bật lại.',
    });
    if (yes) await run(camera, stopCamera, `Đã dừng ${camera.name}.`);
  }
  return { busyIds, start, stop };
}
