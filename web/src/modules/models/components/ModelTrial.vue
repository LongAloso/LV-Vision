<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import type { ModelVersion, Trial } from '../domain/models';

const props = defineProps<{ model: ModelVersion }>();
const emit = defineEmits<{ close: [] }>();
const LOWEST = 0.1;
const picture = ref(''); const trial = ref<Trial | null>(null); const error = ref(''); const busy = ref(false);
const sure = ref(50);
/** Asked for once with a low limit, so moving the slider needs no new answer. */
const shown = computed(() => trial.value?.boxes.filter(item => item.confidence * 100 >= sure.value) ?? []);
const line = computed(() => trial.value ? Math.max(trial.value.width, trial.value.height) / 250 : 1);
let latest = 0;

async function choose(event: Event) {
  const input = event.target as HTMLInputElement; const file = input.files?.[0];
  if (!file) return;
  const mine = ++latest;
  URL.revokeObjectURL(picture.value);
  picture.value = URL.createObjectURL(file); trial.value = null; error.value = ''; busy.value = true;
  const form = new FormData();
  form.append('file', file); form.append('confidence', String(LOWEST));
  try {
    const { data } = await http.post<Trial>(`/modelservice/models/${props.model.id}/try`, form, { timeout: 90000 });
    if (mine === latest) trial.value = data;
  } catch (cause) { if (mine === latest) error.value = errorText(cause); }
  finally { if (mine === latest) busy.value = false; }
}
onUnmounted(() => { latest++; URL.revokeObjectURL(picture.value); });
</script>

<template>
  <ModalDialog :title="`Thử ${model.purposeName}, bản ${model.version}`" wide @close="emit('close')">
    <div class="trial">
      <label class="field">Chọn ảnh<input class="input" type="file" accept="image/jpeg,image/png,image/webp" @change="choose" /><span class="hint">Ảnh chỉ dùng để thử, không được lưu lại. Mỗi ảnh tối đa 15 MB.</span></label>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
      <template v-if="picture && !error">
        <div class="stage">
          <img :src="picture" alt="Ảnh đang thử" />
          <svg v-if="trial" :viewBox="`0 0 ${trial.width} ${trial.height}`" aria-hidden="true">
            <g v-for="(item, index) in shown" :key="index"><rect :x="item.box[0]" :y="item.box[1]" :width="item.box[2] - item.box[0]" :height="item.box[3] - item.box[1]" :stroke-width="line" />
              <text :x="item.box[0]" :y="Math.max(item.box[1] - line * 2, line * 9)" :font-size="line * 9" :stroke-width="line * 1.6">{{ item.name }} {{ Math.round(item.confidence * 100) }}%</text></g>
          </svg>
        </div>
        <label class="field">Chỉ hiện khung chắc từ {{ sure }}%<input v-model.number="sure" type="range" :min="LOWEST * 100" max="95" step="5" /></label>
        <p v-if="busy" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang nhận diện…</p>
        <p v-else-if="trial" role="status"><strong>{{ shown.length ? `Tìm thấy ${shown.length}: ${shown.map(item => `${item.name} ${Math.round(item.confidence * 100)}%`).join(', ')}.` : 'Không tìm thấy gì ở mức này.' }}</strong> <span class="muted">Mất {{ trial.ms.toLocaleString('vi-VN') }} ms.</span></p>
      </template>
    </div>
    <template #footer><button type="button" class="btn" @click="emit('close')">Đóng</button></template>
  </ModalDialog>
</template>

<style scoped>
.trial { display: grid; gap: 12px; }
.stage { position: relative; justify-self: center; max-width: 100%; }
.stage img { display: block; max-width: 100%; max-height: 52dvh; }
.stage svg { position: absolute; inset: 0; width: 100%; height: 100%; }
rect { fill: none; stroke: #2ee58f; }
text { fill: #2ee58f; stroke: #0b1311; paint-order: stroke; font-weight: 700; }
.notice { margin: 0; }
</style>
