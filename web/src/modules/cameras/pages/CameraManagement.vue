<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { http } from '../../../core/api/http';
import type { Camera } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { activeZones, cameras, cameraState, cameraStatus, fleetError, fleetLoaded, isRunning, loadFleet, startCamera, stopCamera } from '../../../core/stores/fleet';
import { loadPlaces, placeName } from '../../../core/stores/places';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import CameraForm from '../components/CameraForm.vue';
import { useCameraPower } from '../composables/useCameraPower';

const route = useRoute(); const router = useRouter();
const form = ref<{ camera: Camera | null; editConnection: boolean } | null>(null);
const { busyIds, start, stop } = useCameraPower();
const deleting = ref('');

async function remove(camera: Camera) {
  const yes = await confirmDanger({
    title: `Xóa ${camera.name}?`, action: 'Xóa camera',
    body: 'Camera và mọi vùng đã vẽ cho camera này sẽ bị xóa, không lấy lại được. Các cảnh báo đã ghi vẫn được giữ.',
  });
  if (!yes) return;
  deleting.value = camera.id;
  const wasRunning = isRunning(camera.id);
  try {
    if (wasRunning) await stopCamera(camera.id);
    await http.delete(`/cameraservice/cameras/${camera.id}`);
    toast(`Đã xóa ${camera.name}.`);
  } catch (cause) {
    toastError(cause);
    if (wasRunning) await startCamera(camera.id).catch(() => { /* the delete error is already shown */ });
  } finally { deleting.value = ''; await loadFleet(); }
}
function closeForm() {
  form.value = null;
  if (route.query.add || route.query.edit) router.replace({ query: {} });
}
watch(() => [route.query.add, route.query.edit, fleetLoaded.value], ([add, edit, loaded]) => {
  if (!can('Camera.Manage') || !loaded || form.value) return;
  if (add === '1') form.value = { camera: null, editConnection: true };
  const camera = cameras.value.find(item => item.id === edit);
  if (camera) form.value = { camera, editConnection: true };
}, { immediate: true });
onMounted(() => loadPlaces().catch(toastError));
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-camera" aria-hidden="true" />Danh sách camera<small v-if="fleetLoaded">({{ cameras.length }})</small></h1><p>Thêm camera, đổi thông tin kết nối và bật hoặc dừng từng camera.</p></div>
    <button v-if="can('Camera.Manage')" type="button" class="btn primary" @click="form = { camera: null, editConnection: true }"><i class="pi pi-plus" />Thêm camera</button>
  </section>
  <div class="card">
    <StateBlock v-if="!fleetLoaded" kind="loading" title="Đang tải camera…" />
    <StateBlock v-else-if="fleetError && !cameras.length" kind="error" :text="fleetError" @retry="loadFleet" />
    <StateBlock v-else-if="!cameras.length" kind="empty" icon="pi-camera" title="Chưa có camera nào" text="Bạn cần địa chỉ IP và mật khẩu (hoặc mã trên tem) của camera để thêm.">
      <button v-if="can('Camera.Manage')" type="button" class="btn primary" @click="form = { camera: null, editConnection: true }">Thêm camera</button>
    </StateBlock>
    <table v-else class="table stack">
      <thead><tr><th>Camera</th><th>Tình trạng</th><th>Địa điểm</th><th>Vùng đang bật</th><th v-if="can('Camera.Manage')"><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody><tr v-for="camera in cameras" :key="camera.id">
        <td data-label="Camera"><strong>{{ camera.name }}</strong></td>
        <td data-label="Tình trạng"><StatusPill v-bind="cameraStatus(camera.id)" /></td>
        <td data-label="Địa điểm">{{ placeName(camera.placeId) || 'Chưa chọn' }}</td>
        <td data-label="Vùng đang bật"><RouterLink class="link" :to="{ path: '/scenarios', query: { cameraId: camera.id } }">{{ activeZones(camera.id).length ? `${activeZones(camera.id).length} vùng` : 'Vẽ vùng' }}</RouterLink></td>
        <td v-if="can('Camera.Manage')"><div class="row-actions">
          <button v-if="cameraState(camera.id) === 'stopped'" type="button" class="btn small primary" :disabled="busyIds.includes(camera.id)" @click="start(camera)"><i class="pi pi-play" />Bật</button>
          <button v-else-if="cameraState(camera.id) !== 'unknown'" type="button" class="btn small" :disabled="busyIds.includes(camera.id)" @click="stop(camera)"><i class="pi pi-pause" />Dừng</button>
          <button type="button" class="btn small" @click="form = { camera, editConnection: cameraState(camera.id) === 'unreachable' }">Sửa</button>
          <button type="button" class="btn small danger" :disabled="deleting === camera.id" @click="remove(camera)">Xóa</button>
        </div></td>
      </tr></tbody>
    </table>
  </div>
  <CameraForm v-if="form" :camera="form.camera" :edit-connection="form.editConnection" @close="closeForm" />
</template>
