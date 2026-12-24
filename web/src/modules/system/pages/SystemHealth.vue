<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Camera, Health } from '../../../core/api/types';
import { can } from '../../../core/auth/session';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import { formatBytes, formatTime } from '../../../core/labels';
import { cameraStatus } from '../../../core/stores/fleet';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import { loadLevel, outsideState, queueName, serviceInfo } from '../domain/services';

const health = ref<Health | null>(null); const error = ref(''); const busy = ref(''); const updatedAt = ref('');
const broken = computed(() => health.value?.services.filter(item => item.status !== 'OK') || []);
const outside = computed(() => health.value ? outsideState(health.value.outside) : null);
const resources = computed(() => health.value ? [
  { name: 'Bộ xử lý (CPU)', percent: health.value.resources.cpuPercent },
  { name: 'Bộ nhớ (RAM)', percent: health.value.resources.memoryPercent },
  { name: 'Ổ đĩa', percent: health.value.resources.diskPercent },
] : []);
let timer = 0; let stopped = false;
async function load() {
  try { health.value = (await http.get<Health>('/systemservice/system/health')).data; error.value = ''; updatedAt.value = new Date().toISOString(); }
  catch (cause) { error.value = errorText(cause); }
}
async function poll() {
  if (!document.hidden) await load();
  if (!stopped) timer = window.setTimeout(poll, 5000);
}
async function resetReference(camera: Camera) {
  if (!await confirmDanger({ title: `Đặt lại ảnh tham chiếu của ${camera.name}?`, action: 'Đặt lại', body: 'Ảnh tham chiếu hiện tại sẽ bị xóa. Chỉ làm khi camera đã đổi góc nhìn.' })) return;
  busy.value = camera.id;
  try { await http.post(`/cameraservice/cameras/${camera.id}/reset-reference`); toast('Đã đặt lại ảnh tham chiếu.'); await load(); }
  catch (cause) { toastError(cause); }
  finally { busy.value = ''; }
}
onMounted(poll);
onUnmounted(() => { stopped = true; window.clearTimeout(timer); });
</script>

<template>
  <section class="page-head"><div><h1><i class="pi pi-server" aria-hidden="true" />Dịch vụ và máy chủ</h1><p v-if="updatedAt">Tự cập nhật mỗi 5 giây, lần cuối lúc <span class="num">{{ formatTime(updatedAt) }}</span>.</p></div>
    <div class="page-actions"><button type="button" class="btn" @click="load"><i class="pi pi-refresh" />Cập nhật ngay</button></div></section>
  <div v-if="error && health" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }} Thông tin bên dưới là của lần cập nhật trước.</div></div>
  <div v-if="!health" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load" /></div>
  <template v-else>
    <div v-if="broken.length" class="notice critical" role="alert"><i class="pi pi-exclamation-triangle" /><div><strong>{{ broken.length }} dịch vụ đang lỗi.</strong> <span v-for="item in broken" :key="item.name">{{ serviceInfo(item.name).name }}: {{ serviceInfo(item.name).impact }} </span></div></div>
    <div v-else class="notice good"><i class="pi pi-check-circle" /><div>Tất cả {{ health.services.length }} dịch vụ đang chạy bình thường.</div></div>
    <div class="columns">
      <section class="card"><div class="card-head"><h2>Dịch vụ</h2></div>
        <table class="table"><thead><tr><th>Dịch vụ</th><th>Trạng thái</th><th class="numeric">Phản hồi</th></tr></thead>
          <tbody><tr v-for="item in health.services" :key="item.name"><td><strong>{{ serviceInfo(item.name).name }}</strong><br /><span class="muted small">{{ item.status === 'OK' ? item.name : `${item.name}: ${item.detail}` }}</span></td><td><StatusPill :tone="item.status === 'OK' ? 'ok' : 'critical'" :text="item.status === 'OK' ? 'Bình thường' : 'Lỗi'" /></td><td class="numeric">{{ item.latencyMs === null ? '' : `${Math.round(item.latencyMs)} ms` }}</td></tr></tbody></table></section>
      <div>
        <section class="card"><div class="card-head"><h2>Máy chủ</h2></div>
          <div class="card-body meters"><div v-for="item in resources" :key="item.name"><div class="line"><strong>{{ item.name }}</strong><span class="num">{{ item.percent.toLocaleString('vi-VN', { maximumFractionDigits: 1 }) }}% <span class="muted">{{ loadLevel(item.percent).text }}</span></span></div><div class="track" aria-hidden="true"><span :class="loadLevel(item.percent).tone" :style="{ width: `${Math.min(100, item.percent)}%` }" /></div></div>
            <p class="muted small">Chưa đo được card đồ họa (GPU). AI đang chạy bằng CPU.</p></div></section>
        <section v-if="outside" class="card"><div class="card-head"><h2>Báo khi máy này tắt</h2><StatusPill :tone="outside.tone" :text="outside.text" /></div>
          <div class="card-body"><p v-if="outside.detail">{{ outside.detail }}</p>
            <p class="muted small">Một dịch vụ bên ngoài gửi email khi không thấy máy này trong khoảng 10 phút.<template v-if="health.outside.lastSentAt"> Lần báo gần nhất lúc <span class="num">{{ formatTime(health.outside.lastSentAt) }}</span>.</template></p></div></section>
        <section class="card"><div class="card-head"><h2>Lưu ảnh và clip</h2></div>
          <dl class="card-body facts"><div><dt>Đang dùng</dt><dd>{{ formatBytes(health.storage.usedBytes) }}</dd></div><div><dt>Ổ đĩa còn trống</dt><dd>{{ formatBytes(health.storage.freeBytes) }}</dd></div><div><dt>Mục tiêu lưu</dt><dd>{{ health.storage.retentionDays }} ngày</dd></div><div><dt>Ước tính cho 30 ngày</dt><dd>{{ health.storage.estimated30DayBytes === null ? 'Chưa đủ dữ liệu' : formatBytes(health.storage.estimated30DayBytes) }}</dd></div><div><dt>Tự xóa dữ liệu cũ</dt><dd>{{ health.storage.cleanupEnabled ? 'Đang bật' : 'Đang tắt' }}</dd></div><div v-if="health.storage.expiredFiles"><dt>Đã quá {{ health.storage.retentionDays }} ngày</dt><dd>{{ health.storage.expiredFiles }} ảnh và clip ({{ formatBytes(health.storage.expiredBytes || 0) }})</dd></div></dl></section>
      </div>
    </div>
    <section class="card"><div class="card-head"><h2>Camera</h2><RouterLink class="link" to="/camera-management">Quản lý camera</RouterLink></div>
      <StateBlock v-if="!health.cameras.length" kind="empty" icon="pi-camera" title="Chưa có camera" />
      <div v-else class="table-scroll"><table class="table stack"><thead><tr><th>Camera</th><th>Tình trạng</th><th class="numeric">Khung hình mỗi giây</th><th class="numeric">Thời gian xử lý</th><th>Bộ xử lý AI</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
        <tbody><tr v-for="camera in health.cameras" :key="camera.id"><td data-label="Camera"><span><strong>{{ camera.name }}</strong><br /><span class="muted small">{{ camera.placeName || 'Chưa có địa điểm' }}</span></span></td><td data-label="Tình trạng"><StatusPill v-bind="cameraStatus(camera.id)" /></td>
          <td class="numeric" data-label="Khung hình mỗi giây">{{ camera.fps.toFixed(1) }} / {{ camera.targetFps }}</td><td class="numeric" data-label="Thời gian xử lý"><span title="Mức thường gặp và mức chậm nhất trong 95% số khung hình">{{ camera.p50Ms.toFixed(0) }} đến {{ camera.p95Ms.toFixed(0) }} ms</span></td><td data-label="Bộ xử lý AI"><code>{{ camera.workerId || 'Chưa có' }}</code></td>
          <td><button v-if="can('Camera.Manage')" type="button" class="btn small" :disabled="busy === camera.id" @click="resetReference(camera)">Đặt lại ảnh tham chiếu</button></td></tr></tbody></table></div></section>
    <details class="card tech"><summary>Thông tin cho kỹ thuật</summary><div class="card-body">
      <h3>Hàng đợi Redis</h3><p class="muted small">Số tin đang lưu trong mỗi hàng, không phải số tin còn chờ xử lý.</p>
      <dl class="facts"><div v-for="item in health.redisQueues" :key="item.name"><dt>{{ queueName(item.name) }} <code>{{ item.name }}</code></dt><dd class="num">{{ item.length ?? 'Không rõ' }}</dd></div></dl>
      <h3>Luồng xử lý</h3><p>{{ health.workers.length }} luồng đang chạy.</p>
      <h3>Thiết bị PLC</h3><p>{{ health.plcDevices.length ? `${health.plcDevices.length} thiết bị` : 'Chưa kết nối thiết bị nào. Phần này nằm trong giai đoạn 4 của lộ trình.' }}</p>
    </div></details>
  </template>
</template>

<style scoped>
.notice.good { background: var(--brand-tint); border-color: var(--brand); color: var(--brand-text); }
.columns { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 10px; align-items: start; margin-bottom: 8px; }
.meters { display: grid; gap: 10px; }
.line { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 6px; }
.track { height: 8px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
.track span { display: block; height: 100%; border-radius: 4px; background: var(--chart); }
.track .warning { background: var(--warning-mark); } .track .critical { background: var(--critical); }
.facts { display: grid; gap: 8px; margin: 0; } .facts div { display: flex; justify-content: space-between; gap: 10px; }
dt { color: var(--slate); } dd { margin: 0; font-weight: 700; text-align: right; }
.tech summary { padding: 10px 12px; font-weight: 700; cursor: pointer; }
.tech .card-body { display: grid; gap: 8px; padding-top: 0; } .tech h3:not(:first-child) { margin-top: 12px; }
</style>
