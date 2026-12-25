<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import type { Alert, Behavior, Health, Page } from '../../../core/api/types';
import { canOpen } from '../../../core/auth/session';
import { alertStatusLabel, alertStatusOptions, dwellText, formatBytes, formatDay, formatTime, severityLabel, severityOptions } from '../../../core/labels';
import { cameras } from '../../../core/stores/fleet';
import { loadPlaces, places } from '../../../core/stores/places';
import { liveAlertTick } from '../../../core/websocket/live';
import PaginationBar from '../../../ui/PaginationBar.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import EventDetail from '../components/EventDetail.vue';
import { useThumbnails } from '../composables/useThumbnails';
import { samePerson } from '../domain/alerts';

const pageSize = 20;
const route = useRoute(); const router = useRouter();
const alerts = ref<Alert[]>([]); const total = ref(0); const page = ref(1);
const state = ref<'loading' | 'ready' | 'error'>('loading'); const error = ref('');
const behaviors = ref<Behavior[]>([]); const storage = ref<Health['storage'] | null>(null);
const detailTick = ref(0); const filtersOpen = ref(false);
const empty = { status: '', cameraId: '', placeId: '', behaviorCode: '', severity: '', from: '', to: '', q: '' };
const searched = () => typeof route.query.q === 'string' ? route.query.q : '';
const filters = reactive({ ...empty, q: searched() });
const { thumbnails, request } = useThumbnails();

const wide = window.matchMedia('(min-width: 1101px)');
const isWide = ref(wide.matches);
const onWidth = () => { isWide.value = wide.matches; };
/** On a wide screen the newest alert opens by itself, so the panel is never blank. */
const selected = computed(() => typeof route.query.id === 'string' ? route.query.id : isWide.value ? opened.value : null);
const opened = ref<string | null>(null);
/** On a phone the open alert takes the whole screen. */
const showList = computed(() => isWide.value || !route.query.id);
const extraFilters = computed(() => [filters.cameraId, filters.placeId, filters.behaviorCode, filters.severity, filters.from, filters.to].filter(Boolean).length);
const anyFilter = computed(() => extraFilters.value > 0 || !!filters.status || !!filters.q);
const groups = computed(() => {
  const byDay = new Map<string, Alert[]>();
  for (const item of alerts.value) byDay.set(formatDay(item.detectedAt), [...byDay.get(formatDay(item.detectedAt)) || [], item]);
  return [...byDay];
});

let latest = 0;
async function load() {
  const turn = ++latest;
  const params = new URLSearchParams({ page: String(page.value), pageSize: String(pageSize) });
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, key === 'from' || key === 'to' ? new Date(value).toISOString() : value.trim());
  try {
    const { data } = await http.get<Page<Alert>>(`/alertservice/alerts?${params}`);
    if (turn !== latest) return;
    alerts.value = data.items; total.value = data.total; state.value = 'ready'; error.value = '';
    if (!opened.value || !data.items.some(item => item.id === opened.value)) opened.value = data.items[0]?.id || null;
    request(data.items);
  } catch (cause) { if (turn === latest) { error.value = errorText(cause); if (!alerts.value.length) state.value = 'error'; } }
}
function goTo(next: number) { page.value = next; opened.value = null; load(); window.scrollTo({ top: 0 }); }
function select(id: string) { opened.value = id; router.push({ query: { id } }); }
function closeDetail() { router.replace({ query: {} }); }
function clearFilters() { Object.assign(filters, empty); }
let typing = 0;
watch(filters, () => { window.clearTimeout(typing); typing = window.setTimeout(() => { page.value = 1; load(); }, 300); });
/** The search box in the top bar opens this page with ?q=. */
watch(() => route.query.q, () => { if (searched()) filters.q = searched(); });
watch(liveAlertTick, () => { load(); detailTick.value++; });
onMounted(async () => {
  wide.addEventListener('change', onWidth);
  load();
  const [behaviorResult, healthResult] = await Promise.allSettled([
    http.get<Page<Behavior>>('/alertservice/behaviors?pageSize=100'),
    canOpen('Camera.Read') ? http.get<Health>('/systemservice/system/health') : Promise.reject(new Error('no access')),
    canOpen('Camera.Read') ? loadPlaces() : Promise.resolve(),
  ]);
  if (behaviorResult.status === 'fulfilled') behaviors.value = behaviorResult.value.data.items;
  if (healthResult.status === 'fulfilled') storage.value = healthResult.value.data.storage;
});
onUnmounted(() => { wide.removeEventListener('change', onWidth); window.clearTimeout(typing); });
</script>

<template>
  <section v-show="showList" class="page-head"><div><h1><i class="pi pi-bell" aria-hidden="true" />Danh sách cảnh báo<small v-if="state === 'ready'">({{ total }})</small></h1></div>
    <form class="search" role="search" @submit.prevent><i class="pi pi-search" aria-hidden="true" /><input v-model="filters.q" class="input" type="search" aria-label="Tìm cảnh báo" placeholder="Tìm theo camera, vùng, hành vi" /></form>
  </section>
  <div v-show="showList" class="bar">
    <div class="segmented" role="group" aria-label="Lọc theo trạng thái"><button type="button" :aria-pressed="!filters.status" @click="filters.status = ''">Tất cả</button><button v-for="item in alertStatusOptions" :key="item.value" type="button" :aria-pressed="filters.status === item.value" @click="filters.status = item.value">{{ item.text }}</button></div>
    <button type="button" class="btn small" :aria-expanded="filtersOpen" @click="filtersOpen = !filtersOpen"><i class="pi pi-filter" />Bộ lọc{{ extraFilters ? ` (${extraFilters})` : '' }}</button>
    <button v-if="anyFilter" type="button" class="link" @click="clearFilters">Xóa lọc</button>
  </div>
  <form v-if="filtersOpen && showList" class="card filters" @submit.prevent>
    <label class="field">Camera<select v-model="filters.cameraId" class="input"><option value="">Tất cả</option><option v-for="item in cameras" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
    <label class="field">Địa điểm<select v-model="filters.placeId" class="input"><option value="">Tất cả</option><option v-for="item in places" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
    <label class="field">Hành vi<select v-model="filters.behaviorCode" class="input"><option value="">Tất cả</option><option v-for="item in behaviors" :key="item.id" :value="item.code">{{ item.nameVi }}</option></select></label>
    <label class="field">Mức độ<select v-model="filters.severity" class="input"><option value="">Tất cả</option><option v-for="item in severityOptions" :key="item.value" :value="item.value">{{ item.text }}</option></select></label>
    <label class="field">Từ lúc<input v-model="filters.from" class="input" type="datetime-local" /></label>
    <label class="field">Đến lúc<input v-model="filters.to" class="input" type="datetime-local" /></label>
  </form>
  <div v-if="error && alerts.length" class="notice warning" role="alert"><i class="pi pi-wifi" /><div>{{ error }} Danh sách đang giữ kết quả lần cuối.</div></div>

  <div class="layout" :class="{ 'show-detail': !!route.query.id }">
    <section class="card list" aria-label="Danh sách cảnh báo">
      <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
      <StateBlock v-else-if="!alerts.length && anyFilter" kind="empty" icon="pi-filter" title="Không có cảnh báo nào khớp" text="Thử đổi hoặc xóa bớt bộ lọc."><button type="button" class="btn small" @click="clearFilters">Xóa lọc</button></StateBlock>
      <StateBlock v-else-if="!alerts.length" kind="empty" icon="pi-check-circle" title="Chưa có cảnh báo nào" text="Cảnh báo sẽ hiện ở đây ngay khi hệ thống phát hiện vi phạm trong vùng giám sát." />
      <template v-else>
        <section v-for="[day, items] in groups" :key="day"><h2>{{ day }}</h2>
          <button v-for="item in items" :key="item.id" type="button" class="item" :class="{ current: selected === item.id }" :aria-current="selected === item.id || undefined" @click="select(item.id)">
            <span class="thumb"><img v-if="thumbnails[item.id]" :src="thumbnails[item.id]" alt="" /><i v-else class="pi pi-image" aria-hidden="true" /></span>
            <span class="text">
              <span class="top"><strong>{{ item.behaviorName }}</strong><time class="num" :datetime="item.detectedAt">{{ formatTime(item.detectedAt) }}</time></span>
              <span class="sub">{{ item.cameraName }}, {{ item.zoneId }}</span>
              <span class="tags"><StatusPill v-bind="alertStatusLabel(item.status)" /><span class="sub">{{ severityLabel(item.severity).text }}<template v-if="dwellText(item)">, {{ dwellText(item) }}</template><template v-if="Number(item.metrics.repeat)">, nhắc lại lần {{ item.metrics.repeat }}</template></span></span>
              <span v-if="samePerson(item, alerts).length" class="twin">Cùng một người và cùng lúc với cảnh báo ở {{ samePerson(item, alerts).join(', ') }}, do hai vùng trùng nhau</span>
            </span>
          </button>
        </section>
        <PaginationBar :page="page" :page-size="pageSize" :total="total" @change="goTo" />
      </template>
    </section>
    <EventDetail v-if="selected" :alert-id="selected" :refresh-tick="detailTick" class="detail-pane" @close="closeDetail" @changed="load" />
  </div>
  <p v-if="storage" class="muted small storage">Ảnh và clip đang dùng {{ formatBytes(storage.usedBytes) }}, ổ đĩa còn trống {{ formatBytes(storage.freeBytes) }}. Mục tiêu lưu {{ storage.retentionDays }} ngày<template v-if="storage.estimated30DayBytes !== null">, ước tính cần {{ formatBytes(storage.estimated30DayBytes) }}</template>.<template v-if="!storage.cleanupEnabled"> Tự xóa dữ liệu cũ đang tắt.</template></p>
</template>

<style scoped>
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 12px; margin-bottom: 8px; }
.filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; padding: 12px 12px; margin-bottom: 8px; }
.layout { display: grid; grid-template-columns: minmax(340px, 430px) minmax(0, 1fr); gap: 10px; align-items: start; }
.card + .card { margin-top: 0; }
.list { overflow: hidden; }
.list h2 { padding: 10px 12px 8px; font-size: .88rem; border-bottom: 1px solid var(--line); }
.item { display: flex; gap: 10px; width: 100%; padding: 8px 12px 8px 10px; border: 0; border-left: 4px solid transparent; border-bottom: 1px solid var(--line); background: none; text-align: left; }
.item:hover { background: var(--surface-hover); }
.item.current { background: var(--brand-tint); border-left-color: var(--brand); }
.item:focus-visible { outline-offset: -3px; }
.thumb { flex: none; display: grid; place-items: center; width: 72px; height: 54px; overflow: hidden; border-radius: 6px; background: var(--surface-2); color: var(--slate); }
.thumb img { width: 100%; height: 100%; object-fit: cover; animation: fade .25s; }
.text { flex: 1; min-width: 0; display: grid; gap: 3px; }
.top { display: flex; justify-content: space-between; gap: 10px; }
time, .sub { color: var(--slate); font-size: .86rem; }
.tags { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
.twin { color: var(--warning); font-size: .84rem; font-weight: 600; }
.storage { margin-top: 8px; }
@media (max-width: 1100px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  .layout.show-detail .list { display: none; }
}
</style>
