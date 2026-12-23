<script setup lang="ts">
import { reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Behavior } from '../../../core/api/types';
import { toast } from '../../../core/feedback';
import { severityOptions } from '../../../core/labels';
import ModalDialog from '../../../ui/ModalDialog.vue';
import { fromJson, fromRows, parameterName, toRows, type ParameterRow } from '../domain/parameters';

const props = defineProps<{ behavior: Behavior | null }>();
const emit = defineEmits<{ close: []; saved: [] }>();
const source = props.behavior;
const draft = reactive({
  code: source?.code || '', nameVi: source?.nameVi || '', nameEn: source?.nameEn || '', detectTemplate: source?.detectTemplate || 'POSTURE_STATE',
  severity: source?.severity || 'WARNING', zoneType: source?.zoneType || '', isActive: source?.isActive ?? true,
});
const rows = ref<ParameterRow[]>(toRows(source?.parameters || {}));
const json = ref(''); const asJson = ref(false);
const busy = ref(false); const error = ref('');

function setMode(next: boolean) {
  if (next === asJson.value) return;
  error.value = '';
  try {
    if (next) json.value = JSON.stringify(fromRows(rows.value), null, 2); else rows.value = toRows(fromJson(json.value));
    asJson.value = next;
  } catch (cause) { error.value = errorText(cause); }
}
async function save() {
  busy.value = true; error.value = '';
  try {
    const body = { ...draft, parameters: asJson.value ? fromJson(json.value) : fromRows(rows.value) };
    if (source) await http.put(`/alertservice/behaviors/${source.id}`, body); else await http.post('/alertservice/behaviors', body);
    toast(source ? `Đã lưu phiên bản mới của ${draft.nameVi}.` : `Đã thêm hành vi ${draft.nameVi}.`);
    emit('saved');
  } catch (cause) { error.value = errorText(cause); }
  finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog :title="source ? `Sửa ${source.nameVi}` : 'Thêm hành vi'" @close="emit('close')">
    <form id="behavior-form" @submit.prevent="save">
      <p v-if="source" class="muted">Lưu sẽ tạo phiên bản mới sau {{ source.version }}. Các phiên bản cũ vẫn còn trong lịch sử.</p>
      <div class="pair"><label class="field">Tên tiếng Việt<input v-model="draft.nameVi" class="input" maxlength="160" placeholder="Ví dụ: Người đang ngồi" required /></label>
        <label class="field">Tên tiếng Anh<input v-model="draft.nameEn" class="input" maxlength="160" required /></label></div>
      <label class="field">Mã hành vi<input v-model="draft.code" class="input" :readonly="!!source" maxlength="100" pattern="[A-Z][A-Z0-9_]+" title="Chữ in hoa không dấu, số và dấu gạch dưới" placeholder="Ví dụ: PERSON_SITTING" required /><span class="hint">{{ source ? 'Mã không đổi được sau khi tạo.' : 'Chữ in hoa không dấu, số và dấu gạch dưới. Không đổi được sau khi tạo.' }}</span></label>
      <div class="pair"><label class="field">Mức độ cảnh báo<select v-model="draft.severity" class="input"><option v-for="item in severityOptions" :key="item.value" :value="item.value">{{ item.text }}</option></select></label>
        <label class="field">Loại vùng áp dụng<input v-model="draft.zoneType" class="input" maxlength="80" placeholder="Ví dụ: Lối đi" required /></label></div>
      <label class="field">Mẫu phát hiện<input v-model="draft.detectTemplate" class="input" maxlength="80" required /><span class="hint">Tên mẫu trong bộ phát hiện AI. Giữ POSTURE_STATE nếu là hành vi theo tư thế.</span></label>
      <fieldset>
        <legend>Tham số</legend>
        <div class="segmented"><button type="button" :aria-pressed="!asJson" @click="setMode(false)">Từng dòng</button><button type="button" :aria-pressed="asJson" @click="setMode(true)">JSON</button></div>
        <textarea v-if="asJson" v-model="json" class="input code" rows="7" aria-label="Tham số dạng JSON" spellcheck="false" />
        <template v-else>
          <div v-for="(row, index) in rows" :key="index" class="row"><label class="field"><span class="sr-only">Tên tham số {{ index + 1 }}</span><input v-model="row.key" class="input" placeholder="Tên" /><span v-if="parameterName(row.key)" class="hint">{{ parameterName(row.key) }}</span></label>
            <label class="field"><span class="sr-only">Giá trị {{ row.key }}</span><input v-model="row.value" class="input" placeholder="Giá trị" /></label>
            <button type="button" class="icon-btn" :aria-label="`Bỏ tham số ${row.key || index + 1}`" @click="rows.splice(index, 1)"><i class="pi pi-times" /></button></div>
          <button type="button" class="btn small" @click="rows.push({ key: '', value: '' })"><i class="pi pi-plus" />Thêm tham số</button>
        </template>
        <p class="muted small">Bộ phát hiện AI chưa tự dùng tham số mới sửa ở đây. Người phụ trách kỹ thuật cần cập nhật và thử lại tại hiện trường.</p>
      </fieldset>
      <label class="switch"><input v-model="draft.isActive" type="checkbox" role="switch" />{{ draft.isActive ? 'Đang bật' : 'Đang tắt' }}</label>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="emit('close')">Hủy</button><button class="btn primary" form="behavior-form" :disabled="busy">{{ busy ? 'Đang lưu…' : source ? 'Lưu phiên bản mới' : 'Thêm hành vi' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
form { display: grid; gap: 10px; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
fieldset { display: grid; gap: 10px; justify-items: start; min-width: 0; margin: 0; padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
legend { padding: 0 6px; font-size: .9rem; font-weight: 700; }
.row { display: grid; grid-template-columns: 1fr 1fr 40px; gap: 8px; width: 100%; align-items: start; }
.code { font-family: var(--mono); font-size: .88rem; }
.notice { margin: 0; }
@media (max-width: 560px) { .pair { grid-template-columns: 1fr; } }
</style>
