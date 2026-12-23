<script setup lang="ts">
import { onMounted, watch } from 'vue';
import { severityLabel } from '../../../core/labels';
import { liveAlertTick } from '../../../core/websocket/live';
import StateBlock from '../../../ui/StateBlock.vue';
import BreakdownList from '../components/BreakdownList.vue';
import DailyChart from '../components/DailyChart.vue';
import ReportFigures from '../components/ReportFigures.vue';
import { useReport } from '../composables/useReport';

const { report, error, load } = useReport();
watch(liveAlertTick, () => load());
onMounted(() => load());
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-chart-bar" aria-hidden="true" />Cảnh báo trong 30 ngày gần nhất</h1></div>
    <div class="page-actions"><RouterLink class="btn" to="/statistics">Xem báo cáo chi tiết</RouterLink></div></section>
  <div v-if="error && report" class="notice warning" role="alert"><i class="pi pi-wifi" /><div>{{ error }} Số liệu đang giữ kết quả lần cuối.</div></div>
  <div v-if="!report" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load()" /></div>
  <template v-else>
    <ReportFigures :report="report" />
    <div v-if="report.open" class="notice"><i class="pi pi-bell" /><div>Còn {{ report.open }} cảnh báo chưa xử lý xong trong 30 ngày qua.</div><RouterLink class="link" to="/alerts">Mở danh sách cảnh báo</RouterLink></div>
    <section class="card"><div class="card-head"><h2>Cảnh báo theo ngày</h2></div>
      <div class="card-body"><DailyChart v-if="report.total" :daily="report.daily" /><StateBlock v-else kind="empty" icon="pi-check-circle" title="30 ngày qua không có cảnh báo nào" /></div></section>
    <div class="pair">
      <BreakdownList title="Theo camera" :rows="report.byCamera.map(item => ({ key: item.id + item.name, name: item.name, count: item.count }))" />
      <BreakdownList title="Theo mức độ" :rows="report.bySeverity.map(item => ({ key: item.severity, name: severityLabel(item.severity).text, count: item.count }))" />
    </div>
    <p class="muted small">Ngày trong báo cáo bắt đầu lúc 7 giờ sáng giờ Việt Nam (theo giờ UTC).</p>
  </template>
</template>

<style scoped>
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 10px; margin: 8px 0; align-items: start; }
.pair .card { margin: 0; }
</style>
