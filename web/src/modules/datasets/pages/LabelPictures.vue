<script setup lang="ts">
/** Goes through the pictures one by one: correct the boxes, then approve, declare empty or put aside. */
import { computed, nextTick, onMounted, onUnmounted, ref, shallowReactive, triggerRef, shallowRef } from 'vue';
import axios from 'axios';
import { onBeforeRouteLeave, useRoute } from 'vue-router';
import { errorText, evidenceUrl, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import BoxStage from '../components/BoxStage.vue';
import { Steps, type Box } from '../domain/boxes';
import { filters, stateOf, type DatasetDetail, type Filter, type Picture, type State } from '../domain/datasets';

const AT_ONCE = 30; const AUTOSAVE = 1000;
const route = useRoute(); const back = `/datasets/${route.params.id}`; const api = `/modelservice/datasets/${route.params.id}`;
const filter = filters.find(item => item.value === route.query.filter) ?? filters[0];
const wide = window.matchMedia('(min-width: 721px)'); const roomy = ref(wide.matches);
const manager = can('Model.Manage');
const dataset = shallowRef<DatasetDetail | null>(null); const pictures = ref<Picture[]>([]); const index = ref(0);
const error = ref(''); const problem = ref(''); const busy = ref(false); const saving = ref(false); const changed = ref(false);
const kind = ref(0); const selected = ref<number | null>(null); const stage = ref<InstanceType<typeof BoxStage> | null>(null);
const steps = shallowRef(new Steps([])); const files = shallowReactive(new Map<string, string>());
const noneBefore = ref(false); const noneAfter = ref(false);
const picture = computed<Picture | undefined>(() => pictures.value[index.value]);
const boxes = computed(() => steps.value.now);
const editable = computed(() => manager && roomy.value);
const fetching = new Set<string>(); const history = new Map<string, Steps>();
let timer = 0; let chain: Promise<unknown> = Promise.resolve(); let gone = false;

/* Pictures: the list grows at both ends, and the files next to the current one are fetched ahead. */
async function load(direction: 'after' | 'before', from: number) {
  const { items } = (await http.get<{ items: Picture[] }>(`${api}/pictures`, { params: { filter: filter.value as Filter, [direction]: from, limit: AT_ONCE } })).data;
  const known = new Set(pictures.value.map(item => item.id)); const fresh = items.filter(item => !known.has(item.id));
  if (direction === 'after') { pictures.value.push(...fresh); noneAfter.value = items.length < AT_ONCE; }
  else { pictures.value.unshift(...fresh); index.value += fresh.length; noneBefore.value = items.length < AT_ONCE; }
}
async function start() {
  error.value = '';
  try {
    dataset.value = (await http.get<DatasetDetail>(api)).data;
    const from = Number(route.query.from) || 0;
    await load('after', from - 1); noneBefore.value = !from;
    if (pictures.value.length) show(0);
  } catch (cause) { error.value = errorText(cause); }
}
function fetchFiles() {
  const near = pictures.value.slice(Math.max(0, index.value - 1), index.value + 4);
  for (const [id, url] of files) if (!near.some(item => item.id === id)) { URL.revokeObjectURL(url); files.delete(id); }
  for (const { id } of near) if (!files.has(id) && !fetching.has(id)) {
    fetching.add(id);
    evidenceUrl(`/modelservice/pictures/${id}/file`).then(url => { if (gone) URL.revokeObjectURL(url); else files.set(id, url); },
      cause => { if (picture.value?.id === id) problem.value = errorText(cause); }).finally(() => fetching.delete(id));
  }
}
function show(place: number) {
  index.value = place; selected.value = null; problem.value = ''; changed.value = false;
  const item = pictures.value[place];
  if (!history.has(item.id)) history.set(item.id, new Steps(item.boxes));
  steps.value = history.get(item.id)!;
  fetchFiles();
  nextTick(() => stage.value?.focus());
}
async function go(by: 1 | -1) {
  if (busy.value || !picture.value) return;
  busy.value = true;
  try {
    if (await settle()) await step(by);
  } finally { busy.value = false; }
}
async function step(by: 1 | -1) {
  const list = pictures.value;
  try {
    if (by > 0 && index.value === list.length - 1 && !noneAfter.value) await load('after', list[list.length - 1].position);
    if (by < 0 && index.value === 0 && !noneBefore.value) await load('before', list[0].position);
  } catch (cause) { toastError(cause); return; }
  const place = index.value + by;
  if (pictures.value[place]) show(place);
  else toast(by > 0 ? 'Đã hết ảnh trong mục này.' : 'Đây là ảnh đầu tiên.');
}

/* Saving: one request after another, so that each carries the revision the one before it returned. */
function save(state: State, wanted: Box[]): Promise<boolean> {
  window.clearTimeout(timer);
  const item = picture.value!;
  const attempt = async () => {
    saving.value = true;
    try {
      const { data } = await http.post<Picture>(`/modelservice/pictures/${item.id}`, { revision: item.revision, state, boxes: wanted });
      Object.assign(item, data); problem.value = '';
      if (steps.value.now === wanted) changed.value = false;
      return true;
    } catch (cause) {
      problem.value = errorText(cause);
      if (axios.isAxiosError(cause) && cause.response?.status === 409) await takeNewest(item);
      return false;
    } finally { saving.value = false; }
  };
  const result = chain.then(attempt); chain = result;
  return result;
}
async function takeNewest(item: Picture) {
  try {
    Object.assign(item, (await http.get<Picture>(`/modelservice/pictures/${item.id}`)).data);
    const fresh = new Steps(item.boxes); history.set(item.id, fresh);
    if (picture.value?.id === item.id) { steps.value = fresh; selected.value = null; changed.value = false; }
  } catch (cause) { problem.value = errorText(cause); }
}
/** Whatever is not saved yet is saved now; false when that failed. */
async function settle(): Promise<boolean> {
  window.clearTimeout(timer);
  await chain;
  return !changed.value || !picture.value || save(picture.value.state, boxes.value);
}
function touched() {
  triggerRef(steps); changed.value = true;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => { if (changed.value && picture.value) save(picture.value.state, boxes.value); }, AUTOSAVE);
}
function change(next: Box[], run?: string) { if (!editable.value || busy.value) return; steps.value.do(next, run); touched(); }
function travel(direction: 'undo' | 'redo') { if (editable.value && !busy.value && steps.value[direction]()) { selected.value = null; touched(); } }
async function finish(state: State, empty = false) {
  if (!manager || busy.value || !picture.value) return;
  if (state === 'APPROVED' && !empty && !boxes.value.length) { toast('Chưa có khung nào. Nếu ảnh không có gì cần khoanh, hãy bấm Không có gì.', 'critical'); return; }
  busy.value = true;
  try {
    await chain;
    if (empty && boxes.value.length) { steps.value.do([]); triggerRef(steps); changed.value = true; selected.value = null; }
    if (await save(state, boxes.value)) await step(1);
  } finally { busy.value = false; }
}
async function remove() {
  const item = picture.value;
  if (!item || busy.value || !await confirmDanger({ title: 'Xóa ảnh này?', body: 'Ảnh và các khung của nó bị xóa khỏi bộ. Bản đã chốt có ảnh này vẫn giữ ảnh.', action: 'Xóa ảnh' })) return;
  busy.value = true; window.clearTimeout(timer); changed.value = false;
  try {
    await chain;
    await http.delete(`/modelservice/pictures/${item.id}`);
    if (index.value === pictures.value.length - 1 && !noneAfter.value) await load('after', item.position);
    pictures.value.splice(index.value, 1);
    if (pictures.value.length) show(Math.min(index.value, pictures.value.length - 1));
  } catch (cause) { toastError(cause); }
  finally { busy.value = false; }
}

/* Classes and keys */
function choose(value: number) {
  kind.value = value;
  const item = selected.value === null ? undefined : boxes.value[selected.value];
  if (item && item.kind !== value) change(boxes.value.map(other => other === item ? { ...item, kind: value, by: 'PERSON', confidence: null } : other));
}
function select(value: number | null) { selected.value = value; if (value !== null && boxes.value[value]) kind.value = boxes.value[value].kind; }
function drop() {
  if (selected.value === null) return;
  const gone = selected.value; selected.value = null;
  change(boxes.value.filter((_, place) => place !== gone));
  stage.value?.focus();
}
const arrows: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
function key(event: KeyboardEvent) {
  const target = event.target as HTMLElement;
  if (document.querySelector('dialog[open]') || target.closest?.('input, textarea, select, [contenteditable]') || event.altKey || !picture.value) return;
  // By place on the keyboard, so that a Vietnamese input method does not get in the way.
  const code = event.code; const number = /^(?:Digit|Numpad)([1-9])$/.exec(code);
  if (event.ctrlKey || event.metaKey) {
    if (code === 'KeyZ') travel(event.shiftKey ? 'redo' : 'undo'); else if (code === 'KeyY') travel('redo'); else return;
  } else if (code === 'Enter' || code === 'NumpadEnter') { if (target.closest('button, a') || event.repeat) return; finish('APPROVED'); }
  else if (event.repeat && !arrows[code]) return;
  else if (code === 'KeyX') finish('APPROVED', true);
  else if (code === 'KeyC') finish('UNSURE');
  else if (code === 'KeyD') go(1);
  else if (code === 'KeyA') go(-1);
  else if (code === 'Escape') { stage.value?.cancel(); selected.value = null; }
  else if (!editable.value) return;
  else if (arrows[code] && selected.value !== null) stage.value?.nudge(...arrows[code], event.shiftKey, event.repeat);
  else if (code === 'KeyN') stage.value?.addInMiddle();
  else if (code === 'Delete' || code === 'Backspace') drop();
  else if (number && Number(number[1]) <= dataset.value!.classes.length) choose(Number(number[1]) - 1);
  else return;
  event.preventDefault();
}
const warn = (event: BeforeUnloadEvent) => { if (changed.value) event.preventDefault(); };
const fit = () => { roomy.value = wide.matches; };
onBeforeRouteLeave(async () => await settle() || confirmDanger({ title: 'Rời trang khi chưa lưu?', body: `Khung vừa sửa chưa lưu được: ${problem.value}`, action: 'Rời trang' }));
onMounted(() => { start(); window.addEventListener('keydown', key); window.addEventListener('beforeunload', warn); wide.addEventListener('change', fit); });
onUnmounted(() => {
  gone = true; window.clearTimeout(timer); files.forEach(url => URL.revokeObjectURL(url));
  window.removeEventListener('keydown', key); window.removeEventListener('beforeunload', warn); wide.removeEventListener('change', fit);
});
</script>

<template>
  <div v-if="!dataset || !picture" class="card">
    <StateBlock v-if="error || !dataset || (!noneAfter && !pictures.length)" :kind="error ? 'error' : 'loading'" :text="error" @retry="start" />
    <StateBlock v-else kind="empty" icon="pi-check" title="Không còn ảnh nào ở mục này"><RouterLink class="btn" :to="back">Về bộ ảnh</RouterLink></StateBlock>
  </div>
  <template v-else>
    <section class="page-head"><div><h1><RouterLink :to="back" aria-label="Về bộ ảnh"><i class="pi pi-arrow-left" aria-hidden="true" /></RouterLink>{{ dataset.name }}</h1><p>{{ filter.text }}, ảnh từ {{ picture.source }}</p></div>
      <div class="head-state"><span class="muted small" role="status">{{ saving ? 'Đang lưu…' : changed ? 'Chưa lưu' : picture.reviewedBy ? `Đã lưu, ${picture.reviewedBy}` : '' }}</span><StatusPill v-bind="stateOf(picture)" /></div></section>
    <div v-if="problem" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" aria-hidden="true" /><div>{{ problem }}</div><button v-if="changed" type="button" class="link" @click="settle()">Lưu lại</button></div>
    <div class="desk">
      <div class="view" :style="{ '--shape': picture.width / picture.height }">
        <BoxStage ref="stage" :image="files.get(picture.id) ?? ''" :width="picture.width" :height="picture.height" :boxes="boxes" :classes="dataset.classes" :kind="kind" :selected="selected" :editable="editable" @change="change" @select="select" />
        <i v-if="!files.has(picture.id) && !problem" class="pi pi-spinner pi-spin waiting" aria-label="Đang tải ảnh" />
      </div>
      <aside class="card">
        <template v-if="editable">
          <h2>Loại</h2>
          <div class="kinds" role="group" aria-label="Loại của khung"><button v-for="(name, place) in dataset.classes" :key="place" type="button" class="btn small" :aria-pressed="kind === place" @click="choose(place)"><kbd v-if="place < 9">{{ place + 1 }}</kbd>{{ name }}</button></div>
        </template>
        <h2>Khung <span class="muted">({{ boxes.length }})</span></h2>
        <ul v-if="boxes.length"><li v-for="(item, place) in boxes" :key="place" :class="{ on: selected === place }">
          <button type="button" :disabled="!editable" @click="select(place)"><i class="line" :class="item.by" aria-hidden="true" />{{ dataset.classes[item.kind] }}<span class="muted small">{{ item.by === 'AI' ? `AI ${Math.round((item.confidence ?? 0) * 100)}%` : 'Người vẽ' }}</span></button>
          <button v-if="editable" type="button" class="icon-btn" :aria-label="`Xóa khung ${place + 1}`" @click="select(place); drop()"><i class="pi pi-times" aria-hidden="true" /></button></li></ul>
        <p v-else class="muted small">{{ editable ? 'Kéo chuột trên ảnh để vẽ khung.' : 'Chưa có khung nào.' }}</p>
        <div v-if="editable" class="tools"><button type="button" class="btn small" @click="travel('undo')"><i class="pi pi-undo" aria-hidden="true" />Hoàn tác</button><button type="button" class="btn small" @click="stage?.whole()">Xem cả ảnh</button><button type="button" class="btn small danger" @click="remove">Xóa ảnh</button></div>
        <p v-if="manager && !roomy" class="muted small">Trên điện thoại chỉ xem và duyệt. Muốn sửa khung, hãy mở trang này trên máy tính.</p>
        <details v-if="editable"><summary>Phím tắt và cách vẽ</summary>
          <dl><dt>Enter</dt><dd>Duyệt</dd><dt>X</dt><dd>Không có gì</dd><dt>C</dt><dd>Không chắc</dd><dt>A, D</dt><dd>Ảnh trước, ảnh sau</dd><dt>1 đến 9</dt><dd>Chọn loại</dd><dt>N</dt><dd>Khung mới ở giữa</dd><dt>Tab</dt><dd>Sang khung khác</dd><dt>Mũi tên</dt><dd>Dời khung, thêm Shift để đổi cỡ</dd><dt>Delete</dt><dd>Xóa khung</dd><dt>Ctrl Z</dt><dd>Hoàn tác</dd><dt>Con lăn</dt><dd>Phóng to, thu nhỏ</dd></dl>
          <p class="muted small">Khung nét đứt màu cam là AI vẽ, nét liền màu xanh là người vẽ hoặc đã sửa. Muốn vẽ khung nhỏ nằm trong khung đang chọn, giữ Shift khi kéo.</p></details>
      </aside>
    </div>
    <div class="actions">
      <button type="button" class="btn" :disabled="busy" title="Phím A" @click="go(-1)"><i class="pi pi-chevron-left" aria-hidden="true" />Ảnh trước</button>
      <template v-if="manager">
        <button type="button" class="btn" :disabled="busy" title="Phím C" @click="finish('UNSURE')"><i class="pi pi-question" aria-hidden="true" />Không chắc</button>
        <button type="button" class="btn" :disabled="busy" title="Phím X" @click="finish('APPROVED', true)"><i class="pi pi-ban" aria-hidden="true" />Không có gì</button>
        <button type="button" class="btn primary" :disabled="busy" title="Phím Enter" @click="finish('APPROVED')"><i class="pi pi-check" aria-hidden="true" />Duyệt</button>
      </template>
      <button type="button" class="btn" :disabled="busy" title="Phím D" @click="go(1)">Ảnh sau<i class="pi pi-chevron-right" aria-hidden="true" /></button>
    </div>
  </template>
</template>

<style scoped>
h1 a { margin-right: 4px; }
.head-state { display: flex; align-items: center; gap: 10px; }
.desk { display: grid; grid-template-columns: minmax(0, 1fr) 250px; gap: 8px; }
.view { position: relative; height: calc(100dvh - 268px); min-height: 320px; overflow: hidden; border-radius: var(--radius); }
.waiting { position: absolute; top: 50%; left: 50%; color: var(--wall-ink); font-size: 1.5rem; }
aside { display: grid; align-content: start; gap: 8px; max-height: calc(100dvh - 268px); min-height: 320px; padding: 12px; overflow-y: auto; }
aside.card { margin: 0; }
.kinds { display: flex; flex-wrap: wrap; gap: 5px; }
.kinds .btn { max-width: 100%; overflow-wrap: anywhere; }
.kinds .btn[aria-pressed='true'] { border-color: var(--brand); background: var(--brand-tint); color: var(--brand-text); }
kbd { padding: 0 5px; border: 1px solid var(--line-strong); border-radius: 3px; font: .8rem var(--mono); }
ul { display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
li { display: flex; align-items: center; border: 1px solid transparent; border-radius: var(--radius-sm); }
li.on { border-color: var(--brand); background: var(--brand-tint); }
li button:first-child { display: flex; flex: 1; align-items: center; gap: 8px; min-width: 0; padding: 4px 6px; border: 0; background: none; text-align: left; overflow-wrap: anywhere; }
li .small { margin-left: auto; white-space: nowrap; }
.line { flex: none; width: 16px; border-top: 3px solid #2ee58f; } .line.AI { border-top: 3px dashed #ffb84d; }
.tools { display: flex; flex-wrap: wrap; gap: 5px; }
summary { cursor: pointer; font-weight: 700; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; margin: 8px 0; font-size: .87rem; } dt { font-weight: 700; } dd { margin: 0; }
.actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; padding: 8px 0; }
.actions .btn.primary { min-width: 130px; }
@media (max-width: 720px) {
  .desk { grid-template-columns: 1fr; }
  .view { height: auto; min-height: 0; max-height: 46dvh; aspect-ratio: var(--shape); } aside { max-height: none; min-height: 0; }
  .view > :deep(.stage) { position: absolute; inset: 0; }
  .actions .btn { flex: 1 1 28%; }
}
</style>
