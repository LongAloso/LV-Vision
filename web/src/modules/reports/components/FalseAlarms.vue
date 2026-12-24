<script setup lang="ts">
import type { ReportSummary } from '../../../core/api/types';
import { falseAlarmRate } from '../domain/report';
defineProps<{ report: ReportSummary }>();
</script>

<template>
  <section class="card">
    <div class="card-head"><h2>Báo nhầm</h2></div>
    <p class="muted explain">Chỉ tính trên cảnh báo đã đóng hoặc đã đánh dấu báo nhầm ({{ report.handled }} trong {{ report.total }}), vì cảnh báo chưa xử lý thì chưa biết đúng hay nhầm.</p>
    <div v-if="report.handled" class="table-scroll"><table class="table">
      <template v-for="group in [{ title: 'Hành vi', rows: report.byBehavior }, { title: 'Camera', rows: report.byCamera }]" :key="group.title">
        <thead><tr><th scope="col">{{ group.title }}</th><th scope="col" class="numeric">Đã xử lý xong</th><th scope="col" class="numeric">Báo nhầm</th><th scope="col" class="numeric">Tỉ lệ</th></tr></thead>
        <tbody><tr v-for="(item, index) in group.rows" :key="index"><td>{{ item.name }}</td><td class="numeric">{{ item.handled }}</td><td class="numeric">{{ item.falsePositive }}</td><td class="numeric">{{ falseAlarmRate(item) }}</td></tr></tbody>
      </template>
    </table></div>
    <p v-else class="muted explain">Chưa có cảnh báo nào được xử lý xong trong khoảng này. Khi xem một cảnh báo, hãy bấm “Báo nhầm” hoặc “Đóng cảnh báo” để có số liệu.</p>
  </section>
</template>

<style scoped>
.explain { padding: 10px 12px; font-size: .92rem; }
</style>
