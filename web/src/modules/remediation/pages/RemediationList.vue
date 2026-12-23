<script setup lang="ts">
import { onMounted, ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Page, Remediation } from '../../../core/api/types';
import { alertStatusLabel, formatDateTime } from '../../../core/labels';
import { liveAlertTick } from '../../../core/websocket/live';
import PaginationBar from '../../../ui/PaginationBar.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';

interface RemediationRow extends Remediation { alertTitle: string; cameraName: string; status: string }
const pageSize = 10;
const items = ref<RemediationRow[]>([]); const page = ref(1); const total = ref(0);
const state = ref<'loading' | 'ready' | 'error'>('loading'); const error = ref('');
async function load() {
  try {
    const { data } = await http.get<Page<RemediationRow>>(`/alertservice/remediations?page=${page.value}&pageSize=${pageSize}`);
    items.value = data.items; total.value = data.total; state.value = 'ready';
  } catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
watch(liveAlertTick, load);
onMounted(load);
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-check-square" aria-hidden="true" />Việc đã khắc phục<small v-if="state === 'ready'">({{ total }})</small></h1><p>Những việc đã làm sau cảnh báo và kết quả.</p></div></section>
  <div class="card">
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <StateBlock v-else-if="!items.length" kind="empty" icon="pi-check-square" title="Chưa ghi việc khắc phục nào" text="Mở một cảnh báo rồi chọn “Ghi việc đã làm” để lưu lại cách xử lý."><RouterLink class="btn small" to="/alerts">Xem cảnh báo</RouterLink></StateBlock>
    <template v-else>
      <table class="table stack">
        <thead><tr><th>Đã làm gì</th><th>Người làm</th><th>Kết quả</th><th>Cảnh báo</th><th>Ngày ghi</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.id">
          <td data-label="Đã làm gì"><strong>{{ item.description }}</strong></td><td data-label="Người làm">{{ item.person }}</td><td data-label="Kết quả">{{ item.result }}</td>
          <td data-label="Cảnh báo"><span class="alert"><RouterLink class="link" :to="{ path: '/alerts', query: { id: item.alertId } }">{{ item.alertTitle }}</RouterLink><StatusPill v-bind="alertStatusLabel(item.status)" /></span></td>
          <td class="num" data-label="Ngày ghi">{{ formatDateTime(item.createdAt) }}</td>
        </tr></tbody>
      </table>
      <PaginationBar :page="page" :page-size="pageSize" :total="total" @change="page = $event; load()" />
    </template>
  </div>
</template>

<style scoped>
.alert { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; }
@media (max-width: 720px) { .alert { justify-content: flex-end; } }
</style>
