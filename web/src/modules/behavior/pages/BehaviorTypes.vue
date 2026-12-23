<script setup lang="ts">
import { onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Behavior, Page } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { severityLabel } from '../../../core/labels';
import PaginationBar from '../../../ui/PaginationBar.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import BehaviorForm from '../components/BehaviorForm.vue';
import BehaviorHistory from '../components/BehaviorHistory.vue';

const pageSize = 10;
const rows = ref<Behavior[]>([]); const total = ref(0); const page = ref(1);
const state = ref<'loading' | 'ready' | 'error'>('loading'); const error = ref('');
const filters = reactive({ q: '', isActive: '' });
const editing = ref<Behavior | 'new' | null>(null); const history = ref<Behavior | null>(null); const busy = ref('');
const activeOptions = [['', 'Tất cả'], ['true', 'Đang bật'], ['false', 'Đã tắt']];

async function load() {
  const params = new URLSearchParams({ page: String(page.value), pageSize: String(pageSize) });
  if (filters.q.trim()) params.set('q', filters.q.trim());
  if (filters.isActive) params.set('isActive', filters.isActive);
  try {
    const { data } = await http.get<Page<Behavior>>(`/alertservice/behaviors?${params}`);
    rows.value = data.items; total.value = data.total; state.value = 'ready';
  } catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
async function run(item: Behavior, request: () => Promise<unknown>, done: string) {
  busy.value = item.id;
  try { await request(); toast(done); await load(); } catch (cause) { toastError(cause); } finally { busy.value = ''; }
}
const clone = (item: Behavior) => run(item, () => http.post(`/alertservice/behaviors/${item.id}/clone`), `Đã nhân bản ${item.nameVi}.`);
async function deactivate(item: Behavior) {
  const yes = await confirmDanger({ title: `Tắt ${item.nameVi}?`, action: 'Tắt hành vi',
    body: `Phiên bản ${item.version} sẽ ngừng dùng. Nếu không còn phiên bản nào bật, hệ thống sẽ không tạo cảnh báo mới cho hành vi này. Bạn có thể bật lại bằng cách sửa và lưu phiên bản mới.` });
  if (yes) await run(item, () => http.delete(`/alertservice/behaviors/${item.id}`), `Đã tắt ${item.nameVi}.`);
}
let typing = 0;
watch(filters, () => { window.clearTimeout(typing); typing = window.setTimeout(() => { page.value = 1; load(); }, 300); });
onMounted(load);
onUnmounted(() => window.clearTimeout(typing));
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-list" aria-hidden="true" />Danh sách hành vi<small v-if="state === 'ready'">({{ total }})</small></h1><p>Các hành vi hệ thống có thể cảnh báo, cùng mức độ và tham số của từng loại.</p></div>
    <div v-if="can('Behavior.Manage')" class="page-actions"><button type="button" class="btn primary" @click="editing = 'new'"><i class="pi pi-plus" />Thêm hành vi</button></div></section>
  <div class="card">
    <div class="bar"><div class="search"><i class="pi pi-search" aria-hidden="true" /><input v-model="filters.q" class="input" type="search" aria-label="Tìm hành vi" placeholder="Tìm theo tên hoặc mã" /></div>
      <div class="segmented" role="group" aria-label="Lọc theo trạng thái"><button v-for="[value, text] in activeOptions" :key="value" type="button" :aria-pressed="filters.isActive === value" @click="filters.isActive = value">{{ text }}</button></div></div>
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <StateBlock v-else-if="!rows.length" kind="empty" icon="pi-list" :title="filters.q || filters.isActive ? 'Không có hành vi nào khớp' : 'Chưa có hành vi nào'" />
    <template v-else>
      <div class="table-scroll"><table class="table stack">
        <thead><tr><th>Mã</th><th>Tên</th><th>Trạng thái</th><th>Mức độ</th><th>Loại vùng</th><th>Mẫu phát hiện</th><th>Phiên bản</th><th>Nguồn</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
        <tbody><tr v-for="item in rows" :key="item.id">
          <td data-label="Mã"><code>{{ item.code }}</code></td>
          <td data-label="Tên"><span><strong>{{ item.nameVi }}</strong> <span class="muted small">{{ item.nameEn }}</span></span></td>
          <td data-label="Trạng thái"><StatusPill :tone="item.isActive ? 'ok' : 'muted'" :text="item.isActive ? 'Đang bật' : 'Đã tắt'" /></td>
          <td data-label="Mức độ"><StatusPill v-bind="severityLabel(item.severity)" /></td>
          <td data-label="Loại vùng">{{ item.zoneType }}</td><td data-label="Mẫu phát hiện">{{ item.detectTemplate }}</td><td data-label="Phiên bản">{{ item.version }}</td><td data-label="Nguồn">{{ item.isSystem ? 'Có sẵn' : 'Tự thêm' }}</td>
          <td><div class="row-actions">
            <button v-if="can('Behavior.Manage')" type="button" class="btn small" @click="editing = item">Sửa</button>
            <button type="button" class="btn small" @click="history = item">Lịch sử</button>
            <button v-if="can('Behavior.Manage')" type="button" class="btn small" :disabled="busy === item.id" @click="clone(item)">Nhân bản</button>
            <button v-if="item.isActive && can('Behavior.Manage')" type="button" class="btn small danger" :disabled="busy === item.id" @click="deactivate(item)">Tắt</button>
          </div></td>
        </tr></tbody>
      </table></div>
      <PaginationBar :page="page" :page-size="pageSize" :total="total" @change="page = $event; load()" />
    </template>
  </div>
  <p class="muted small note">Hiện bộ phát hiện AI nhận ra hai hành vi: người đang ngồi và vào vùng cấm. Hành vi bạn thêm sẽ có trong danh mục nhưng chưa tạo cảnh báo cho tới khi có bộ phát hiện tương ứng.</p>
  <BehaviorForm v-if="editing" :behavior="editing === 'new' ? null : editing" @close="editing = null" @saved="editing = null; load()" />
  <BehaviorHistory v-if="history" :behavior="history" @close="history = null" />
</template>

<style scoped>
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 6px; border-bottom: 1px solid var(--line); }
.note { margin-top: 8px; }
</style>
