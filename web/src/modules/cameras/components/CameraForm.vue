<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import type { Camera } from '../../../core/api/types';
import { toast } from '../../../core/feedback';
import { isRunning, loadFleet, startCamera, stopCamera } from '../../../core/stores/fleet';
import { places } from '../../../core/stores/places';
import ModalDialog from '../../../ui/ModalDialog.vue';
import { buildRtspUrl, cameraBrands, hostProblem } from '../domain/rtsp';
import ConnectionCheck from './ConnectionCheck.vue';

const props = defineProps<{ camera: Camera | null; editConnection?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const router = useRouter();

const saved = ref<Camera | null>(props.camera);
const step = ref<'details' | 'connection' | 'check'>(props.editConnection || !props.camera ? 'connection' : 'details');
const changeConnection = ref(!props.camera || !!props.editConnection);
const details = reactive({ name: props.camera?.name || '', placeId: props.camera?.placeId || '', targetFps: props.camera?.targetFps || 5 });
const connection = reactive({ brandId: 'ezviz', host: '', port: 554, user: 'admin', secret: '', path: '/ch1/main', pasted: '' });
const usePasted = ref(false); const showSecret = ref(false); const tried = ref(false);
const busy = ref(false); const error = ref(''); const connected = ref<boolean | null>(null);

const isNew = computed(() => !props.camera);
const brand = computed(() => cameraBrands.find(item => item.id === connection.brandId)!);
watch(brand, value => { connection.user = value.user; connection.path = value.path; });
const problems = computed((): Record<string, string> => {
  if (usePasted.value) return { pasted: /^rtsps?:\/\/\S+$/.test(connection.pasted.trim()) ? '' : 'Đường dẫn phải bắt đầu bằng rtsp:// và không có dấu cách.' };
  return {
    host: hostProblem(connection.host),
    port: connection.port >= 1 && connection.port <= 65535 ? '' : 'Cổng là số từ 1 đến 65535.',
    secret: connection.brandId !== 'other' && !connection.secret ? `Hãy nhập ${brand.value.secretLabel.toLowerCase()}.` : '',
    user: connection.brandId === 'tapo' && !connection.user ? 'Hãy nhập tên tài khoản camera.' : '',
  };
});
const problem = (key: string) => tried.value ? problems.value[key] || '' : '';
const rtspUrl = () => usePasted.value ? connection.pasted.trim() : buildRtspUrl(connection);
const title = computed(() => step.value === 'check' ? 'Kiểm tra kết nối' : isNew.value ? 'Thêm camera' : `Sửa ${props.camera?.name}`);

async function save() {
  tried.value = true; error.value = '';
  if (!details.name.trim()) return;
  if (changeConnection.value && Object.values(problems.value).some(Boolean)) return;
  busy.value = true;
  const body = { name: details.name.trim(), placeId: details.placeId || null, targetFps: Number(details.targetFps) };
  try {
    if (!saved.value) {
      saved.value = (await http.post<Camera>('/cameraservice/cameras', { ...body, rtspUrl: rtspUrl() })).data;
      await loadFleet();
      step.value = 'check';
      return;
    }
    const id = saved.value.id;
    // The worker reads the address and speed only when it starts.
    const restart = isRunning(id) && (changeConnection.value || body.targetFps !== saved.value.targetFps);
    if (restart) await stopCamera(id);
    try {
      saved.value = (await http.patch<Camera>(`/cameraservice/cameras/${id}`,
        { ...body, ...(changeConnection.value ? { rtspUrl: rtspUrl() } : {}) })).data;
    } catch (cause) { if (restart) await startCamera(id); throw cause; }
    if (changeConnection.value) { await loadFleet(); connected.value = null; step.value = 'check'; return; }
    if (restart) await startCamera(id); else await loadFleet();
    toast('Đã lưu thay đổi.');
    emit('close');
  } catch (cause) { error.value = errorText(cause); }
  finally { busy.value = false; }
}
function fixConnection() { changeConnection.value = true; step.value = 'connection'; connected.value = null; }
function drawZones() { router.push({ path: '/scenarios', query: { cameraId: saved.value!.id } }); }
</script>

<template>
  <ModalDialog :title="title" @close="emit('close')">
    <ConnectionCheck v-if="step === 'check' && saved" :camera="saved" :secret-label="usePasted ? 'Mật khẩu trong đường dẫn' : brand.secretLabel" @result="connected = $event" />

    <form v-else id="camera-form" class="form" novalidate @submit.prevent="save">
      <label class="field">Tên camera<input v-model="details.name" class="input" maxlength="160" placeholder="Ví dụ: Lối đi kho A" required /><span v-if="tried && !details.name.trim()" class="problem">Hãy đặt tên để dễ nhận ra camera.</span></label>

      <template v-if="changeConnection">
        <div class="segmented"><button type="button" :aria-pressed="!usePasted" @click="usePasted = false">Điền từng ô</button><button type="button" :aria-pressed="usePasted" @click="usePasted = true">Dán đường dẫn có sẵn</button></div>
        <label v-if="usePasted" class="field">Đường dẫn RTSP<input v-model="connection.pasted" class="input" type="password" autocomplete="off" placeholder="rtsp://…" /><span class="hint">Được che lại vì đường dẫn thường chứa mật khẩu camera.</span><span v-if="problem('pasted')" class="problem">{{ problem('pasted') }}</span></label>
        <template v-else>
          <label class="field">Hãng camera<select v-model="connection.brandId" class="input"><option v-for="item in cameraBrands" :key="item.id" :value="item.id">{{ item.name }}</option></select></label>
          <label class="field">Địa chỉ IP của camera<input v-model="connection.host" class="input" inputmode="decimal" autocomplete="off" placeholder="192.168.1.50" />
            <span class="hint">Xem trong ứng dụng của camera ở mục thông tin mạng, hoặc trong trang quản lý router.</span><span v-if="problem('host')" class="problem">{{ problem('host') }}</span></label>
          <label v-if="!brand.userLocked" class="field">Tên tài khoản camera<input v-model="connection.user" class="input" autocomplete="off" autocapitalize="none" /><span v-if="problem('user')" class="problem">{{ problem('user') }}</span></label>
          <div class="field"><label for="camera-secret">{{ brand.secretLabel }}</label>
            <div class="secret"><input id="camera-secret" v-model="connection.secret" class="input" :type="showSecret ? 'text' : 'password'" autocomplete="new-password" autocapitalize="none" /><button type="button" class="icon-btn" :aria-label="showSecret ? 'Ẩn' : 'Hiện'" @click="showSecret = !showSecret"><i class="pi" :class="showSecret ? 'pi-eye-slash' : 'pi-eye'" /></button></div>
            <span class="hint">{{ brand.secretHint }}</span><span v-if="problem('secret')" class="problem">{{ problem('secret') }}</span></div>
          <details :open="connection.brandId === 'other' || !!problem('port')"><summary>Cổng và đường dẫn luồng</summary>
            <div class="pair"><label class="field">Cổng RTSP<input v-model.number="connection.port" class="input" type="number" min="1" max="65535" /><span v-if="problem('port')" class="problem">{{ problem('port') }}</span></label>
              <label class="field">Đường dẫn luồng<input v-model="connection.path" class="input" autocomplete="off" placeholder="/stream1" /></label></div>
            <p class="muted small">Đã điền theo mặc định của hãng. Chỉ đổi khi tài liệu của camera ghi khác.</p>
          </details>
        </template>
      </template>
      <div v-else class="keep"><span><strong>Thông tin kết nối</strong><small class="muted">Đang giữ nguyên. Địa chỉ cũ không hiện lại vì có chứa mật khẩu.</small></span><button type="button" class="btn small" @click="changeConnection = true">Đổi kết nối</button></div>

      <div class="pair">
        <label class="field">Địa điểm<select v-model="details.placeId" class="input"><option value="">Chưa chọn</option><option v-for="place in places" :key="place.id" :value="place.id">{{ place.name }}</option></select></label>
        <label class="field">Số hình phân tích mỗi giây<select v-model.number="details.targetFps" class="input"><option v-for="n in [5, 6, 7, 8, 9, 10]" :key="n" :value="n">{{ n }}{{ n === 5 ? ' (nhẹ máy)' : n === 10 ? ' (bắt nhanh nhất)' : '' }}</option></select></label>
      </div>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }}</div></div>
    </form>

    <template #footer>
      <template v-if="step === 'check'">
        <button type="button" class="btn" @click="emit('close')">{{ connected ? 'Xong' : 'Để sau' }}</button>
        <button v-if="connected" type="button" class="btn primary" @click="drawZones"><i class="pi pi-pencil" />Vẽ vùng giám sát</button>
        <button v-else type="button" class="btn primary" :disabled="connected === null" @click="fixConnection">Sửa thông tin kết nối</button>
      </template>
      <template v-else>
        <button type="button" class="btn" @click="emit('close')">Hủy</button>
        <button form="camera-form" class="btn primary" :disabled="busy">{{ busy ? 'Đang lưu…' : changeConnection ? 'Lưu và thử kết nối' : 'Lưu thay đổi' }}</button>
      </template>
    </template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 10px; }
.segmented { justify-self: start; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.problem { color: var(--critical); font-weight: 600; font-size: .87rem; }
.secret { position: relative; }
.secret .input { padding-right: 48px; }
.secret .icon-btn { position: absolute; top: 1px; right: 1px; }
.keep { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px; border-radius: var(--radius-sm); background: var(--surface-2); }
.keep small { display: block; }
details summary { cursor: pointer; font-weight: 700; font-size: .9rem; margin-bottom: 10px; }
details p { margin-top: 8px; }
.notice { margin: 0; }
@media (max-width: 480px) { .pair { grid-template-columns: 1fr; } }
</style>
