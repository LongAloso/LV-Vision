<script setup lang="ts">
import type { ReportSummary } from '../../../core/api/types';
defineProps<{ report: ReportSummary }>();
</script>

<template>
  <dl class="card">
    <div><dt>Tổng cảnh báo</dt><dd>{{ report.total }}</dd></div>
    <div><dt>Chưa xử lý xong</dt><dd>{{ report.open }}</dd></div>
    <div><dt>Nghiêm trọng</dt><dd>{{ report.critical }}</dd></div>
    <div><dt>Báo nhầm</dt><dd>{{ report.falsePositive }}</dd></div>
  </dl>
</template>

<style scoped>
dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0 0 8px; }
div { padding: 12px 14px; } div + div { border-left: 1px solid var(--line); }
dt { color: var(--slate); font-size: .9rem; }
dd { margin: 0; font-size: 1.9rem; line-height: 1.25; font-weight: 750; letter-spacing: -.02em; }
@media (max-width: 720px) { dl { grid-template-columns: 1fr 1fr; } div:nth-child(3) { border-left: 0; } div:nth-child(n+3) { border-top: 1px solid var(--line); } }
</style>
