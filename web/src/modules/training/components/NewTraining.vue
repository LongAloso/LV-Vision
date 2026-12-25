<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import type { Dataset, DatasetDetail, DatasetList } from '../../datasets/domain/datasets';
import { beforeStarting, durationText, expectedSeconds, sizes, type TrainingList } from '../domain/trainings';

const props = defineProps<{ list: TrainingList; datasetId?: string; releaseId?: string }>();
const emit = defineEmits<{ close: []; started: [] }>();
const datasets = ref<Dataset[] | null>(null); const detail = ref<DatasetDetail | null>(null);
const purposes = ref<string[]>([]); const error = ref(''); const busy = ref(false);
const draft = reactive({ datasetId: props.datasetId ?? '', releaseId: props.releaseId ?? '', purpose: '', size: 416, rounds: 30 });
const release = computed(() => detail.value?.releases.find(item => item.id === draft.releaseId));
const notes = computed(() => release.value ? beforeStarting(release.value.parts, release.value.classes) : []);
const roundsFine = computed(() => Number.isInteger(draft.rounds) && draft.rounds >= 1 && draft.rounds <= 300);
const expected = computed(() => release.value && roundsFine.value ? durationText(expectedSeconds(release.value.parts.LEARN.pictures, draft.size, draft.rounds, props.list)) : '');

async function loadDetail() {
  detail.value = null;
  if (!draft.datasetId) return;
  const asked = draft.datasetId;
  try {
    const { data } = await http.get<DatasetDetail>(`/modelservice/datasets/${asked}`);
    if (asked !== draft.datasetId) return;
    detail.value = data;
    if (!release.value) draft.releaseId = data.releases[0]?.id ?? '';
    draft.purpose = data.classes.length === 1 ? data.classes[0] : data.name;
  } catch (cause) { error.value = errorText(cause); }
}
watch(() => draft.datasetId, loadDetail);
onMounted(async () => {
  try {
    const [sets, models] = await Promise.all([http.get<DatasetList>('/modelservice/datasets'), http.get<{ items: { purposeName: string }[] }>('/modelservice/models')]);
    datasets.value = sets.data.items; purposes.value = [...new Set(models.data.items.map(item => item.purposeName))];
    if (draft.datasetId) await loadDetail(); else draft.datasetId = datasets.value[0]?.id ?? '';
  } catch (cause) { error.value = errorText(cause); }
});
async function start() {
  busy.value = true; error.value = '';
  try {
    await http.post('/modelservice/trainings', { releaseId: draft.releaseId, purpose: draft.purpose, size: draft.size, rounds: draft.rounds });
    emit('started');
  } catch (cause) { error.value = errorText(cause); }
  finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog title="Huấn luyện model mới" @close="busy || emit('close')">
    <form id="new-training" @submit.prevent="start">
      <p v-if="!datasets && !error" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang tải…</p>
      <p v-else-if="datasets && !datasets.length">Chưa có bộ ảnh nào. Hãy tạo một bộ ở trang <RouterLink class="link" to="/datasets">Bộ ảnh huấn luyện</RouterLink> trước.</p>
      <template v-else-if="datasets">
        <label class="field">Học từ bộ ảnh<select v-model="draft.datasetId" class="input"><option v-for="item in datasets" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
        <p v-if="detail && !detail.releases.length">Bộ này chưa chốt bản nào. Hãy mở <RouterLink class="link" :to="`/datasets/${detail.id}`">bộ ảnh</RouterLink>, duyệt ảnh rồi bấm Chốt bản mới.</p>
        <template v-else-if="detail">
          <label class="field">Bản đã chốt<select v-model="draft.releaseId" class="input"><option v-for="item in detail.releases" :key="item.id" :value="item.id">Bản {{ item.number }}: {{ item.parts.LEARN.pictures }} ảnh để học</option></select></label>
          <label class="field">Dùng để nhận ra<input v-model.trim="draft.purpose" class="input" list="training-purposes" minlength="2" maxlength="80" required /><span class="hint">Trùng tên với model đã có thì kết quả là một bản mới của model đó, và được so điểm với bản đang chọn.</span></label>
          <datalist id="training-purposes"><option v-for="name in purposes" :key="name" :value="name" /></datalist>
          <fieldset><legend>Cách học</legend><label v-for="item in sizes" :key="item.value" class="choice"><input v-model="draft.size" type="radio" :value="item.value" /><span><strong>{{ item.text }}</strong><br /><span class="muted small">{{ item.hint }}</span></span></label></fieldset>
          <label class="field">Số vòng<input v-model.number="draft.rounds" class="input" type="number" min="1" max="300" step="1" required /><span class="hint">Mỗi vòng, model xem hết phần học một lần. 30 vòng là mức nên thử trước. Nếu điểm không tăng nữa thì tự dừng sớm.</span></label>
          <p v-if="expected" role="status">Mất khoảng <strong>{{ expected }}</strong>. Trong lúc học, những việc khác trên cùng máy có thể chậm lại.</p>
          <p v-for="line in notes" :key="line" class="warn small"><i class="pi pi-exclamation-triangle" aria-hidden="true" /> {{ line }}</p>
        </template>
      </template>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="emit('close')">Hủy</button><button class="btn primary" form="new-training" :disabled="busy || !release || !roundsFine">Bắt đầu huấn luyện</button></template>
  </ModalDialog>
</template>

<style scoped>
form { display: grid; gap: 12px; }
fieldset { display: grid; gap: 8px; margin: 0; padding: 0; border: 0; }
legend { padding: 0 0 5px; font-size: .9rem; font-weight: 700; }
.choice { display: flex; gap: 9px; align-items: flex-start; cursor: pointer; }
.choice input { margin-top: 3px; accent-color: var(--brand); }
.warn { margin: 0; color: var(--warning); }
.notice { margin: 0; }
</style>
