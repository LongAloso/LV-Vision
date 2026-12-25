<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { formatDateTime } from '../../../core/labels';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import NewTraining from '../components/NewTraining.vue';
import RoundScores from '../components/RoundScores.vue';
import TrainingResult from '../components/TrainingResult.vue';
import { donePercent, durationText, isOpen, secondsOfRound, stateOf, type Training, type TrainingList } from '../domain/trainings';

const POLL = 4000;
const TURN_ON = 'docker compose -f docker-compose.dev.yml --profile train up -d --no-deps training-worker';
const route = useRoute(); const router = useRouter();
const data = ref<TrainingList | null>(null); const error = ref(''); const busy = ref(false); const adding = ref(false);
const current = computed(() => data.value?.items.find(isOpen)); const past = computed(() => data.value?.items.filter(item => !isOpen(item)) ?? []);
/** Another may start while the last one is still being examined. */
const learning = computed(() => data.value?.items.some(item => isOpen(item) && item.state !== 'EXAMINING'));
const ready = computed(() => !!data.value?.worker.on && !!data.value.worker.card);
const query = computed(() => ({ datasetId: route.query.dataset as string | undefined, releaseId: route.query.release as string | undefined }));
const facts = (item: Training) => `${item.dataset}, bản ${item.release}, ${item.pictures} ảnh, cách học ${item.size === 416 ? 'nhanh' : 'kỹ'}`;
let timer = 0; let left = false;

async function load() {
  window.clearTimeout(timer);
  const before = current.value;
  try { data.value = (await http.get<TrainingList>('/modelservice/trainings')).data; error.value = ''; }
  catch (cause) { if (!data.value) error.value = errorText(cause); }
  const now = before && data.value?.items.find(item => item.id === before.id);
  if (now?.state === 'DONE') toast(`Đã huấn luyện xong ${now.purpose}.`);
  if (!left) timer = window.setTimeout(load, POLL);
}
async function steer(item: Training, action: 'pause' | 'resume' | 'stop') {
  if (action === 'stop' && item.state !== 'EXAMINING' && !await confirmDanger({ title: 'Dừng hẳn lần huấn luyện này?',
    body: 'Những gì đã học bị bỏ, không học tiếp được. Muốn học tiếp về sau thì hãy bấm Tạm dừng.', action: 'Dừng hẳn' })) return;
  busy.value = true;
  try { await http.post(`/modelservice/trainings/${item.id}/${action}`); } catch (cause) { toastError(cause); }
  await load(); busy.value = false;
}
function pausingText(item: Training) {
  const seconds = secondsOfRound(item);
  return `Sẽ tạm dừng khi hết vòng này${seconds === null ? '' : `, còn khoảng ${durationText(seconds)}`}. Hãy đợi tới lúc đó rồi mới tắt máy.`;
}
function closed(started: boolean) {
  adding.value = false;
  if (Object.keys(route.query).length) router.replace('/trainings');
  if (started) { toast('Đã nhận lệnh huấn luyện.'); load(); }
}
onMounted(async () => { await load(); if (query.value.datasetId && can('Model.Manage') && !learning.value) adding.value = true; });
onUnmounted(() => { left = true; window.clearTimeout(timer); });
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-graduation-cap" aria-hidden="true" />Huấn luyện model</h1><p>Dạy model bằng bộ ảnh của bạn. Học xong, model được chấm điểm và chờ bạn duyệt.</p></div>
    <div v-if="data && can('Model.Manage')" class="page-actions"><button type="button" class="btn primary" :disabled="learning" :title="learning ? 'Mỗi lúc chỉ huấn luyện một model' : ''" @click="adding = true"><i class="pi pi-plus" aria-hidden="true" />Huấn luyện mới</button></div></section>
  <div v-if="!data" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load" /></div>
  <template v-else>
    <div v-if="data.worker.on && !data.worker.card" class="notice warning"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><div>Máy huấn luyện đang bật nhưng không thấy card đồ họa NVIDIA, nên chưa học được.</div></div>
    <div v-else-if="!data.worker.on" class="notice"><i class="pi pi-power-off" aria-hidden="true" /><div>Máy huấn luyện đang tắt. Camera và cảnh báo không cần đến nó. Chỉ nên bật trên máy có card đồ họa NVIDIA và còn trống ít nhất 6 GB bộ nhớ: máy yếu học rất chậm và làm chậm cả camera. Để bật, chạy lệnh này trong thư mục dự án:<br /><code>{{ TURN_ON }}</code></div></div>

    <section v-if="current" class="card">
      <div class="card-head"><h2>{{ current.purpose }}</h2><StatusPill v-bind="stateOf(current, data.worker)" /></div>
      <div class="card-body">
        <p class="muted">{{ facts(current) }}. {{ current.createdBy }} bắt đầu lúc {{ formatDateTime(current.createdAt) }}.</p>
        <template v-if="current.state !== 'EXAMINING'">
          <div class="amount"><progress :value="donePercent(current)" max="100" :aria-label="`Đã học ${donePercent(current)}%`" /><strong class="num">{{ donePercent(current) }}%</strong></div>
          <p role="status">Xong {{ current.rounds.length }}/{{ current.roundsWanted }} vòng<template v-if="ready && current.secondsLeft && current.state === 'RUNNING'">, còn khoảng {{ durationText(current.secondsLeft) }}</template>.</p>
          <p v-if="current.pausing" class="warn">{{ pausingText(current) }}</p>
          <p v-else-if="current.state === 'PAUSED'">Đã lưu lại, có thể tắt máy. Bấm Học tiếp khi muốn học tiếp.</p>
          <p v-else-if="current.state === 'RUNNING' && !ready">Khi máy huấn luyện bật lại, việc học tự tiếp tục từ vòng đã lưu gần nhất.</p>
        </template>
        <p v-else role="status">Đã học xong. Model đang làm bài thi trên những ảnh nó chưa từng thấy.</p>
        <RoundScores v-if="current.rounds.length" :rounds="current.rounds" :wanted="current.roundsWanted" />
        <div v-if="can('Model.Manage')" class="page-actions">
          <button v-if="(current.state === 'RUNNING' || current.state === 'WAITING') && !current.pausing" type="button" class="btn" :disabled="busy" @click="steer(current, 'pause')"><i class="pi pi-pause" aria-hidden="true" />Tạm dừng</button>
          <button v-if="current.state === 'PAUSED' || current.pausing" type="button" class="btn primary" :disabled="busy" @click="steer(current, 'resume')"><i class="pi pi-play" aria-hidden="true" />{{ current.pausing ? 'Không tạm dừng nữa' : 'Học tiếp' }}</button>
          <button type="button" class="btn danger" :disabled="busy" @click="steer(current, 'stop')">{{ current.state === 'EXAMINING' ? 'Không chấm nữa' : 'Dừng hẳn' }}</button>
        </div>
      </div>
    </section>

    <section v-for="item in past" :key="item.id" class="card">
      <div class="card-head"><h2>{{ item.purpose }}</h2><StatusPill v-bind="stateOf(item, data.worker)" /></div>
      <div class="card-body">
        <p class="muted">{{ facts(item) }}. Học {{ item.rounds.length }}/{{ item.roundsWanted }} vòng, xong lúc {{ formatDateTime(item.finishedAt ?? item.createdAt) }}.</p>
        <p v-if="item.problem" :class="{ problem: item.state === 'FAILED' }">{{ item.problem }}</p>
        <TrainingResult :item="item" />
        <details v-if="item.rounds.length"><summary class="link">Điểm sau từng vòng</summary><RoundScores :rounds="item.rounds" :wanted="Math.max(item.rounds.length, 1)" /></details>
      </div>
    </section>
    <div v-if="!data.items.length" class="card"><StateBlock kind="empty" icon="pi-graduation-cap" title="Chưa huấn luyện lần nào" text="Cần một bộ ảnh đã duyệt và đã chốt bản." /></div>
  </template>
  <NewTraining v-if="adding && data" :list="data" v-bind="query" @close="closed(false)" @started="closed(true)" />
</template>

<style scoped>
.card { margin-bottom: 8px; }
.card-body { display: grid; gap: 12px; }
.card-body p { margin: 0; }
.amount { display: flex; align-items: center; gap: 12px; }
progress { flex: 1; min-width: 0; accent-color: var(--brand); }
code { overflow-wrap: anywhere; font-family: var(--mono); font-size: .86rem; user-select: all; }
.warn { color: var(--warning); } .problem { color: var(--critical); }
details > summary { cursor: pointer; width: fit-content; margin-bottom: 10px; }
</style>
