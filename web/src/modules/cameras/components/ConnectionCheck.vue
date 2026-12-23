<script setup lang="ts">
/** Turns the camera on and waits for its first picture, so a wrong password is noticed right away. */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { errorText, evidenceUrl } from '../../../core/api/http';
import type { Camera } from '../../../core/api/types';
import { problemText } from '../../../core/cameraProblems';
import { cameraProblem, cameraState, startCamera } from '../../../core/stores/fleet';

const props = defineProps<{ camera: Camera; secretLabel: string }>();
const emit = defineEmits<{ result: [ok: boolean] }>();
const error = ref(''); const picture = ref(''); const starting = ref(true);
const state = computed(() => cameraState(props.camera.id));
const problem = computed(() => cameraProblem(props.camera.id));
const reasonKnown = computed(() => problem.value.label !== problemText().label);
let closed = false;

async function start() {
  error.value = ''; starting.value = true;
  try { await startCamera(props.camera.id); }
  catch (cause) {
    const text = errorText(cause);
    error.value = text.includes('đủ hai camera')
      ? 'Camera đã được lưu, nhưng hệ thống đang chạy tối đa 2 camera cùng lúc. Hãy dừng bớt một camera rồi bật camera này.' : text;
    emit('result', false);
  } finally { starting.value = false; }
}
async function showPicture() {
  for (let attempt = 0; attempt < 12 && !picture.value && !closed; attempt++) {
    try {
      const url = await evidenceUrl(`/detect/sitting/streams/${props.camera.id}/preview?overlay=false`);
      if (closed) URL.revokeObjectURL(url); else picture.value = url;
    } catch { await new Promise(resolve => window.setTimeout(resolve, 700)); }
  }
}
watch(state, value => {
  if (value === 'live') { emit('result', true); showPicture(); }
  if (value === 'unreachable') emit('result', false);
});
onMounted(start);
onUnmounted(() => { closed = true; if (picture.value) URL.revokeObjectURL(picture.value); });
</script>

<template>
  <div aria-live="polite">
    <div v-if="error" class="notice warning"><i class="pi pi-exclamation-triangle" /><div>{{ error }}</div></div>
    <template v-else-if="state === 'live'">
      <div class="notice ok"><i class="pi pi-check-circle" /><div><strong>Đã nhận được hình.</strong> Kiểm tra xem đây có đúng camera bạn muốn không.</div></div>
      <div class="screen finder live"><img v-if="picture" :src="picture" :alt="`Hình từ ${camera.name}`" /></div>
    </template>
    <template v-else-if="state === 'unreachable' && !starting">
      <div class="notice critical"><i class="pi pi-times-circle" /><div><strong>{{ problem.title }}.</strong> Camera đã được lưu. {{ reasonKnown ? problem.advice : 'Hãy kiểm tra lần lượt:' }} <template v-if="reasonKnown">{{ problem.retry }}</template></div></div>
      <ol v-if="!reasonKnown">
        <li>Camera đang có điện và ở cùng mạng với máy chủ LV-Vision.</li>
        <li>Địa chỉ IP đúng. Router có thể đã cấp địa chỉ khác sau khi mất điện.</li>
        <li>{{ secretLabel }} đúng từng chữ hoa, chữ thường.</li>
        <li>Đã bật RTSP (có nơi ghi là “Xem trong mạng LAN”) trong ứng dụng của camera.</li>
      </ol>
    </template>
    <div v-else class="screen finder waiting"><i class="pi pi-spinner pi-spin" aria-hidden="true" /><strong>Đang thử kết nối…</strong><span>Thường mất từ 5 đến 15 giây.</span></div>
  </div>
</template>

<style scoped>
.screen { aspect-ratio: 16 / 9; border-radius: var(--radius-sm); overflow: hidden; background: var(--wall); color: var(--wall-ink); }
.screen.live { --finder: var(--brand); }
.screen img { display: block; width: 100%; height: 100%; object-fit: contain; }
.waiting { display: grid; place-content: center; justify-items: center; gap: 6px; }
.waiting span { color: var(--wall-slate); font-size: .9rem; }
.notice.ok { background: var(--brand-tint); color: var(--brand-text); }
ol { margin: 0; padding-left: 22px; display: grid; gap: 8px; }
</style>
