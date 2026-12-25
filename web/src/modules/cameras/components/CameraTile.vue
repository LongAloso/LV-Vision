<script setup lang="ts">
import { computed, ref } from 'vue';
import type { Camera } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { blindAdvice, movedAdvice } from '../../../core/cameraStatus';
import { acceptCameraView } from '../acceptView';
import { activeZones, cameraProblem, cameraState, cameraStatus, isBlind, isMoved, isWatched } from '../../../core/stores/fleet';

const props = defineProps<{ camera: Camera; frame?: string; busy: boolean; focused: boolean }>();
defineEmits<{ start: []; stop: []; focus: [] }>();
const state = computed(() => cameraState(props.camera.id));
const zones = computed(() => activeZones(props.camera.id).length);
const problem = computed(() => cameraProblem(props.camera.id));
const status = computed(() => cameraStatus(props.camera.id));
const watched = computed(() => isWatched(props.camera.id));
const blind = computed(() => isBlind(props.camera.id));
const moved = computed(() => isMoved(props.camera.id));
const accepting = ref(false);
async function accept() {
  accepting.value = true;
  await acceptCameraView(props.camera);
  accepting.value = false;
}
</script>

<template>
  <article class="tile" :class="{ watched }">
    <div class="screen finder">
      <button v-if="state === 'live' && frame" type="button" class="picture" :aria-label="focused ? 'Xem tất cả camera' : `Phóng to ${camera.name}`" @click="$emit('focus')">
        <img :src="frame" :alt="`Hình trực tiếp từ ${camera.name}`" />
      </button>
      <div v-else class="message">
        <template v-if="state === 'live' || state === 'connecting'">
          <i class="pi pi-spinner pi-spin" aria-hidden="true" /><strong>Đang chờ hình từ camera…</strong>
        </template>
        <template v-else-if="state === 'unreachable'">
          <strong>{{ problem.title }}</strong>
          <p>{{ problem.advice }} {{ problem.retry }}</p>
          <RouterLink v-if="can('Camera.Manage')" class="btn small" :to="{ path: '/camera-management', query: { edit: camera.id } }">Kiểm tra kết nối</RouterLink>
        </template>
        <template v-else-if="state === 'stopped'">
          <strong>Camera đang dừng</strong><p>Không có hình và không phát hiện được gì.</p>
          <button v-if="can('Camera.Manage')" type="button" class="btn primary small" :disabled="busy" @click="$emit('start')"><i class="pi pi-play" />{{ busy ? 'Đang bật…' : 'Bật lại' }}</button>
        </template>
        <template v-else><strong>Chưa rõ tình trạng</strong><p>Dịch vụ nhận diện chưa phản hồi.</p></template>
      </div>
      <span class="badge" :class="status.tone"><i aria-hidden="true" />{{ status.text }}</span>
      <p v-if="blind" class="blind" role="alert"><i class="pi pi-eye-slash" aria-hidden="true" />{{ blindAdvice }}</p>
    </div>
    <div v-if="moved" class="moved" role="alert"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><p>{{ movedAdvice }}</p>
      <button v-if="can('Camera.Manage')" type="button" class="action" :disabled="accepting" @click="accept">Góc nhìn này là đúng</button></div>
    <footer>
      <div class="name"><h2>{{ camera.name }}</h2><p>{{ zones ? `${zones} vùng giám sát đang bật` : 'Chưa có vùng nào được bật' }}</p></div>
      <div class="actions">
        <RouterLink class="action" :to="{ path: '/scenarios', query: { cameraId: camera.id } }"><i class="pi pi-pencil" aria-hidden="true" />{{ zones ? 'Vùng' : 'Vẽ vùng' }}</RouterLink>
        <button v-if="can('Camera.Manage') && state !== 'stopped' && state !== 'unknown'" type="button" class="action" :disabled="busy" @click="$emit('stop')"><i class="pi pi-pause" aria-hidden="true" />Dừng</button>
      </div>
    </footer>
  </article>
</template>

<style scoped>
.tile { overflow: hidden; min-width: 0; border-radius: var(--radius); background: var(--wall-2); color: var(--wall-ink); }
.screen { aspect-ratio: 16 / 9; background: var(--wall); }
.tile.watched .screen { --finder: var(--brand); }
.picture { display: block; width: 100%; height: 100%; padding: 0; border: 0; background: none; cursor: zoom-in; }
.picture:focus-visible { outline-offset: -4px; }
.picture img { display: block; width: 100%; height: 100%; object-fit: contain; animation: fade .3s; }
.message { height: 100%; display: grid; place-content: center; justify-items: center; gap: 8px; padding: 44px 28px 28px; text-align: center; font-size: .93rem; }
.message p { max-width: 42ch; color: var(--wall-slate); font-size: .88rem; }
.message .btn { position: relative; z-index: 1; margin-top: 4px; }
.message .btn:not(.primary) { background: transparent; color: var(--wall-ink); border-color: var(--wall-slate); }
.badge { position: absolute; top: 26px; left: 28px; display: flex; align-items: center; gap: 8px; padding: 4px 11px; border-radius: 99px; background: #0b1311d9; font-size: .82rem; font-weight: 700; }
.badge i { width: 8px; height: 8px; border-radius: 50%; background: var(--wall-slate); }
.badge i { position: relative; }
.badge.ok i::after { content: ''; position: absolute; inset: 0; border-radius: 50%; background: inherit; animation: beat 2s ease-out infinite; }
.badge.ok i { background: var(--brand); } .badge.warning i { background: #f3b953; } .badge.critical i { background: #ff6b73; }
.blind { position: absolute; inset: auto 24px 24px; display: flex; gap: 10px; padding: 10px 14px; border-radius: var(--radius-sm); background: #0b1311e6; font-size: .88rem; }
.blind .pi { margin-top: 3px; color: #ff6b73; }
.moved { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; padding: 10px 16px; background: #f3b95324; font-size: .88rem; }
.moved .pi { color: #f3b953; } .moved p { flex: 1 1 260px; }
footer { display: flex; align-items: center; justify-content: space-between; gap: 6px 14px; padding: 12px 16px; flex-wrap: wrap; }
.name { min-width: 0; flex: 1 1 160px; }
.name h2 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 1rem; }
.name p { color: var(--wall-slate); font-size: .86rem; }
.actions { display: flex; gap: 6px; }
.action { display: inline-flex; align-items: center; gap: 7px; min-height: 36px; padding: 0 12px; border: 1px solid #ffffff2e; border-radius: var(--radius-sm); background: transparent; color: var(--wall-ink); font-size: .87rem; font-weight: 650; }
.action:hover { background: #ffffff14; }
.action .pi { font-size: .82rem; }
@media (max-width: 720px) {
  .screen { aspect-ratio: auto; min-height: 180px; } .picture { height: auto; aspect-ratio: 16 / 9; }
  .badge { top: 20px; left: 22px; } .message { padding: 60px 24px 30px; }
}
</style>
