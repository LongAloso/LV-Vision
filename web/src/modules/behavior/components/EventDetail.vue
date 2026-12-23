<script setup lang="ts">
import { computed, onUnmounted, reactive, ref, watch } from 'vue';
import { errorText, evidenceUrl, http } from '../../../core/api/http';
import type { Alert } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast } from '../../../core/feedback';
import { behaviorText } from '../../../core/behaviors';
import { alertStatusLabel, formatDateTime, formatDuration, severityLabel } from '../../../core/labels';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import { isOpen, metricRow } from '../domain/alerts';

const props = defineProps<{ alertId: string; refreshTick: number }>();
const emit = defineEmits<{ close: []; changed: [] }>();
const alert = ref<Alert | null>(null);
const loadError = ref(''); const error = ref(''); const busy = ref(false);
const media = reactive({ snapshot: '', clip: '', snapshotError: '', clipError: '' });
const view = ref<'clip' | 'snapshot'>('snapshot');
const assignee = ref(''); const reason = ref('');
const note = reactive({ description: '', person: '', result: '' });
const quickReasons = computed(() => ['Đã nhắc nhở', 'Đã di chuyển người', behaviorText(alert.value?.behaviorCode || '').allowed]);
const manage = computed(() => can('Alert.Manage'));
const repeat = computed(() => Number(alert.value?.metrics?.repeat || 0));
const technical = computed(() => !alert.value ? [] : [
  { name: 'Mã cảnh báo', value: alert.value.id },
  { name: 'Hành vi', value: `${alert.value.behaviorCode} ${alert.value.behaviorVersion}` },
  { name: 'Tư thế', value: alert.value.posture },
  { name: 'Khung người (x, y, rộng, cao)', value: alert.value.bbox.join(', ') },
  ...Object.entries(alert.value.metrics || {}).map(([key, value]) => metricRow(key, value)),
]);
let loadedSnapshot = ''; let loadedClip = '';

function clearMedia() {
  if (media.snapshot) URL.revokeObjectURL(media.snapshot);
  if (media.clip) URL.revokeObjectURL(media.clip);
  Object.assign(media, { snapshot: '', clip: '', snapshotError: '', clipError: '' });
  loadedSnapshot = loadedClip = '';
}
async function loadMedia(data: Alert) {
  const wanted = data.id;
  const fetchInto = async (path: string, key: 'snapshot' | 'clip') => {
    try {
      const url = await evidenceUrl(path);
      if (props.alertId !== wanted) { URL.revokeObjectURL(url); return; }
      if (media[key]) URL.revokeObjectURL(media[key]);
      media[key] = url; media[`${key}Error`] = '';
    } catch (cause) { if (props.alertId === wanted) media[`${key}Error`] = errorText(cause); }
  };
  const jobs = [];
  if (data.snapshotUrl && data.snapshotUrl !== loadedSnapshot) { loadedSnapshot = data.snapshotUrl; jobs.push(fetchInto(data.snapshotUrl, 'snapshot')); }
  if (data.clipUrl && data.clipUrl !== loadedClip) { loadedClip = data.clipUrl; jobs.push(fetchInto(data.clipUrl, 'clip')); }
  await Promise.all(jobs);
}
async function load() {
  const wanted = props.alertId;
  try {
    const { data } = await http.get<Alert>(`/alertservice/alerts/${wanted}`);
    if (props.alertId !== wanted) return;
    // Live updates refresh the alert, but never what someone is typing.
    if (alert.value?.id !== data.id) { assignee.value = data.assignee || ''; reason.value = ''; view.value = data.clipUrl ? 'clip' : 'snapshot'; }
    alert.value = data; loadError.value = '';
    loadMedia(data);
  } catch (cause) { if (props.alertId === wanted) loadError.value = errorText(cause); }
}
async function run(request: () => Promise<unknown>, done: string) {
  busy.value = true; error.value = '';
  try { await request(); await load(); emit('changed'); toast(done); return true; }
  catch (cause) { error.value = errorText(cause); return false; }
  finally { busy.value = false; }
}
const url = (action: string) => `/alertservice/alerts/${props.alertId}/${action}`;
const acknowledge = () => run(() => http.put(url('acknowledge')), 'Đã nhận cảnh báo.');
const assign = () => run(() => http.put(url('assign'), { assignee: assignee.value.trim() }), `Đã giao cho ${assignee.value.trim()}.`);
const close = () => run(() => http.put(url('close'), { reason: reason.value.trim() }), 'Đã đóng cảnh báo.');
async function markFalse() {
  if (await confirmDanger({ title: 'Đánh dấu báo nhầm?', action: 'Đánh dấu báo nhầm', body: 'Cảnh báo sẽ được đóng và tính là phát hiện sai trong báo cáo. Không mở lại được.' }))
    await run(() => http.put(url('mark-false')), 'Đã đánh dấu báo nhầm.');
}
async function addNote() {
  if (await run(() => http.post(url('remediation'), { ...note }), 'Đã ghi việc khắc phục.')) Object.assign(note, { description: '', person: '', result: '' });
}
watch(() => props.alertId, () => { alert.value = null; loadError.value = ''; error.value = ''; Object.assign(note, { description: '', person: '', result: '' }); clearMedia(); load(); }, { immediate: true });
watch(() => props.refreshTick, load);
onUnmounted(clearMedia);
</script>

<template>
  <section class="card detail" aria-label="Chi tiết cảnh báo">
    <header>
      <button type="button" class="icon-btn back" aria-label="Quay lại danh sách" @click="emit('close')"><i class="pi pi-arrow-left" /></button>
      <div v-if="alert"><h2>{{ alert.behaviorName }}</h2><p>{{ alert.cameraName }}{{ alert.placeName ? `, ${alert.placeName}` : '' }}, {{ alert.zoneId }}</p><p class="num">{{ formatDateTime(alert.detectedAt) }}</p></div>
      <div v-if="alert" class="pills"><StatusPill v-bind="severityLabel(alert.severity)" /><StatusPill v-bind="alertStatusLabel(alert.status)" /></div>
    </header>
    <StateBlock v-if="!alert" :kind="loadError ? 'error' : 'loading'" :text="loadError" @retry="load" />
    <template v-else>
      <div class="media">
        <div class="media-bar">
          <div class="segmented"><button type="button" :aria-pressed="view === 'clip'" @click="view = 'clip'">Clip</button><button type="button" :aria-pressed="view === 'snapshot'" @click="view = 'snapshot'">Ảnh có khung người</button></div>
          <a v-if="view === 'snapshot' && media.snapshot" class="link" :href="media.snapshot" target="_blank" rel="noopener">Mở ảnh lớn</a>
          <a v-if="view === 'clip' && media.clip" class="link" :href="media.clip" :download="`${alert.id}.mp4`">Tải clip</a>
        </div>
        <div class="screen">
          <template v-if="view === 'snapshot'">
            <img v-if="media.snapshot" :src="media.snapshot" alt="Ảnh lúc phát hiện, người vi phạm được khoanh khung" />
            <p v-else-if="media.snapshotError">Không mở được ảnh. {{ media.snapshotError }}</p>
            <p v-else><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang tải ảnh…</p>
          </template>
          <template v-else>
            <video v-if="media.clip" :src="media.clip" :poster="media.snapshot" controls playsinline />
            <p v-else-if="media.clipError">Không mở được clip. {{ media.clipError }}</p>
            <p v-else-if="alert.clipStatus === 'PENDING'"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang cắt clip, sẽ tự hiện khi xong.</p>
            <p v-else-if="alert.clipUrl"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang tải clip…</p>
            <p v-else>Không có clip cho cảnh báo này vì lúc đó hệ thống không giữ được đoạn hình. Bạn vẫn xem được ảnh.</p>
          </template>
        </div>
      </div>

      <dl class="facts">
        <div v-if="typeof alert.metrics.dwellSec === 'number'"><dt>Đã {{ behaviorText(alert.behaviorCode).doing }} khi báo</dt><dd>{{ formatDuration(alert.metrics.dwellSec) }}</dd></div>
        <div v-if="'repeat' in alert.metrics"><dt>Lần báo</dt><dd>{{ repeat ? `Nhắc lại lần ${repeat}` : 'Lần đầu' }}</dd></div>
        <div><dt>Độ chắc chắn</dt><dd>{{ Math.round(alert.confidence * 100) }}%</dd></div>
        <div><dt>Người phụ trách</dt><dd>{{ alert.assignee || 'Chưa giao' }}</dd></div>
      </dl>

      <div v-if="error" class="notice critical inset" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }}</div></div>

      <section v-if="isOpen(alert) && manage" class="block">
        <h3>Xử lý</h3>
        <div class="row"><button v-if="alert.status === 'NEW'" type="button" class="btn primary" :disabled="busy" @click="acknowledge"><i class="pi pi-check" />Tôi đã xem</button><button type="button" class="btn" :disabled="busy" @click="markFalse">Báo nhầm</button></div>
        <form class="row grow" @submit.prevent="assign"><label class="field">Giao cho<input v-model="assignee" class="input" maxlength="160" placeholder="Tên người phụ trách" required /></label><button class="btn" :disabled="busy || !assignee.trim()">Giao việc</button></form>
        <form class="close-form" @submit.prevent="close">
          <label class="field" for="close-reason">Kết luận để đóng cảnh báo</label>
          <div class="chips"><button v-for="item in quickReasons" :key="item" type="button" class="btn small" @click="reason = item">{{ item }}</button></div>
          <textarea id="close-reason" v-model="reason" class="input" rows="2" maxlength="1000" placeholder="Đã xử lý thế nào?" required />
          <button class="btn" :disabled="busy || !reason.trim()">Đóng cảnh báo</button>
        </form>
      </section>
      <section v-else class="block"><h3>Xử lý</h3><p v-if="isOpen(alert)" class="muted">Bạn chỉ có quyền xem cảnh báo.</p><p v-else><strong>{{ alertStatusLabel(alert.status).text }}.</strong> {{ alert.reason }}</p></section>

      <section class="block">
        <h3>Việc khắc phục</h3>
        <ul v-if="alert.remediations?.length"><li v-for="item in alert.remediations" :key="item.id"><strong>{{ item.description }}</strong><span class="muted small">{{ item.person }}, {{ formatDateTime(item.createdAt) }}</span><span>{{ item.result }}</span></li></ul>
        <p v-else class="muted">Chưa ghi việc nào.</p>
        <details v-if="manage"><summary class="link">Ghi việc đã làm</summary>
          <form class="note" @submit.prevent="addNote">
            <label class="field wide">Đã làm gì<input v-model="note.description" class="input" maxlength="2000" placeholder="Ví dụ: Đặt biển cấm ngồi ở lối đi" required /></label>
            <label class="field">Người làm<input v-model="note.person" class="input" maxlength="160" required /></label>
            <label class="field">Kết quả<input v-model="note.result" class="input" maxlength="500" placeholder="Ví dụ: Lối đi đã trống" required /></label>
            <button class="btn" :disabled="busy">Lưu việc khắc phục</button>
          </form></details>
      </section>

      <details class="block tech"><summary>Thông số kỹ thuật</summary><dl><div v-for="item in technical" :key="item.name"><dt>{{ item.name }}</dt><dd class="num">{{ item.value }}</dd></div></dl></details>
    </template>
  </section>
</template>

<style scoped>
header { display: flex; align-items: flex-start; gap: 6px 10px; flex-wrap: wrap; padding: 12px 14px; }
header > div:not(.pills) { flex: 1; min-width: 200px; }
header h2 { font-size: 1.25rem; }
header p { color: var(--slate); font-size: .92rem; }
.pills { display: flex; gap: 6px; }
.back { display: none; margin-left: -8px; }
.media { padding: 0 14px; }
.media-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.screen { display: grid; place-items: center; aspect-ratio: 16 / 9; overflow: hidden; border-radius: var(--radius-sm); background: var(--wall); color: var(--wall-ink); }
.screen img, .screen video { display: block; width: 100%; height: 100%; min-height: 0; object-fit: contain; }
.screen p { padding: 24px; text-align: center; max-width: 46ch; }
dl { margin: 0; }
dt { color: var(--slate); font-size: .86rem; }
dd { margin: 0; font-weight: 700; overflow-wrap: anywhere; }
.facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 12px 10px; padding: 12px 14px; }
.inset { margin: 0 8px 8px; }
.block { padding: 12px 14px; border-top: 1px solid var(--line); display: grid; gap: 10px; }
.block h3 { font-size: 1.02rem; }
.row { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 8px; }
.grow .field { flex: 1 1 200px; }
.close-form { display: grid; gap: 8px; justify-items: start; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
li { display: grid; padding: 10px 10px; border-radius: var(--radius-sm); background: var(--surface-2); }
summary { cursor: pointer; width: fit-content; }
.note { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 10px; }
.note .wide { grid-column: 1 / -1; } .note .btn { justify-self: start; }
.tech { display: block; } .tech summary { font-weight: 700; font-size: .93rem; }
.tech dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px 10px; margin-top: 8px; }
.tech dd { font-weight: 600; font-size: .92rem; }
@media (max-width: 1100px) { .back { display: inline-grid; } }
@media (max-width: 560px) { .note { grid-template-columns: 1fr; } header, .facts, .block { padding-left: 12px; padding-right: 12px; } .media { padding: 0; } .media-bar { padding: 0 12px; } .screen { border-radius: 0; } }
</style>
