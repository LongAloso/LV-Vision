<script setup lang="ts">
/** Which model, which of its classes means which of ours, and how sure it has to be. */
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import type { ModelList } from '../../models/domain/models';
import { mappingOf, matching } from '../domain/datasets';

const props = defineProps<{ title: string; action: string; url: string; classes: string[]; sure: number; hint: string; about: string }>();
const emit = defineEmits<{ close: []; started: [] }>();
const models = ref<ModelList['items'] | null>(null); const error = ref(''); const busy = ref(false);
const draft = reactive({ modelId: '', sure: props.sure, chosen: props.classes.map(() => '') });
const model = computed(() => models.value?.find(item => item.id === draft.modelId));
const mapped = computed(() => mappingOf(draft.chosen));
watch(model, value => { draft.chosen = matching(props.classes, value?.classes ?? []); });

onMounted(async () => {
  try {
    models.value = (await http.get<ModelList>('/modelservice/models')).data.items.filter(item => !item.fileMissing);
    draft.modelId = models.value[0]?.id ?? '';
  } catch (cause) { error.value = errorText(cause); }
});
async function start() {
  if (mapped.value.problem) return;
  busy.value = true; error.value = '';
  try {
    await http.post(props.url, { modelId: draft.modelId, mapping: mapped.value.mapping, confidence: draft.sure / 100 });
    emit('started');
  } catch (cause) { error.value = errorText(cause); }
  finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog :title="title" @close="busy || emit('close')">
    <form id="model-order" @submit.prevent="start">
      <p>{{ about }}</p>
      <p v-if="!models && !error" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang tải…</p>
      <p v-else-if="models && !models.length">Chưa có model nào. Hãy thêm một model ở trang <RouterLink class="link" to="/models">Model AI</RouterLink> trước.</p>
      <template v-else-if="models">
        <label class="field">Dùng model<select v-model="draft.modelId" class="input"><option v-for="item in models" :key="item.id" :value="item.id">{{ item.purposeName }}, bản {{ item.version }}</option></select></label>
        <fieldset><legend>Loại nào của model là loại nào của mình</legend>
          <label v-for="(name, kind) in classes" :key="kind" class="pair"><span>{{ name }}</span>
            <select v-model="draft.chosen[kind]" class="input"><option value="">Không tìm loại này</option><option v-for="theirs in model?.classes" :key="theirs" :value="theirs">{{ theirs }}</option></select></label>
        </fieldset>
        <p v-if="mapped.problem" class="problem" role="status">{{ mapped.problem }}</p>
        <label class="field">Lấy khung mà AI chắc từ {{ draft.sure }}%<input v-model.number="draft.sure" type="range" min="5" max="95" step="5" /><span class="hint">{{ hint }}</span></label>
      </template>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" :disabled="busy" @click="emit('close')">Hủy</button><button class="btn primary" form="model-order" :disabled="busy || !model || !!mapped.problem">{{ action }}</button></template>
  </ModalDialog>
</template>

<style scoped>
form { display: grid; gap: 12px; }
fieldset { display: grid; gap: 6px; margin: 0; padding: 0; border: 0; }
legend { padding: 0 0 5px; font-size: .9rem; font-weight: 700; }
.pair { display: grid; grid-template-columns: 1fr 1.4fr; align-items: center; gap: 10px; overflow-wrap: anywhere; }
.problem { color: var(--warning); }
.notice { margin: 0; }
</style>
