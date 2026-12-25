<script setup lang="ts">
/** Brings in a dataset that already has labels. The zip is taken apart here in the browser and sent in groups. */
import { computed, onUnmounted, ref, shallowRef } from 'vue';
import { errorText, http } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import { matching, reasons } from '../domain/datasets';
import { boxCount, envelope, groups, importProblems, openPackage, type Package } from '../domain/zip';

const props = defineProps<{ datasetId: string; classes: string[] }>();
const emit = defineEmits<{ close: [added: number] }>();
const AT_ONCE = 2;
interface Answer { added: number; same: number; unsure: number; otherPart: number; refused: { number: number; reason: string }[] }
const file = shallowRef<File | null>(null); const found = shallowRef<Package | null>(null); const chosen = ref<string[]>([]);
const state = ref<'choosing' | 'reading' | 'sending' | 'finished'>('choosing'); const error = ref('');
const done = ref(0); const total = ref(0); const sums = ref({ added: 0, same: 0, unsure: 0, otherPart: 0 }); const failures = ref<{ name: string; reason: string }[]>([]);
let stopped = false;
const count = (part: string | null) => found.value!.shots.filter(shot => shot.part === part).length;
const facts = computed(() => !found.value ? '' : `${found.value.shots.length} ảnh: ${[[count('LEARN'), 'để học'], [count('CHECK'), 'để chỉnh'], [count('EXAM'), 'để thi'], [count(null), 'chưa chia phần']]
  .filter(([number]) => number).map(([number, text]) => `${number} ${text}`).join(', ')}.`);
const problems = computed(() => found.value ? importProblems(found.value, chosen.value, props.classes) : { stop: '', warn: '' });
const boxes = computed(() => found.value?.classes.map((_, kind) => boxCount(found.value!, kind)) ?? []);
const unlabelled = computed(() => found.value?.shots.filter(shot => !shot.labels).length ?? 0);
const summary = computed(() => [`Đã thêm ${sums.value.added} ảnh.`, sums.value.same && `Bỏ qua ${sums.value.same} ảnh đã có trong bộ.`,
  sums.value.unsure && `${sums.value.unsure} ảnh có nhãn không đọc được, nằm ở mục Không chắc để bạn xem lại.`,
  sums.value.otherPart && `${sums.value.otherPart} ảnh giữ theo phần mà nguồn của nó đã thuộc về từ trước.`].filter(Boolean).join(' '));

async function choose(event: Event) {
  const next = (event.target as HTMLInputElement).files?.[0]; error.value = ''; found.value = null;
  if (!next) return;
  file.value = next; state.value = 'reading'; done.value = 0; total.value = 1;
  try {
    const opened = await openPackage(next, (now, all) => { done.value = now; total.value = all; });
    // For each class of ours the class of theirs, turned around: here every class of theirs needs an answer.
    const pairs = matching(props.classes, opened.classes);
    chosen.value = opened.classes.map(name => { const kind = pairs.indexOf(name); return kind < 0 ? '' : String(kind); });
    found.value = opened;
  } catch (cause) { error.value = cause instanceof Error ? cause.message : errorText(cause); }
  state.value = 'choosing';
}
async function start() {
  state.value = 'sending'; stopped = false; done.value = 0; total.value = found.value!.shots.length;
  const kinds = chosen.value.map(value => value === '' ? null : Number(value)); const waiting = groups(found.value!.shots);
  const work = async () => {
    for (let group = waiting.shift(); group && !stopped; group = waiting.shift()) {
      try {
        const { content, unreadable } = await envelope(file.value!, group, kinds);
        const sent = group.filter(shot => !unreadable.includes(shot.entry.name));
        failures.value.push(...unreadable.map(name => ({ name, reason: 'Ảnh trong file zip bị hỏng hoặc nặng hơn 15 MB.' })));
        if (sent.length) {
          const form = new FormData(); form.append('file', content, 'group');
          const { data } = await http.post<Answer>(`/modelservice/datasets/${props.datasetId}/import`, form, { timeout: 115000 });
          for (const key of ['added', 'same', 'unsure', 'otherPart'] as const) sums.value[key] += data[key];
          failures.value.push(...data.refused.map(({ number, reason }) => ({ name: sent[number].entry.name, reason })));
        }
        done.value += group.length;
      } catch (cause) { error.value = `${errorText(cause)} Bạn có thể chọn lại file này để nhập tiếp, ảnh đã có sẽ được bỏ qua.`; stopped = true; }
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, work));
  state.value = 'finished';
}
const close = () => { if (state.value !== 'sending') emit('close', sums.value.added); };
onUnmounted(() => { stopped = true; });
</script>

<template>
  <ModalDialog title="Nhập bộ ảnh có nhãn sẵn" @close="close">
    <form v-if="state === 'choosing' || state === 'reading'" id="import-zip" @submit.prevent="start">
      <label class="field">Chọn file zip<input class="input" type="file" accept=".zip,application/zip" required :disabled="state === 'reading'" @change="choose" /><span class="hint">Bộ ảnh theo kiểu YOLO, hoặc file bạn đã bấm Tải về ở đây. File được mở ngay trên máy này, nên nặng vài GB cũng được.</span></label>
      <p v-if="state === 'reading'" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang đọc nhãn {{ Math.floor(100 * done / total) }}%…</p>
      <template v-if="found">
        <p><strong>{{ facts }}</strong> Cách chia này được giữ nguyên.</p>
        <p v-if="found.about.license || found.about.origin" class="muted small">Nguồn ghi trong file: {{ [found.about.origin, found.about.license].filter(Boolean).join(', giấy phép: ') }}.</p>
        <fieldset v-if="found.classes.length"><legend>Loại trong file là loại nào của bộ này</legend>
          <label v-for="(name, index) in found.classes" :key="index" class="pair"><span>{{ name }} <span class="muted small">{{ boxes[index] }} khung</span></span><select v-model="chosen[index]" class="input"><option value="">Bỏ khung loại này</option><option v-for="(ours, kind) in classes" :key="kind" :value="String(kind)">{{ ours }}</option></select></label></fieldset>
        <p class="muted small">Ảnh có nhãn được tính là đã duyệt.<template v-if="unlabelled"> {{ unlabelled }} ảnh chưa có nhãn sẽ nằm ở mục Chưa duyệt.</template></p>
        <p v-if="problems.stop || problems.warn" class="warn small" role="status"><i class="pi pi-exclamation-triangle" aria-hidden="true" /> {{ problems.stop || problems.warn }}</p>
        <p v-if="found.badLines" class="warn small"><i class="pi pi-exclamation-triangle" aria-hidden="true" /> {{ found.badLines }} dòng nhãn không đọc được. Các ảnh đó sẽ nằm ở mục Không chắc để bạn xem lại.</p>
      </template>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <div v-else class="progress" role="status">
      <strong>{{ state === 'sending' ? `Đang nhập ${done}/${total} ảnh…` : stopped ? `Đã dừng ở ${done}/${total} ảnh.` : 'Xong.' }}</strong>
      <progress :value="done" :max="total" />
      <p>{{ summary }}</p>
      <p v-if="state === 'sending'" class="muted small">Giữ trang này mở cho tới khi xong.</p>
      <div v-if="error" class="notice critical"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
      <div v-if="failures.length" class="notice warning"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><div><p v-for="line in reasons(failures)" :key="line">{{ line }}</p></div></div>
    </div>
    <template #footer>
      <template v-if="state === 'choosing' || state === 'reading'"><button type="button" class="btn" @click="close">Hủy</button><button class="btn primary" form="import-zip" :disabled="!found || !!problems.stop || state === 'reading'">Nhập {{ found?.shots.length ?? '' }} ảnh</button></template>
      <button v-else-if="state === 'sending'" type="button" class="btn" @click="stopped = true">Dừng</button>
      <button v-else type="button" class="btn primary" @click="close">Đóng</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
form, .progress { display: grid; gap: 12px; }
form p { margin: 0; }
fieldset { display: grid; gap: 6px; margin: 0; padding: 0; border: 0; }
legend { padding: 0 0 5px; font-size: .9rem; font-weight: 700; }
.pair { display: grid; grid-template-columns: 1fr 1.4fr; align-items: center; gap: 10px; overflow-wrap: anywhere; }
.warn { color: var(--warning); }
.notice { margin: 0; overflow-wrap: anywhere; }
progress { width: 100%; accent-color: var(--brand); }
</style>
