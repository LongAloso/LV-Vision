<script setup lang="ts">
/** Sends pictures one by one: files as they are, or pictures taken out of a video here in the browser. */
import { computed, onUnmounted, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import { MOST_SHOTS, reasons, shotTimes } from '../domain/datasets';
import { openVideo, type OpenVideo } from '../domain/video';

const props = defineProps<{ datasetId: string; kind: 'pictures' | 'video'; sourceNames: string[] }>();
const emit = defineEmits<{ close: [added: number] }>();
const MOST_BYTES = 15 * 1024 ** 2; const AT_ONCE = 2;
const files = ref<File[]>([]); const video = ref<OpenVideo | null>(null); const every = ref(2); const source = ref('');
const state = ref<'choosing' | 'sending' | 'finished'>('choosing'); const error = ref(''); const reading = ref(false);
const done = ref(0); const total = ref(0); const added = ref(0); const same = ref(0); const failures = ref<{ name: string; reason: string }[]>([]);
let stopped = false;
const times = computed(() => video.value ? shotTimes(video.value.duration, every.value) : []);
const summary = computed(() => [`Đã thêm ${added.value} ảnh.`, same.value && `Bỏ qua ${same.value} ảnh đã có trong bộ.`,
  failures.value.length && `${failures.value.length} ảnh không thêm được.`].filter(Boolean).join(' '));
const ready = computed(() => !!source.value.trim() && (props.kind === 'video' ? times.value.length > 0 : files.value.length > 0));

async function choose(event: Event) {
  const chosen = [...(event.target as HTMLInputElement).files ?? []];
  error.value = '';
  if (props.kind === 'pictures') { files.value = chosen; return; }
  video.value?.close(); video.value = null;
  if (!chosen[0]) return;
  reading.value = true;
  try {
    video.value = await openVideo(chosen[0]);
    if (!source.value.trim()) source.value = chosen[0].name.replace(/\.[^.]+$/, '').slice(0, 120);
  } catch (cause) { error.value = errorText(cause); }
  finally { reading.value = false; }
}
async function send(name: string, content: Blob) {
  if (content.size > MOST_BYTES) { failures.value.push({ name, reason: 'Ảnh nặng hơn 15 MB.' }); return; }
  const form = new FormData();
  form.append('file', content, 'picture'); form.append('source', source.value.trim());
  try {
    const { data } = await http.post<{ duplicate: boolean }>(`/modelservice/datasets/${props.datasetId}/pictures`, form, { timeout: 90000 });
    if (data.duplicate) same.value++; else added.value++;
  } catch (cause) { failures.value.push({ name, reason: errorText(cause) }); }
}
async function start() {
  state.value = 'sending'; stopped = false;
  total.value = props.kind === 'video' ? times.value.length : files.value.length;
  try {
    if (props.kind === 'video') {
      const underway = new Set<Promise<unknown>>();
      for (const time of times.value) {
        if (stopped) break;
        const shot = await video.value!.shot(time);
        while (underway.size >= AT_ONCE) await Promise.race(underway);
        const sending = send(`Giây ${Math.round(time * 10) / 10}`, shot).then(() => { done.value++; underway.delete(sending); });
        underway.add(sending);
      }
      await Promise.all(underway);
    } else {
      const waiting = [...files.value];
      const work = async () => { for (let file = waiting.shift(); file && !stopped; file = waiting.shift()) { await send(file.name, file); done.value++; } };
      await Promise.all(Array.from({ length: AT_ONCE }, work));
    }
  } catch (cause) { error.value = errorText(cause); }
  state.value = 'finished';
}
const close = () => { if (state.value !== 'sending') emit('close', added.value); };
onUnmounted(() => { stopped = true; video.value?.close(); });
</script>

<template>
  <ModalDialog :title="kind === 'video' ? 'Thêm ảnh từ video' : 'Thêm ảnh'" @close="close">
    <form v-if="state === 'choosing'" id="add-pictures" @submit.prevent="start">
      <label v-if="kind === 'pictures'" class="field">Chọn ảnh<input class="input" type="file" accept="image/jpeg,image/png,image/webp" multiple required @change="choose" /><span class="hint">JPG, PNG hoặc WebP, chọn nhiều ảnh cùng lúc được. Mỗi ảnh tối đa 15 MB.</span></label>
      <template v-else>
        <label class="field">Chọn video<input class="input" type="file" accept="video/*" required @change="choose" /><span class="hint">Video được đọc ngay trên máy này, chỉ các ảnh lấy ra được gửi đi.</span></label>
        <p v-if="reading" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang mở video…</p>
        <label class="field">Cứ mấy giây lấy một ảnh<input v-model.number="every" class="input" type="number" min="0.2" max="600" step="0.1" required /><span class="hint" role="status">{{ video ? `Sẽ lấy ${times.length} ảnh${times.length === MOST_SHOTS ? ', mức nhiều nhất cho một lần' : ''}.` : 'Cảnh ít thay đổi thì để thưa, ảnh giống nhau không giúp AI học thêm.' }}</span></label>
      </template>
      <label class="field">{{ kind === 'video' ? 'Tên video' : 'Chụp ở đâu, ngày nào' }}<input v-model="source" class="input" list="picture-sources" maxlength="120" required :placeholder="kind === 'video' ? '' : 'Ví dụ: Phòng khách 24/12'" /><span class="hint">Ảnh cùng một tên được coi là giống nhau, nên khi chia phần học và phần thi sẽ luôn ở cùng một bên. Mỗi nơi, mỗi ngày nên là một tên riêng.</span></label>
      <datalist id="picture-sources"><option v-for="name in sourceNames" :key="name" :value="name" /></datalist>
      <p class="muted small">Vị trí chụp và thông tin máy ảnh trong file được xóa. Ảnh lớn được thu về cạnh dài 1920 điểm.</p>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
    </form>
    <div v-else class="progress" role="status">
      <strong>{{ state === 'sending' ? `Đang thêm ${done}/${total} ảnh…` : stopped ? `Đã dừng ở ${done}/${total} ảnh.` : 'Xong.' }}</strong>
      <progress :value="done" :max="total" />
      <p>{{ summary }}</p>
      <p v-if="state === 'sending'" class="muted small">Giữ trang này mở cho tới khi xong.</p>
      <div v-if="error" class="notice critical"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ error }}</div></div>
      <div v-if="failures.length" class="notice warning"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><div><p v-for="line in reasons(failures)" :key="line">{{ line }}</p></div></div>
    </div>
    <template #footer>
      <template v-if="state === 'choosing'"><button type="button" class="btn" @click="close">Hủy</button><button class="btn primary" form="add-pictures" :disabled="!ready || reading">Thêm {{ kind === 'video' ? times.length || '' : files.length || '' }} ảnh</button></template>
      <button v-else-if="state === 'sending'" type="button" class="btn" @click="stopped = true">Dừng</button>
      <button v-else type="button" class="btn primary" @click="close">Đóng</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
form, .progress { display: grid; gap: 12px; }
.notice { margin: 0; overflow-wrap: anywhere; }
progress { width: 100%; accent-color: var(--brand); }
</style>
