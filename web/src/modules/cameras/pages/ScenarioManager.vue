<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router';
import { errorText, evidenceUrl, http } from '../../../core/api/http';
import type { Behavior, DetectorCapability, Page, Scenario } from '../../../core/api/types';
import { can, canOpen } from '../../../core/auth/session';
import { behaviorText } from '../../../core/behaviors';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { onDuty, scheduleProblem, scheduleText, type Schedule } from '../../../core/schedule';
import { cameraProblem, cameras, cameraState, cameraStatus, fleetError, fleetLoaded, isRunning, loadFleet, scenarios, startCamera } from '../../../core/stores/fleet';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import ScheduleField from '../components/ScheduleField.vue';
import ZoneCanvas from '../components/ZoneCanvas.vue';
import { useCameraPower } from '../composables/useCameraPower';
import { usePreviews } from '../composables/usePreviews';
import { edgesCross, overlapShare, polygonArea, toPicture, type Point, type Size } from '../domain/geometry';

const route = useRoute(); const router = useRouter();
const manage = computed(() => can('Camera.Manage'));
const behaviors = ref<Behavior[]>([]); const detectors = ref<DetectorCapability[]>([]);
const catalog = ref<'loading' | 'ready' | 'error'>('loading'); const catalogError = ref('');
const now = ref(Date.now()); let clock = 0;
const busy = ref(false); const highlighted = ref('');
const { busyIds, start } = useCameraPower();

const camera = computed(() => cameras.value.find(item => item.id === route.query.cameraId) || cameras.value[0]);
const cameraId = computed(() => camera.value?.id || '');
const state = computed(() => cameraState(cameraId.value));
const zones = computed(() => scenarios.value.filter(item => item.cameraId === cameraId.value));
const zonesOf = (code: string) => zones.value.filter(item => item.behaviorCode === code);
const detectorFor = (code: string) => detectors.value.find(item => item.behaviorCode === code);
const drawnOn = (item: Scenario): Size | null => item.frameWidth && item.frameHeight ? { width: item.frameWidth, height: item.frameHeight } : null;
const drawn = (item: Scenario) => ({ id: item.id, name: item.zoneId, points: toPicture(item.zonePolygon as Point[], drawnOn(item), imageSize), enabled: item.enabled });
const outside = computed(() => imageSize.width
  ? zones.value.filter(item => drawn(item).points.some(([x, y]) => x > imageSize.width || y > imageSize.height)) : []);

// Picture: live while looking, frozen while drawing.
const imageSize = reactive({ width: 0, height: 0 });
const editor = ref<{ behavior: Behavior; scenario: Scenario | null } | null>(null);
const live = usePreviews(computed(() => !editor.value && state.value === 'live' ? [cameraId.value] : []), ref(1000), false);
const still = ref(''); const capturing = ref(false); const pictureNote = ref(''); const uploaded = ref(false);
const picture = computed(() => editor.value ? still.value : live[cameraId.value]);
function setStill(url: string) { if (still.value) URL.revokeObjectURL(still.value); still.value = url; }

const draft = reactive({ zoneId: '', seconds: 0, schedule: null as Schedule | null, points: [] as Point[] });
let original = '';
/** The picture the draft's points belong to; null until known for a zone from before sizes were kept. */
let draftOn: Size | null = null;
const dirty = computed(() => !!editor.value && JSON.stringify(draft) !== original);
const otherZones = computed(() => zones.value.filter(item => item.id !== editor.value?.scenario?.id));
/** Someone breaking the rule where two active zones meet raises one alert per zone. */
const clashes = computed(() => !editor.value ? [] : otherZones.value
  .filter(item => item.enabled && item.behaviorCode === editor.value!.behavior.code)
  .map(drawn).map(item => ({ ...item, share: overlapShare(draft.points, item.points) }))
  .filter(item => item.share > .005));
const problem = computed(() => {
  if (!draft.zoneId.trim()) return 'Hãy đặt tên vùng.';
  if (otherZones.value.some(item => item.behaviorCode === editor.value?.behavior.code && item.zoneId === draft.zoneId.trim())) return 'Tên này đã dùng cho một vùng khác.';
  if (!Number.isInteger(draft.seconds) || draft.seconds < 1 || draft.seconds > 600) return 'Số giây phải là số nguyên từ 1 đến 600.';
  if (scheduleProblem(draft.schedule)) return scheduleProblem(draft.schedule);
  if (!still.value) return 'Cần có hình camera trước khi vẽ.';
  if (draft.points.length < 3) return `Cần thêm ${3 - draft.points.length} điểm nữa.`;
  if (polygonArea(draft.points) < 1) return 'Các điểm đang nằm trên một đường thẳng.';
  if (draft.points.some(([x, y]) => x > imageSize.width || y > imageSize.height)) return 'Vùng vượt ra ngoài hình. Hãy vẽ lại.';
  return '';
});

async function loadCatalog() {
  catalog.value = 'loading';
  try {
    const [behaviorResult, detectorResult] = await Promise.all([
      http.get<Page<Behavior>>('/alertservice/behaviors?pageSize=100'),
      http.get<{ items: DetectorCapability[] }>('/cameraservice/scenarios/detectors'),
    ]);
    behaviors.value = behaviorResult.data.items; detectors.value = detectorResult.data.items; catalog.value = 'ready';
  } catch (cause) { catalogError.value = errorText(cause); catalog.value = 'error'; }
}
/** Starting a camera that already runs makes it take over the new zones without losing its picture. */
async function applyToWorker() {
  if (isRunning(cameraId.value)) await startCamera(cameraId.value);
  else await loadFleet();
}
const bodyOf = ({ id: _id, ...item }: Scenario, enabled = item.enabled) => ({
  cameraId: item.cameraId, behaviorCode: item.behaviorCode, behaviorVersion: item.behaviorVersion, zoneId: item.zoneId,
  zonePolygon: item.zonePolygon, frameWidth: item.frameWidth, frameHeight: item.frameHeight, zoneMode: item.zoneMode, dwellSeconds: item.dwellSeconds, schedule: item.schedule,
  detectorUrl: item.detectorUrl, enabled });

async function setEnabled(behavior: Behavior, items: Scenario[], enabled: boolean) {
  busy.value = true;
  try {
    if (enabled && !behavior.isActive) {
      if (!can('Behavior.Manage')) throw new Error('Hành vi này đã tắt trong danh mục. Nhờ người có quyền quản lý danh mục bật lại.');
      const { id, version: _version, isSystem: _system, ...body } = behavior;
      await http.put(`/alertservice/behaviors/${id}`, { ...body, isActive: true });
      await loadCatalog();
    }
    for (const item of items) if (item.enabled !== enabled) await http.put(`/cameraservice/scenarios/${item.id}`, bodyOf(item, enabled));
    await applyToWorker();
    toast(enabled ? 'Đã bật giám sát.' : 'Đã tắt giám sát.');
  } catch (cause) { toastError(cause); await loadFleet(); }
  finally { busy.value = false; }
}

async function capture() {
  const wanted = cameraId.value;
  capturing.value = true; pictureNote.value = '';
  try {
    for (let attempt = 0; attempt < 12; attempt++) {
      try {
        const url = await evidenceUrl(`/detect/sitting/streams/${wanted}/preview?overlay=false`);
        if (editor.value && cameraId.value === wanted) { setStill(url); uploaded.value = false; } else URL.revokeObjectURL(url);
        return;
      } catch { await new Promise(resolve => window.setTimeout(resolve, 750)); }
      if (!editor.value || cameraId.value !== wanted) return;
    }
    pictureNote.value = 'Camera chưa gửi hình. Kiểm tra kết nối camera rồi thử lại.';
  } finally { capturing.value = false; }
}
async function startAndCapture() { if (camera.value) { await start(camera.value); await capture(); } }
function upload(event: Event) {
  const input = event.target as HTMLInputElement;
  if (input.files?.[0]) { setStill(URL.createObjectURL(input.files[0])); uploaded.value = true; pictureNote.value = ''; }
  input.value = '';
}
function freeName(code: string) {
  const used = zonesOf(code).map(item => item.zoneId);
  let number = used.length + 1;
  while (used.includes(`Vùng ${number}`)) number++;
  return `Vùng ${number}`;
}
function openEditor(behavior: Behavior, scenario: Scenario | null = null) {
  editor.value = { behavior, scenario }; pictureNote.value = '';
  draft.zoneId = scenario?.zoneId || freeName(behavior.code);
  draft.seconds = scenario?.dwellSeconds ?? behaviorText(behavior.code).seconds;
  draft.schedule = scenario?.schedule ? { ...scenario.schedule, days: [...scenario.schedule.days] } : null;
  draft.points = (scenario?.zonePolygon || []).map(([x, y]) => [x, y] as Point);
  original = JSON.stringify(draft); draftOn = scenario && drawnOn(scenario);
  if (isRunning(cameraId.value)) capture();
}
function pictureLoaded(width: number, height: number) {
  Object.assign(imageSize, { width, height });
  if (!editor.value) return;
  const untouched = !dirty.value;
  draft.points = toPicture(draft.points, draftOn, imageSize); draftOn = { width, height };
  if (untouched) original = JSON.stringify(draft);
}
function closeEditor() { editor.value = null; uploaded.value = false; setStill(''); }
async function mayDiscard() {
  return !dirty.value || await confirmDanger({ title: 'Bỏ vùng đang vẽ?', body: 'Các thay đổi chưa lưu sẽ mất.', action: 'Bỏ thay đổi' });
}
async function cancel() { if (await mayDiscard()) closeEditor(); }
async function save() {
  if (!editor.value || problem.value) return;
  const { behavior, scenario } = editor.value;
  busy.value = true;
  try {
    const body = { cameraId: cameraId.value, behaviorCode: behavior.code, behaviorVersion: scenario?.behaviorVersion || behavior.version,
      zoneId: draft.zoneId.trim(), zonePolygon: draft.points, frameWidth: imageSize.width, frameHeight: imageSize.height, zoneMode: 'ANY', dwellSeconds: draft.seconds, schedule: draft.schedule, detectorUrl: detectorFor(behavior.code)!.detectorUrl,
      enabled: scenario?.enabled ?? true };
    if (scenario) await http.put(`/cameraservice/scenarios/${scenario.id}`, body); else await http.post('/cameraservice/scenarios', body);
    closeEditor();
    toast(`Đã lưu ${body.zoneId}.`);
    await applyToWorker();
  } catch (cause) { toastError(cause); await loadFleet(); }
  finally { busy.value = false; }
}
async function remove(item: Scenario) {
  if (!await confirmDanger({ title: `Xóa ${item.zoneId}?`, action: 'Xóa vùng', body: 'Hệ thống sẽ thôi theo dõi vùng này. Cảnh báo đã ghi vẫn được giữ.' })) return;
  busy.value = true;
  try { await http.delete(`/cameraservice/scenarios/${item.id}`); toast(`Đã xóa ${item.zoneId}.`); await applyToWorker(); }
  catch (cause) { toastError(cause); await loadFleet(); }
  finally { busy.value = false; }
}
async function chooseCamera(event: Event) {
  const select = event.target as HTMLSelectElement;
  if (await mayDiscard()) { closeEditor(); router.replace({ query: { cameraId: select.value } }); } else select.value = cameraId.value;
}
function warnUnload(event: BeforeUnloadEvent) { if (dirty.value) event.preventDefault(); }
watch(cameraId, () => { imageSize.width = imageSize.height = 0; closeEditor(); });
onBeforeRouteLeave(mayDiscard);
onMounted(() => { loadCatalog(); clock = window.setInterval(() => { now.value = Date.now(); }, 15000); window.addEventListener('beforeunload', warnUnload); });
onUnmounted(() => { window.clearInterval(clock); window.removeEventListener('beforeunload', warnUnload); closeEditor(); });
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-pencil" aria-hidden="true" />Vùng trên hình camera</h1><p>Vẽ lên hình camera nơi cần theo dõi. Hệ thống chỉ báo khi có người vi phạm bên trong vùng.</p></div>
    <label v-if="cameras.length" class="field camera-select">Camera<select class="input" :value="cameraId" @change="chooseCamera"><option v-for="item in cameras" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
  </section>

  <div v-if="!camera" class="card">
    <StateBlock v-if="!fleetLoaded" kind="loading" title="Đang tải camera…" />
    <StateBlock v-else-if="fleetError" kind="error" :text="fleetError" @retry="loadFleet" />
    <StateBlock v-else kind="empty" icon="pi-camera" title="Chưa có camera để vẽ vùng" text="Thêm camera trước, rồi quay lại đây."><RouterLink v-if="manage" class="btn primary" to="/camera-management?add=1">Thêm camera</RouterLink></StateBlock>
  </div>

  <div v-else class="layout">
    <section class="picture-card" aria-label="Hình camera">
      <ZoneCanvas v-if="picture" :image="picture" :zones="(editor ? otherZones : zones).map(drawn)" :draft="editor ? draft.points : null" :clashes="clashes" :highlighted="highlighted"
                  @update:draft="draft.points = $event" @size="pictureLoaded" />
      <div v-else class="no-picture finder">
        <template v-if="state === 'stopped'"><strong>Camera đang dừng</strong><p>Bật camera để lấy hình.</p>
          <button v-if="manage" type="button" class="btn primary" :disabled="busyIds.length > 0" @click="editor ? startAndCapture() : start(camera)"><i class="pi pi-play" />Bật camera</button></template>
        <template v-else-if="state === 'unreachable' || pictureNote"><strong>Chưa có hình từ camera</strong><p>{{ pictureNote || cameraProblem(cameraId).advice }}</p>
          <button v-if="editor && state === 'live'" type="button" class="btn" @click="capture">Lấy hình lại</button>
          <RouterLink v-else-if="manage" class="btn" :to="{ path: '/camera-management', query: { edit: cameraId } }">Kiểm tra kết nối</RouterLink></template>
        <template v-else><i class="pi pi-spinner pi-spin" aria-hidden="true" /><strong>Đang lấy hình từ camera…</strong></template>
      </div>
      <div v-if="editor" class="tools">
        <button type="button" class="btn small" :disabled="!draft.points.length" @click="draft.points = draft.points.slice(0, -1)"><i class="pi pi-undo" />Bỏ điểm cuối</button>
        <button type="button" class="btn small" :disabled="!draft.points.length" @click="draft.points = []"><i class="pi pi-eraser" />Vẽ lại</button>
        <button v-if="state === 'live'" type="button" class="btn small" :disabled="capturing" @click="capture"><i class="pi pi-camera" />{{ capturing ? 'Đang lấy hình…' : 'Lấy hình mới' }}</button>
        <label class="btn small upload"><i class="pi pi-image" />Dùng ảnh có sẵn<input type="file" accept="image/*" class="sr-only" @change="upload" /></label>
      </div>
    </section>

    <form v-if="editor" class="card side" @submit.prevent="save">
      <div class="card-head"><h2>{{ editor.scenario ? 'Sửa vùng' : 'Thêm vùng' }}</h2></div>
      <div class="card-body stack">
        <p>Theo dõi: <strong>{{ editor.behavior.nameVi }}</strong></p>
        <label class="field">Tên vùng<input v-model="draft.zoneId" class="input" maxlength="80" placeholder="Ví dụ: Lối đi cửa chính" required /></label>
        <label class="field">Báo sau bao nhiêu giây<input v-model.number="draft.seconds" class="input" type="number" min="1" max="600" step="1" required /><span class="hint">Người phải {{ behaviorText(editor.behavior.code).doing }} đủ số giây này thì mới báo. Số nhỏ báo nhanh hơn nhưng dễ báo cả người chỉ đi ngang.</span></label>
        <ScheduleField v-model="draft.schedule" />
        <p v-if="behaviorText(editor.behavior.code).drawing" class="muted small">{{ behaviorText(editor.behavior.code).drawing }}</p>
        <div v-if="draft.points.length < 3" class="guide"><strong>Cách vẽ</strong><ol><li>Bấm lên hình để đặt từng góc của vùng.</li><li>Kéo chấm trắng để chỉnh góc.</li><li>Kéo chấm nhỏ giữa cạnh để thêm góc mới.</li></ol></div>
        <div v-if="clashes.length" class="notice critical" role="alert"><i class="pi pi-clone" /><div><strong>Trùng với {{ clashes.map(item => `${item.name} (${Math.max(1, Math.round(item.share * 100))}%)`).join(', ') }}.</strong> Một người vi phạm ở phần sọc đỏ sẽ sinh {{ clashes.length + 1 }} cảnh báo cho cùng một lần. Hãy kéo các vùng tách ra.</div></div>
        <div v-if="edgesCross(draft.points)" class="notice warning" role="alert"><i class="pi pi-exclamation-triangle" /><div>Các cạnh đang cắt nhau nên có chỗ sẽ không được theo dõi. Hãy kéo các góc cho cạnh không chéo.</div></div>
        <p v-if="uploaded" class="muted small">Bạn đang dùng ảnh có sẵn. Ảnh phải chụp từ chính camera này, cùng góc nhìn và không bị cắt. Ảnh chỉ mở trên máy bạn, không gửi lên máy chủ.</p>
      </div>
      <footer><span class="muted small" role="status">{{ problem || `${draft.points.length} góc, sẵn sàng lưu.` }}</span>
        <button type="button" class="btn" @click="cancel">Hủy</button><button class="btn primary" :disabled="busy || !!problem">{{ busy ? 'Đang lưu…' : clashes.length ? 'Vẫn lưu vùng' : 'Lưu vùng' }}</button></footer>
    </form>

    <aside v-else class="side" aria-label="Hành vi và vùng">
      <div class="card state-row"><span>Tình trạng camera</span><StatusPill v-bind="cameraStatus(cameraId)" /></div>
      <div v-if="outside.length" class="notice warning" role="alert"><i class="pi pi-exclamation-triangle" /><div>{{ outside.map(item => item.zoneId).join(', ') }} vượt ra ngoài hình vì độ phân giải camera đã đổi. Hãy sửa lại vùng.</div></div>
      <div v-if="catalog !== 'ready' && !behaviors.length" class="card"><StateBlock :kind="catalog === 'error' ? 'error' : 'loading'" :text="catalogError" @retry="loadCatalog" /></div>
      <div v-else-if="!behaviors.length" class="card"><StateBlock kind="empty" title="Danh mục hành vi đang trống" text="Thêm hành vi trong Danh mục hành vi trước." /></div>
      <section v-for="behavior in behaviors" :key="behavior.code" class="card behavior">
        <div class="card-head"><h2>{{ behavior.nameVi }}</h2>
          <button v-if="manage && zonesOf(behavior.code).length > 1" type="button" class="link" :disabled="busy" @click="setEnabled(behavior, zonesOf(behavior.code), !zonesOf(behavior.code).some(item => item.enabled))">{{ zonesOf(behavior.code).some(item => item.enabled) ? 'Tắt tất cả' : 'Bật tất cả' }}</button></div>
        <p v-if="!detectorFor(behavior.code)" class="line muted">Hệ thống chưa nhận diện được hành vi này, nên chưa vẽ vùng được.</p>
        <p v-else-if="!behavior.isActive" class="line muted">Đang tắt trong <RouterLink v-if="canOpen('Behavior.Read')" class="link" to="/behaviors">Danh mục hành vi</RouterLink><template v-else>danh mục hành vi</template>.</p>
        <ul>
          <li v-for="item in zonesOf(behavior.code)" :key="item.id" @mouseenter="highlighted = item.id" @mouseleave="highlighted = ''">
            <label class="switch"><input type="checkbox" :checked="item.enabled" :disabled="!manage || busy || (!item.enabled && !detectorFor(behavior.code))" @change="setEnabled(behavior, [item], !item.enabled)" /><span>{{ item.zoneId }}<small class="muted">{{ !item.enabled ? 'Đang tắt' : onDuty(item.schedule, now) ? 'Đang theo dõi' : 'Đang ngoài giờ' }}, báo sau {{ item.dwellSeconds ?? behaviorText(behavior.code).seconds }} giây<template v-if="item.schedule"><br />{{ scheduleText(item.schedule) }}</template></small></span></label>
            <span v-if="manage" class="zone-actions"><button v-if="detectorFor(behavior.code)" type="button" class="icon-btn" :aria-label="`Sửa ${item.zoneId}`" title="Sửa vùng" @click="openEditor(behavior, item)"><i class="pi pi-pencil" /></button><button type="button" class="icon-btn" :aria-label="`Xóa ${item.zoneId}`" title="Xóa vùng" :disabled="busy" @click="remove(item)"><i class="pi pi-trash" /></button></span>
          </li>
        </ul>
        <div v-if="manage && detectorFor(behavior.code) && behavior.isActive" class="line"><p v-if="!zonesOf(behavior.code).length" class="muted">Camera này chưa có vùng nào cho hành vi này.</p><button type="button" class="btn block" :class="{ primary: !zonesOf(behavior.code).length }" @click="openEditor(behavior)"><i class="pi pi-plus" />Thêm vùng</button></div>
      </section>
    </aside>
  </div>
</template>

<style scoped>
.camera-select { width: min(300px, 100%); }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 370px; gap: 10px; align-items: start; }
.picture-card { position: sticky; top: var(--sticky-top); overflow: hidden; border-radius: var(--radius); background: var(--wall-2); }
.no-picture { aspect-ratio: 16 / 9; display: grid; place-content: center; justify-items: center; gap: 8px; padding: 30px; text-align: center; background: var(--wall); color: var(--wall-ink); }
.no-picture p { color: var(--wall-slate); max-width: 44ch; }
.no-picture .btn { position: relative; z-index: 1; margin-top: 6px; }
.tools { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px; }
.tools .btn { background: transparent; border-color: #ffffff2e; color: var(--wall-ink); }
.tools .btn:hover:not(:disabled) { background: #ffffff14; }
.upload { cursor: pointer; } .upload:focus-within { outline: 3px solid var(--brand); }
.side { display: grid; gap: 10px; }
.side .card + .card, .side .notice { margin: 0; }
form.side { gap: 0; }
.stack { display: grid; gap: 10px; }
.guide { padding: 8px 10px; border-radius: var(--radius-sm); background: var(--surface-2); font-size: .9rem; }
.guide ol { margin: 6px 0 0; padding-left: 14px; }
form footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--line); }
form footer > span { flex: 1 0 100%; }
.state-row { display: flex; justify-content: space-between; align-items: center; padding: 11px 12px; font-size: .92rem; font-weight: 600; }
.line { padding: 10px 12px; display: grid; gap: 10px; }
p.line { display: block; }
aside ul { margin: 0; padding: 0; list-style: none; }
aside li { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 10px 10px 12px; border-bottom: 1px solid var(--line); }
aside li:hover { background: var(--surface-hover); }
aside li .switch { min-width: 0; font-weight: 700; overflow-wrap: anywhere; }
aside li small { display: block; font-weight: 500; }
.zone-actions { display: flex; flex: none; }
@media (max-width: 1100px) { .layout { grid-template-columns: minmax(0, 1fr); } .picture-card { position: static; } }
</style>
