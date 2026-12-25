<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { formatBytes, formatDateTime } from '../../../core/labels';
import StateBlock from '../../../ui/StateBlock.vue';
import { classesText } from '../../models/domain/models';
import DatasetForm from '../components/DatasetForm.vue';
import type { DatasetList } from '../domain/datasets';

const router = useRouter();
const data = ref<DatasetList | null>(null); const error = ref(''); const adding = ref(false);
async function load() {
  error.value = '';
  try { data.value = (await http.get<DatasetList>('/modelservice/datasets')).data; }
  catch (cause) { data.value = null; error.value = errorText(cause); }
}
onMounted(load);
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-images" aria-hidden="true" />Bộ ảnh huấn luyện</h1><p v-if="data">Đã dùng {{ formatBytes(data.usedBytes) }} trong {{ formatBytes(data.maxBytes) }}.</p></div>
    <div v-if="data && can('Model.Manage')" class="page-actions"><button type="button" class="btn primary" @click="adding = true"><i class="pi pi-plus" aria-hidden="true" />Tạo bộ ảnh</button></div></section>
  <div class="card">
    <StateBlock v-if="!data" :kind="error ? 'error' : 'loading'" :text="error" @retry="load" />
    <StateBlock v-else-if="!data.items.length" kind="empty" icon="pi-images" title="Chưa có bộ ảnh nào" text="Một bộ ảnh gồm các ảnh đã khoanh sẵn thứ cần nhận ra, dùng để dạy và chấm điểm model AI." />
    <div v-else class="table-scroll"><table class="table stack">
      <thead><tr><th>Tên</th><th>Cần khoanh</th><th class="numeric">Số ảnh</th><th class="numeric">Đã duyệt</th><th class="numeric">Nguồn</th><th class="numeric">Dung lượng</th><th>Ngày tạo</th></tr></thead>
      <tbody><tr v-for="item in data.items" :key="item.id">
        <td data-label="Tên"><RouterLink class="link" :to="`/datasets/${item.id}`">{{ item.name }}</RouterLink></td>
        <td data-label="Cần khoanh">{{ classesText(item.classes) }}</td>
        <td class="numeric" data-label="Số ảnh">{{ item.counts.all }}</td><td class="numeric" data-label="Đã duyệt">{{ item.counts.approved }}</td>
        <td class="numeric" data-label="Nguồn">{{ item.counts.sources }}</td><td class="numeric" data-label="Dung lượng">{{ formatBytes(item.counts.sizeBytes) }}</td>
        <td data-label="Ngày tạo">{{ formatDateTime(item.createdAt) }}, {{ item.createdBy }}</td>
      </tr></tbody>
    </table></div>
  </div>
  <DatasetForm v-if="adding" @close="adding = false" @saved="router.push(`/datasets/${$event.id}`)" />
</template>
