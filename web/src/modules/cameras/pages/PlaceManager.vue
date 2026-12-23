<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Place } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { cameras, loadFleet } from '../../../core/stores/fleet';
import { loadPlaces, places } from '../../../core/stores/places';
import ModalDialog from '../../../ui/ModalDialog.vue';
import StateBlock from '../../../ui/StateBlock.vue';

const state = ref<'loading' | 'ready' | 'error'>('loading');
const error = ref(''); const formError = ref(''); const busy = ref(false);
const editing = ref<Place | 'new' | null>(null);
const draft = reactive({ name: '', floor: '', description: '' });
const camerasAt = (id: string) => cameras.value.filter(item => item.placeId === id);

async function load() {
  state.value = 'loading';
  try { await loadPlaces(); state.value = 'ready'; } catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
function open(place: Place | 'new') {
  editing.value = place; formError.value = '';
  Object.assign(draft, place === 'new' ? { name: '', floor: '', description: '' }
    : { name: place.name, floor: place.floor || '', description: place.description || '' });
}
async function save() {
  const place = editing.value;
  if (!place || !draft.name.trim()) return;
  busy.value = true; formError.value = '';
  const body = { name: draft.name.trim(), floor: draft.floor.trim() || null, description: draft.description.trim() || null,
    plcDevice: place === 'new' ? null : place.plcDevice };
  try {
    if (place === 'new') await http.post('/cameraservice/places', body);
    else await http.put(`/cameraservice/places/${place.id}`, body);
    editing.value = null; toast('Đã lưu địa điểm.'); await loadPlaces();
  } catch (cause) { formError.value = errorText(cause); }
  finally { busy.value = false; }
}
async function remove(place: Place) {
  const used = camerasAt(place.id).length;
  const yes = await confirmDanger({ title: `Xóa ${place.name}?`, action: 'Xóa địa điểm',
    body: used ? `${used} camera đang ở đây sẽ chuyển thành chưa chọn địa điểm. Camera và cảnh báo vẫn giữ nguyên.` : 'Địa điểm này chưa có camera nào.' });
  if (!yes) return;
  try { await http.delete(`/cameraservice/places/${place.id}`); toast(`Đã xóa ${place.name}.`); await Promise.all([loadPlaces(), loadFleet()]); }
  catch (cause) { toastError(cause); }
}
onMounted(load);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-map-marker" aria-hidden="true" />Danh sách địa điểm<small v-if="state === 'ready'">({{ places.length }})</small></h1><p>Nơi đặt camera, ví dụ Kho A hay Xưởng 2. Dùng để lọc cảnh báo theo khu vực.</p></div>
    <button v-if="can('Camera.Manage')" type="button" class="btn primary" @click="open('new')"><i class="pi pi-plus" />Thêm địa điểm</button>
  </section>
  <div class="card">
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <StateBlock v-else-if="!places.length" kind="empty" icon="pi-map-marker" title="Chưa có địa điểm nào" text="Thêm địa điểm rồi chọn nó khi sửa camera.">
      <button v-if="can('Camera.Manage')" type="button" class="btn primary" @click="open('new')">Thêm địa điểm</button>
    </StateBlock>
    <table v-else class="table stack">
      <thead><tr><th>Địa điểm</th><th>Tầng, khu</th><th>Ghi chú</th><th>Camera</th><th v-if="can('Camera.Manage')"><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody><tr v-for="place in places" :key="place.id">
        <td data-label="Địa điểm"><strong>{{ place.name }}</strong></td>
        <td data-label="Tầng, khu">{{ place.floor || 'Chưa ghi' }}</td>
        <td data-label="Ghi chú">{{ place.description || 'Chưa ghi' }}</td>
        <td data-label="Camera">{{ camerasAt(place.id).map(item => item.name).join(', ') || 'Chưa có' }}</td>
        <td v-if="can('Camera.Manage')"><div class="row-actions"><button type="button" class="btn small" @click="open(place)">Sửa</button><button type="button" class="btn small danger" @click="remove(place)">Xóa</button></div></td>
      </tr></tbody>
    </table>
  </div>
  <ModalDialog v-if="editing" :title="editing === 'new' ? 'Thêm địa điểm' : `Sửa ${editing.name}`" @close="editing = null">
    <form id="place-form" class="form" @submit.prevent="save">
      <label class="field">Tên địa điểm<input v-model="draft.name" class="input" maxlength="160" placeholder="Ví dụ: Kho A" required /></label>
      <label class="field">Tầng, khu (không bắt buộc)<input v-model="draft.floor" class="input" maxlength="80" /></label>
      <label class="field">Ghi chú (không bắt buộc)<textarea v-model="draft.description" class="input" maxlength="500" rows="2" /></label>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="editing = null">Hủy</button><button form="place-form" class="btn primary" :disabled="busy">{{ busy ? 'Đang lưu…' : 'Lưu địa điểm' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 10px; }
.notice { margin: 0; }
</style>
