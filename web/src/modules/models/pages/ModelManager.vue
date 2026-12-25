<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { formatBytes, formatDateTime } from '../../../core/labels';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import ModelForm from '../components/ModelForm.vue';
import ModelTrial from '../components/ModelTrial.vue';
import { byPurpose, choosing, classesText, percent, scoreOf, scoreSource, stateOf, type ModelList, type ModelVersion } from '../domain/models';

const url = '/modelservice/models';
const data = ref<ModelList | null>(null); const error = ref(''); const busy = ref('');
const adding = ref(false); const trying = ref<ModelVersion | null>(null);
const groups = computed(() => byPurpose(data.value?.items ?? []));

async function load() {
  try { data.value = (await http.get<ModelList>(url)).data; error.value = ''; }
  catch (cause) { data.value = null; error.value = errorText(cause); }
}
async function run(item: ModelVersion, request: () => Promise<unknown>, done: string) {
  busy.value = item.id;
  try { await request(); toast(done); } catch (cause) { toastError(cause); }
  await load(); busy.value = '';
}
async function use(item: ModelVersion, versions: ModelVersion[]) {
  const current = versions.find(other => other.state === 'ACTIVE');
  const body = [choosing(item, current), current ? `Bản ${current.version} được giữ lại, bạn có thể quay về bất cứ lúc nào.` : ''].filter(Boolean).join(' ');
  if (await confirmDanger({ title: `Chọn ${item.purposeName}, bản ${item.version}?`, body, action: item.state === 'RETIRED' ? 'Quay lại bản này' : 'Chọn bản này' }))
    await run(item, () => http.post(`${url}/${item.id}/use`), `Đã chọn ${item.purposeName}, bản ${item.version}.`);
}
async function remove(item: ModelVersion) {
  if (await confirmDanger({ title: `Xóa ${item.purposeName}, bản ${item.version}?`, body: 'File model bị xóa hẳn, không lấy lại được.', action: 'Xóa model' }))
    await run(item, () => http.delete(`${url}/${item.id}`), `Đã xóa ${item.purposeName}, bản ${item.version}.`);
}
onMounted(load);
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-microchip-ai" aria-hidden="true" />Model AI</h1><p>Các bản model, điểm thi của từng bản, và bản nào được chọn.</p></div>
    <div v-if="data && can('Model.Manage')" class="page-actions"><button type="button" class="btn primary" @click="adding = true"><i class="pi pi-plus" aria-hidden="true" />Thêm model</button></div></section>
  <div v-if="!data" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load" /></div>
  <template v-else>
    <div class="notice"><i class="pi pi-info-circle" aria-hidden="true" /><div>Camera chưa dùng model ở trang này. Bạn có thể thêm, thử và chọn trước. Lựa chọn sẽ có tác dụng khi phần nhận diện điện thoại được lắp vào.</div></div>
    <section v-for="group in groups" :key="group.purpose" class="card">
      <div class="card-head"><h2>{{ group.name }}</h2></div>
      <div class="table-scroll"><table class="table stack">
        <thead><tr><th>Bản</th><th>Trạng thái</th><th>Nhận ra</th><th class="numeric">Tìm ra</th><th class="numeric">Báo đúng</th><th>Điểm từ đâu</th><th>Học từ</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
        <tbody><tr v-for="item in group.versions" :key="item.id">
          <td data-label="Bản"><span><strong>Bản {{ item.version }}</strong><br /><span class="muted small">{{ formatDateTime(item.createdAt) }}, {{ item.createdBy }}</span></span></td>
          <td data-label="Trạng thái"><StatusPill v-bind="stateOf(item)" /></td>
          <td data-label="Nhận ra">{{ classesText(item.classes) }}</td>
          <td class="numeric" data-label="Tìm ra">{{ percent(scoreOf(item).foundPercent) }}</td>
          <td class="numeric" data-label="Báo đúng">{{ percent(scoreOf(item).rightPercent) }}</td>
          <td data-label="Điểm từ đâu"><span class="wrap">{{ scoreSource(item) }}</span></td>
          <td data-label="Học từ"><span class="wrap">{{ item.learnedFrom }}<br /><span class="muted small">{{ item.license }}, {{ formatBytes(item.sizeBytes) }}, ảnh {{ item.width }} × {{ item.height }}<template v-if="item.note">. {{ item.note }}</template></span></span></td>
          <td><div v-if="can('Model.Manage')" class="row-actions">
            <button v-if="!item.fileMissing" type="button" class="btn small" @click="trying = item">Thử trên ảnh</button>
            <button v-if="item.state !== 'ACTIVE' && !item.fileMissing" type="button" class="btn small" :disabled="!!busy" @click="use(item, group.versions)">{{ item.state === 'RETIRED' ? 'Quay lại bản này' : 'Chọn bản này' }}</button>
            <button v-if="item.state !== 'ACTIVE'" type="button" class="btn small danger" :disabled="!!busy" @click="remove(item)">Xóa</button>
          </div></td>
        </tr></tbody>
      </table></div>
    </section>
    <div v-if="!groups.length" class="card"><StateBlock kind="empty" icon="pi-microchip-ai" title="Chưa có model nào được thêm" :text="can('Model.Manage') ? 'Bấm Thêm model để tải lên một file .onnx.' : ''" /></div>
    <section class="card"><div class="card-head"><h2>Có sẵn trong phần mềm</h2></div>
      <div class="table-scroll"><table class="table stack">
        <thead><tr><th>Tên</th><th>Trạng thái</th><th>Dùng cho</th><th>Model</th></tr></thead>
        <tbody><tr v-for="item in data.builtIn" :key="item.name"><td data-label="Tên"><strong>{{ item.name }}</strong></td><td data-label="Trạng thái"><StatusPill tone="ok" text="Đang dùng" /></td><td data-label="Dùng cho">{{ item.usedFor }}</td><td data-label="Model">{{ item.model }}, {{ item.license }}</td></tr></tbody>
      </table></div>
      <p class="card-body muted small">Model này đi kèm phần mềm, chỉ thay được khi cập nhật bản mới.</p></section>
  </template>
  <ModelForm v-if="adding && data" :purposes="groups.map(group => group.name)" :max-bytes="data.maxBytes" @close="adding = false" @saved="adding = false; load()" />
  <ModelTrial v-if="trying" :model="trying" @close="trying = null" />
</template>

<style scoped>
.card { margin-bottom: 8px; }
@media (min-width: 721px) {
  .wrap { display: block; min-width: 180px; }
  .row-actions { flex-wrap: wrap; }
}
.wrap { overflow-wrap: break-word; }
.numeric { white-space: nowrap; }
</style>
