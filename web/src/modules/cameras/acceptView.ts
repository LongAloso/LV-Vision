import type { Camera } from '../../core/api/types';
import { confirmDanger, toast, toastError } from '../../core/feedback';
import { acceptView } from '../../core/stores/fleet';

/** Asked in two places: under the live picture and in the system table. */
export async function acceptCameraView(camera: Pick<Camera, 'id' | 'name'>): Promise<void> {
  if (!await confirmDanger({ title: `${camera.name} đang nhìn đúng chỗ?`, action: 'Góc nhìn này là đúng',
    body: 'Hệ thống sẽ quên góc nhìn cũ và ghi nhớ góc nhìn hiện tại trong khoảng 1 phút. Hãy xem các vùng đã nằm đúng chỗ trước khi bấm.' })) return;
  try { await acceptView(camera.id); toast('Đang ghi nhớ góc nhìn mới, mất khoảng 1 phút.'); }
  catch (cause) { toastError(cause); }
}
