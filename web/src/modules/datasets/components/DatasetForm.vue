<script setup lang="ts">
import { reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { toast } from '../../../core/feedback';
import ModalDialog from '../../../ui/ModalDialog.vue';
import type { Dataset } from '../domain/datasets';

const props = defineProps<{ dataset?: Dataset }>();
const emit = defineEmits<{ close: []; saved: [dataset: Dataset] }>();
const draft = reactive({ name: props.dataset?.name ?? '', origin: props.dataset?.origin ?? '', license: props.dataset?.license ?? '',
  classes: [...props.dataset?.classes ?? ['']] });
const kept = props.dataset?.classes.length ?? 1;
const busy = ref(false); const error = ref('');

async function save() {
  busy.value = true; error.value = '';
  try {
    const { data } = await http.post<Dataset>(`/modelservice/datasets${props.dataset ? `/${props.dataset.id}` : ''}`, draft);
    toast(props.dataset ? 'Đã lưu.' : `Đã tạo bộ ảnh ${data.name}.`);
    emit('saved', data);
  } catch (cause) { error.value = errorText(cause); }
  finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog :title="dataset ? 'Sửa thông tin bộ ảnh' : 'Tạo bộ ảnh'" @close="busy || emit('close')">
    <form id="dataset-form" @submit.prevent="save">
      <label class="field">Tên bộ ảnh<input v-model="draft.name" class="input" minlength="2" maxlength="80" required placeholder="Ví dụ: Điện thoại trong nhà" /></label>
      <fieldset><legend>Các loại cần khoanh</legend>
        <div v-for="(_, index) in draft.classes" :key="index" class="kind">
          <input v-model="draft.classes[index]" class="input" maxlength="40" required :aria-label="`Loại ${index + 1}`" placeholder="Ví dụ: Điện thoại" />
          <button v-if="index >= kept" type="button" class="icon-btn" :aria-label="`Bỏ loại ${index + 1}`" @click="draft.classes.splice(index, 1)"><i class="pi pi-times" aria-hidden="true" /></button>
        </div>
        <button v-if="draft.classes.length < 20" type="button" class="btn small" @click="draft.classes.push('')"><i class="pi pi-plus" aria-hidden="true" />Thêm loại</button>
        <span class="hint">{{ dataset ? 'Đổi tên và thêm loại được, không bỏ bớt loại đã có.' : 'Sau này đổi tên và thêm loại được, nhưng không bỏ bớt được.' }}</span>
      </fieldset>
      <label class="field">Ảnh lấy từ đâu<input v-model="draft.origin" class="input" minlength="2" maxlength="500" required placeholder="Ví dụ: Tự chụp ở nhà" /></label>
      <label class="field">Giấy phép<input v-model="draft.license" class="input" minlength="2" maxlength="120" required placeholder="Ví dụ: Ảnh của tôi" /><span class="hint">Ảnh tải trên mạng: ghi giấy phép của nơi đăng. Người trong ảnh cần đồng ý cho dùng ảnh.</span></label>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="emit('close')">Hủy</button><button class="btn primary" form="dataset-form" :disabled="busy">{{ dataset ? 'Lưu' : 'Tạo bộ ảnh' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
form { display: grid; gap: 12px; }
fieldset { display: grid; justify-items: start; gap: 6px; margin: 0; padding: 0; border: 0; }
legend { padding: 0 0 5px; font-size: .9rem; font-weight: 700; }
.kind { display: flex; gap: 4px; width: 100%; }
.hint { color: var(--slate); font-size: .87rem; }
.notice { margin: 0; }
</style>
