<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Behavior, Page } from '../../../core/api/types';
import { toast } from '../../../core/feedback';
import { alertStatusLabel, severityLabel, severityOptions } from '../../../core/labels';
import { cameras } from '../../../core/stores/fleet';
import StateBlock from '../../../ui/StateBlock.vue';
import BreakdownList from '../components/BreakdownList.vue';
import DailyChart from '../components/DailyChart.vue';
import FalseAlarms from '../components/FalseAlarms.vue';
import ReportFigures from '../components/ReportFigures.vue';
import { useReport } from '../composables/useReport';
import { fullDay, lastDays, periodProblem } from '../domain/report';

const { report, loading, error, applied, load } = useReport();
const filters = reactive({ ...lastDays(30), cameraId: '', behaviorCode: '', severity: '' });
const behaviors = ref<Behavior[]>([]);
const exporting = ref(false); const exportError = ref('');
const problem = computed(() => periodProblem(filters.from, filters.to));
const presets = [7, 30, 90];
const activePreset = computed(() => presets.find(days => { const range = lastDays(days); return range.from === filters.from && range.to === filters.to; }));
const changed = computed(() => new URLSearchParams(Object.entries(filters).filter(([, value]) => value)).toString() !== applied.value);

const apply = () => { if (!problem.value) load({ ...filters }); };
function choosePreset(days: number) { Object.assign(filters, lastDays(days)); apply(); }

/** A failed download answers with JSON inside a blob. */
async function exportProblem(cause: unknown): Promise<string> {
  const body = (cause as { response?: { data?: unknown } }).response?.data;
  if (body instanceof Blob && body.type.includes('json')) {
    try { const data = JSON.parse(await body.text()); const message = data.message ?? data.detail; if (typeof message === 'string') return message; } catch { /* fall through */ }
  }
  return errorText(cause);
}
async function exportExcel() {
  exporting.value = true; exportError.value = '';
  try {
    const { data } = await http.get<Blob>(`/reportservice/statistics/export?${applied.value}`, { responseType: 'blob', timeout: 120000 });
    const url = URL.createObjectURL(data);
    const anchor = document.createElement('a'); anchor.href = url;
    anchor.download = `lv-vision-canh-bao-${report.value?.from}-${report.value?.to}.xlsx`;
    anchor.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast('Đã tải file Excel.');
  } catch (cause) { exportError.value = await exportProblem(cause); }
  finally { exporting.value = false; }
}
onMounted(async () => {
  apply();
  try { behaviors.value = (await http.get<Page<Behavior>>('/alertservice/behaviors?pageSize=100')).data.items; }
  catch { /* the other filters still work */ }
});
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-file-excel" aria-hidden="true" />Số liệu cảnh báo</h1><p>Chọn khoảng ngày và điều kiện, rồi xuất danh sách cảnh báo ra Excel.</p></div>
    <div class="page-actions"><button type="button" class="btn primary" :disabled="exporting || loading || !report || changed" @click="exportExcel"><i class="pi" :class="exporting ? 'pi-spinner pi-spin' : 'pi-file-excel'" />{{ exporting ? 'Đang tạo file…' : 'Xuất Excel' }}</button></div></section>
  <form class="card filters" @submit.prevent="apply">
    <div class="segmented" role="group" aria-label="Chọn nhanh khoảng ngày"><button v-for="days in presets" :key="days" type="button" :aria-pressed="activePreset === days" @click="choosePreset(days)">{{ days }} ngày qua</button></div>
    <div class="grid">
      <label class="field">Từ ngày<input v-model="filters.from" class="input" type="date" /></label>
      <label class="field">Đến ngày<input v-model="filters.to" class="input" type="date" /></label>
      <label class="field">Camera<select v-model="filters.cameraId" class="input"><option value="">Tất cả</option><option v-for="item in cameras" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
      <label class="field">Hành vi<select v-model="filters.behaviorCode" class="input"><option value="">Tất cả</option><option v-for="item in behaviors" :key="item.id" :value="item.code">{{ item.nameVi }}</option></select></label>
      <label class="field">Mức độ<select v-model="filters.severity" class="input"><option value="">Tất cả</option><option v-for="item in severityOptions" :key="item.value" :value="item.value">{{ item.text }}</option></select></label>
      <button class="btn" :class="{ primary: changed }" :disabled="loading || !!problem">Xem báo cáo</button>
    </div>
    <p v-if="problem" class="problem" role="alert">{{ problem }}</p>
    <p v-else-if="changed && report && !loading" class="muted small">Bạn vừa đổi bộ lọc. Bấm “Xem báo cáo” để cập nhật số liệu trước khi xuất Excel.</p>
  </form>
  <div v-if="exportError" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>Chưa xuất được Excel. {{ exportError }}</div></div>
  <div v-if="error && report" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }} Số liệu bên dưới vẫn là của lần xem trước.</div></div>

  <div v-if="!report" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="apply" /></div>
  <div v-else :aria-busy="loading" :class="{ dim: loading }">
    <h2 class="period">{{ fullDay(report.from) }} đến {{ fullDay(report.to) }}</h2>
    <ReportFigures :report="report" />
    <section class="card"><div class="card-head"><h2>Cảnh báo theo thời gian</h2></div>
      <div class="card-body"><DailyChart v-if="report.total" :daily="report.daily" /><StateBlock v-else kind="empty" icon="pi-filter" title="Không có cảnh báo nào khớp" text="Thử chọn khoảng ngày rộng hơn hoặc bỏ bớt điều kiện." /></div></section>
    <div class="pair">
      <BreakdownList title="Theo hành vi" :rows="report.byBehavior.map(item => ({ key: item.code + item.name, name: item.name, note: item.code, count: item.count }))" />
      <BreakdownList title="Theo camera" :rows="report.byCamera.map(item => ({ key: item.id + item.name, name: item.name, count: item.count }))" />
      <BreakdownList title="Theo mức độ" :rows="report.bySeverity.map(item => ({ key: item.severity, name: severityLabel(item.severity).text, count: item.count }))" />
      <BreakdownList title="Theo trạng thái xử lý" :rows="report.byStatus.map(item => ({ key: item.status, name: alertStatusLabel(item.status).text, count: item.count }))" />
    </div>
    <FalseAlarms v-if="report.total" :report="report" />
  </div>
</template>

<style scoped>
.filters { display: grid; gap: 10px; justify-items: start; padding: 12px 12px; margin-bottom: 8px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; align-items: end; width: 100%; }
.problem { color: var(--critical); font-weight: 600; }
.period { margin-bottom: 12px; }
.dim { opacity: .55; transition: opacity .15s; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 10px; margin: 8px 0; align-items: start; }
.pair .card { margin: 0; }
</style>
