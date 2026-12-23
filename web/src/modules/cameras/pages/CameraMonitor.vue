<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { can, canOpen } from '../../../core/auth/session';
import { activeZones, cameras, cameraState, cameraStatus, detectorDown, fleetError, fleetLoaded, loadFleet, stoppedCameras } from '../../../core/stores/fleet';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import AlertFeed from '../components/AlertFeed.vue';
import CameraTile from '../components/CameraTile.vue';
import { useCameraPower } from '../composables/useCameraPower';
import { usePreviews } from '../composables/usePreviews';

const route = useRoute(); const router = useRouter();
const settingsKey = 'lv-vision-wall';
const wall = reactive({ columns: 0, rows: 0, sort: 'name', smooth: true });
try { Object.assign(wall, JSON.parse(localStorage.getItem(settingsKey) || '{}')); } catch { /* keep defaults */ }
watch(wall, value => localStorage.setItem(settingsKey, JSON.stringify(value)));

const { busyIds, start, stop } = useCameraPower();
const sorted = computed(() => [...cameras.value].sort((a, b) => wall.sort === 'fps'
  ? b.fps - a.fps : a.name.localeCompare(b.name, 'vi')));
const focused = computed(() => cameras.value.find(item => item.id === route.query.focus));
const columns = computed(() => {
  if (focused.value) return 1;
  if (wall.columns) return wall.columns;
  const count = cameras.value.length;
  return count <= 1 ? 1 : count <= 4 ? 2 : count <= 9 ? 3 : 4;
});
const visible = computed(() => focused.value ? [focused.value]
  : wall.rows ? sorted.value.slice(0, wall.rows * columns.value) : sorted.value);
const hiddenCount = computed(() => focused.value ? 0 : cameras.value.length - visible.value.length);
const frames = usePreviews(
  computed(() => visible.value.filter(item => cameraState(item.id) === 'live').map(item => item.id)),
  computed(() => wall.smooth ? 100 : 1000));
const settingsOpen = ref(false);

function toggleFocus(id: string) {
  router.replace({ query: focused.value || cameras.value.length === 1 ? {} : { focus: id } });
}
async function startAll() { for (const camera of [...stoppedCameras.value]) await start(camera); }
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-video" aria-hidden="true" />{{ focused ? focused.name : 'Hình trực tiếp' }}<small v-if="!focused && fleetLoaded">({{ cameras.length }})</small></h1></div>
    <div class="page-actions">
      <button v-if="focused" type="button" class="btn" @click="router.replace({ query: {} })"><i class="pi pi-th-large" />Xem tất cả camera</button>
      <button v-else-if="cameras.length" type="button" class="btn" :aria-expanded="settingsOpen" @click="settingsOpen = !settingsOpen"><i class="pi pi-sliders-h" />Cách hiển thị</button>
      <RouterLink v-if="can('Camera.Manage')" class="btn primary" to="/camera-management?add=1"><i class="pi pi-plus" />Thêm camera</RouterLink>
    </div>
  </section>

  <form v-if="settingsOpen && !focused" class="card settings" @submit.prevent>
    <label class="field">Số cột<select v-model.number="wall.columns" class="input"><option :value="0">Tự động</option><option v-for="n in 4" :key="n" :value="n">{{ n }} cột</option></select></label>
    <label class="field">Số hàng<select v-model.number="wall.rows" class="input"><option :value="0">Hiện hết</option><option v-for="n in 4" :key="n" :value="n">{{ n }} hàng</option></select></label>
    <label class="field">Sắp xếp<select v-model="wall.sort" class="input"><option value="name">Theo tên</option><option value="fps">Tốc độ hình cao trước</option></select></label>
    <label class="switch"><input v-model="wall.smooth" type="checkbox" /><span>Hình mượt<small class="muted">Tắt để đỡ nặng máy, hình đổi mỗi giây</small></span></label>
  </form>

  <div v-if="detectorDown" class="notice critical" role="alert"><i class="pi pi-exclamation-triangle" /><div><strong>Dịch vụ nhận diện không phản hồi.</strong> Hiện không có camera nào được giám sát.</div><RouterLink class="btn small" to="/system">Xem tình trạng hệ thống</RouterLink></div>
  <div v-else-if="stoppedCameras.length && stoppedCameras.length < cameras.length || stoppedCameras.length > 1" class="notice critical" role="alert">
    <i class="pi pi-exclamation-triangle" />
    <div><strong>{{ stoppedCameras.length }} camera đang dừng</strong> nên không phát hiện được gì: {{ stoppedCameras.map(item => item.name).join(', ') }}.</div>
    <button v-if="can('Camera.Manage')" type="button" class="btn small" :disabled="busyIds.length > 0" @click="startAll">Bật lại tất cả</button>
  </div>
  <div v-if="fleetError && cameras.length" class="notice warning" role="alert"><i class="pi pi-wifi" /><div>{{ fleetError }} Màn hình đang giữ thông tin lần cuối.</div></div>

  <div class="layout" :class="{ solo: !canOpen('Alert.Read') }">
    <section aria-label="Hình trực tiếp">
      <div v-if="!cameras.length" class="card">
        <StateBlock v-if="!fleetLoaded" kind="loading" title="Đang tải camera…" />
        <StateBlock v-else-if="fleetError" kind="error" :text="fleetError" @retry="loadFleet" />
        <StateBlock v-else kind="empty" icon="pi-video" title="Chưa có camera nào" text="Thêm camera đầu tiên, sau đó vẽ vùng cần giám sát lên hình.">
          <RouterLink v-if="can('Camera.Manage')" class="btn primary" to="/camera-management?add=1">Thêm camera</RouterLink>
        </StateBlock>
      </div>
      <div v-else class="wall" :style="{ '--columns': columns }">
        <CameraTile v-for="camera in visible" :key="camera.id" :camera="camera" :frame="frames[camera.id]" :focused="!!focused" :busy="busyIds.includes(camera.id)" @start="start(camera)" @stop="stop(camera)" @focus="toggleFocus(camera.id)" />
      </div>
      <p v-if="hiddenCount > 0" class="muted small more">Còn {{ hiddenCount }} camera chưa hiện. Tăng số hàng trong “Cách hiển thị” để xem hết.</p>

      <details v-if="cameras.length" class="card specs">
        <summary>Thông số kỹ thuật</summary>
        <div class="table-scroll"><table class="table stack">
          <thead><tr><th>Camera</th><th>Tình trạng</th><th class="numeric">Hình mỗi giây</th><th class="numeric">Thời gian xử lý thường gặp</th><th class="numeric">Lúc chậm</th><th>Bộ xử lý</th><th class="numeric">Vùng bật</th></tr></thead>
          <tbody><tr v-for="camera in sorted" :key="camera.id">
            <td data-label="Camera"><strong>{{ camera.name }}</strong></td>
            <td data-label="Tình trạng"><StatusPill v-bind="cameraStatus(camera.id)" /></td>
            <td class="numeric" data-label="Hình mỗi giây">{{ camera.fps.toFixed(1) }} / {{ camera.targetFps }}</td>
            <td class="numeric" data-label="Thời gian xử lý (p50)">{{ camera.p50Ms.toFixed(0) }} ms</td>
            <td class="numeric" data-label="Lúc chậm (p95)">{{ camera.p95Ms.toFixed(0) }} ms</td>
            <td data-label="Bộ xử lý"><code>{{ camera.workerId || 'Chưa có' }}</code></td>
            <td class="numeric" data-label="Vùng bật">{{ activeZones(camera.id).length }}</td>
          </tr></tbody>
        </table></div>
      </details>
    </section>
    <AlertFeed v-if="canOpen('Alert.Read')" />
  </div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 350px; gap: 10px; }
.layout.solo { grid-template-columns: minmax(0, 1fr); }
.wall { display: grid; grid-template-columns: repeat(var(--columns), minmax(0, 1fr)); gap: 10px; }
.settings { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 10px 10px; padding: 12px 12px; margin-bottom: 8px; }
.settings .field { flex: 0 1 190px; }
.switch { min-height: var(--control); }
.switch small { display: block; font-weight: 500; }
.more { margin-top: 12px; }
.specs { margin-top: 8px; }
.specs summary { padding: 8px 12px; font-weight: 700; font-size: .93rem; cursor: pointer; }
.specs[open] summary { border-bottom: 1px solid var(--line); }
@media (max-width: 1180px) { .layout { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 720px) { .wall { grid-template-columns: minmax(0, 1fr); } .settings .field { flex: 1 1 130px; } }
</style>
