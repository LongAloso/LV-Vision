<script setup lang="ts">
import { computed, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { toast } from '../../../core/feedback';
import { formatBytes } from '../../../core/labels';
import ModalDialog from '../../../ui/ModalDialog.vue';
import type { ModelVersion } from '../domain/models';

const props = defineProps<{ purposes: string[]; maxBytes: number }>();
const emit = defineEmits<{ close: []; saved: [] }>();
const draft = reactive({ purpose: '', learnedFrom: '', license: '', foundPercent: '', rightPercent: '', note: '' });
const file = ref<File | null>(null); const fileError = ref(''); const error = ref(''); const sent = ref<number | null>(null);
const busy = computed(() => sent.value !== null);
const progress = computed(() => sent.value === null ? 'Thêm model' : sent.value < 100 ? `Đang tải lên ${sent.value}%` : 'Đang kiểm tra model…');

function choose(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null;
  fileError.value = !file.value ? '' : !file.value.name.toLowerCase().endsWith('.onnx') ? 'Chỉ nhận file .onnx. File .pt có thể chứa mã độc nên không được nhận.'
    : file.value.size > props.maxBytes ? `File nặng ${formatBytes(file.value.size)}, tối đa ${formatBytes(props.maxBytes)}.` : '';
}
async function save() {
  if (!file.value || fileError.value) return;
  const form = new FormData();
  form.append('file', file.value);
  for (const [key, value] of Object.entries(draft)) form.append(key, String(value ?? ''));
  sent.value = 0; error.value = '';
  try {
    const { data } = await http.post<ModelVersion>('/modelservice/models', form, { timeout: 600000,
      onUploadProgress: event => { sent.value = Math.floor(100 * (event.progress ?? 0)); } });
    toast(`Đã thêm ${data.purposeName}, bản ${data.version}. Bản này chưa được chọn dùng.`);
    emit('saved');
  } catch (cause) { error.value = errorText(cause); }
  finally { sent.value = null; }
}
</script>

<template>
  <ModalDialog title="Thêm model" @close="busy || emit('close')">
    <form id="model-form" @submit.prevent="save">
      <label class="field">File model (.onnx)<input class="input" type="file" :aria-invalid="!!fileError" accept=".onnx" required :disabled="busy" @change="choose" /><span class="hint">Model YOLO loại tìm đồ vật, tối đa {{ formatBytes(maxBytes) }}.</span></label>
      <div v-if="fileError" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ fileError }}</div></div>
      <label class="field">Dùng để nhận ra<input v-model="draft.purpose" class="input" list="model-purposes" maxlength="80" required placeholder="Ví dụ: Điện thoại" /><span class="hint">Cùng tên với model đã có thì thành bản mới của model đó.</span></label>
      <datalist id="model-purposes"><option v-for="name in purposes" :key="name" :value="name" /></datalist>
      <label class="field">Học từ dữ liệu nào<input v-model="draft.learnedFrom" class="input" maxlength="500" required placeholder="Tên bộ ảnh, số ảnh" /></label>
      <label class="field">Giấy phép<input v-model="draft.license" class="input" maxlength="120" required placeholder="Ví dụ: AGPL-3.0" /><span class="hint">Ghi cả giấy phép của model gốc và của bộ ảnh.</span></label>
      <div class="pair">
        <label class="field">Tìm ra (%)<input v-model="draft.foundPercent" class="input" type="number" min="0" max="100" step="0.1" /><span class="hint">Trong 100 vật có thật, tìm ra bao nhiêu.</span></label>
        <label class="field">Báo đúng (%)<input v-model="draft.rightPercent" class="input" type="number" min="0" max="100" step="0.1" /><span class="hint">Trong 100 lần báo, đúng bao nhiêu.</span></label>
      </div>
      <p class="muted small">Chỉ điền điểm khi model đã được thi trên ảnh nó chưa từng học. Chưa thi thì để trống.</p>
      <label class="field">Ghi chú<textarea v-model="draft.note" class="input" rows="2" maxlength="1000" /></label>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="emit('close')">Hủy</button><button class="btn primary" form="model-form" :disabled="busy || !!fileError">{{ progress }}</button></template>
  </ModalDialog>
</template>

<style scoped>
form { display: grid; gap: 12px; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.notice { margin: 0; }
@media (max-width: 560px) { .pair { grid-template-columns: 1fr; } }
</style>
