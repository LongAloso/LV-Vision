<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { confirmDanger, toast, toastError } from '../../../core/feedback';
import ModalDialog from '../../../ui/ModalDialog.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import type { Pairing, Phone, PhoneList, Wanted } from '../domain/phones';
import { endedText, timeLeft, usageWarning, wantedText } from '../domain/phones';

const url = '/notificationservice/phones';
const state = ref<'loading' | 'ready' | 'error'>('loading');
const error = ref(''); const formError = ref(''); const busy = ref(false);
const data = ref<PhoneList | null>(null);
const editing = ref<Phone | 'new' | null>(null);
const pairing = ref<Pairing | null>(null); const now = ref(Date.now());
const draft = reactive({ name: '', minSeverity: 'CRITICAL' as Wanted, withPhoto: true });
const warning = computed(() => data.value ? usageWarning(data.value.usage.sent, data.value.usage.limit) : '');
let timer = 0;

async function load() {
  try { data.value = (await http.get<PhoneList>(url)).data; state.value = 'ready'; }
  catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
function open(phone: Phone | 'new') {
  editing.value = phone; formError.value = ''; pairing.value = null;
  Object.assign(draft, phone === 'new' ? { name: '', minSeverity: 'CRITICAL', withPhoto: true }
    : { name: phone.name, minSeverity: phone.minSeverity, withPhoto: phone.withPhoto });
}
async function save() {
  busy.value = true; formError.value = '';
  try {
    if (editing.value === 'new') {
      pairing.value = (await http.post<Pairing>(`${url}/pairing`, draft)).data;
      now.value = Date.now(); window.clearTimeout(timer); timer = window.setTimeout(follow, 1000);
    } else if (editing.value) {
      await http.patch(`${url}/${editing.value.id}`, draft);
      toast(`Đã lưu ${draft.name}.`); editing.value = null; await load();
    }
  } catch (cause) { formError.value = errorText(cause); }
  finally { busy.value = false; }
}
/** Ask until the code was used or can no longer be used. */
async function follow() {
  now.value = Date.now();
  try {
    const found = (await http.get<Pairing>(`${url}/pairing`)).data;
    if (!pairing.value) return;
    pairing.value = found;
    if (found.state === 'PAIRED') { toast(`Đã ghép điện thoại của ${found.name}.`); pairing.value = null; editing.value = null; await load(); return; }
    if (found.state !== 'WAITING') return;
  } catch { /* asked again below */ }
  if (pairing.value) timer = window.setTimeout(follow, 1000);
}
function close() {
  window.clearTimeout(timer);
  if (pairing.value?.state === 'WAITING') http.delete(`${url}/pairing`).catch(() => undefined);
  pairing.value = null; editing.value = null;
}
async function tryOut(phone: Phone) {
  busy.value = true;
  try { await http.post(`${url}/${phone.id}/test`); toast(`Đang gửi tin thử cho ${phone.name}. Hãy xem điện thoại.`); window.setTimeout(load, 5000); }
  catch (cause) { toastError(cause); }
  finally { busy.value = false; }
}
async function remove(phone: Phone) {
  if (!await confirmDanger({ title: `Xóa ${phone.name}?`, body: 'Người này không nhận tin nữa. Ảnh đã gửi vẫn còn trong Zalo của họ. Muốn nhận lại thì phải ghép lại từ đầu.', action: 'Xóa người nhận' })) return;
  try { await http.delete(`${url}/${phone.id}`); toast(`Đã xóa ${phone.name}.`); await load(); }
  catch (cause) { toastError(cause); }
}
onMounted(load);
onUnmounted(close);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-mobile" aria-hidden="true" />Nhận tin trên điện thoại<small v-if="data">({{ data.people.length }})</small></h1><p>Cảnh báo được gửi qua Zalo, không cần mở trang này.</p></div>
    <div v-if="data" class="page-actions">
      <span class="muted small">Tháng này: {{ data.usage.sent.toLocaleString('vi-VN') }}/{{ data.usage.limit.toLocaleString('vi-VN') }} tin</span>
      <button type="button" class="btn primary" :disabled="!data.bot.ready" @click="open('new')"><i class="pi pi-plus" />Thêm người nhận</button>
    </div>
  </section>
  <div class="card">
    <StateBlock v-if="state !== 'ready' || !data" :kind="state === 'error' ? 'error' : 'loading'" :text="error" @retry="load" />
    <template v-else>
      <div v-if="!data.bot.ready" class="notice warning" role="status"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><div>
        <strong>{{ data.bot.problem }}</strong> {{ data.bot.setup ? 'Chưa gửi được tin ra điện thoại.' : 'Hệ thống tự gửi lại khi kết nối được.' }}
        <ol v-if="data.bot.setup">
          <li>Trong Zalo, tìm <b>Zalo Bot Manager</b>, chọn <b>Tạo bot</b> và đặt tên bắt đầu bằng “Bot”.</li>
          <li>Zalo gửi cho bạn một mã bí mật. Trên máy chủ, điền mã đó vào dòng <code>ZALO_BOT_TOKEN=</code> trong file <code>.env</code>. Đừng gửi mã này cho ai.</li>
          <li>Nạp lại dịch vụ thông báo bằng lệnh trong <code>NotificationService/README.md</code>, rồi mở lại trang này.</li>
        </ol></div></div>
      <div v-if="warning" class="notice warning" role="status"><i class="pi pi-exclamation-triangle" aria-hidden="true" /><div>{{ warning }}</div></div>
      <StateBlock v-if="!data.people.length" kind="empty" icon="pi-mobile" title="Chưa có ai nhận tin" text="Khi có người ngã, nằm bất động hoặc camera mất kết nối, chưa điện thoại nào được báo." />
      <table v-else class="table stack">
        <thead><tr><th>Người nhận</th><th>Nhận cảnh báo</th><th>Ảnh</th><th>Trạng thái</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
        <tbody><tr v-for="phone in data.people" :key="phone.id">
          <td data-label="Người nhận"><strong>{{ phone.name }}</strong></td>
          <td data-label="Nhận cảnh báo">{{ wantedText[phone.minSeverity] }}</td>
          <td data-label="Ảnh">{{ phone.withPhoto ? 'Có kèm ảnh' : 'Chỉ chữ' }}</td>
          <td data-label="Trạng thái"><div><StatusPill :tone="phone.problem ? 'critical' : 'ok'" :text="phone.problem ? 'Có lỗi' : 'Bình thường'" /><span v-if="phone.problem" class="muted small problem">{{ phone.problem }}</span></div></td>
          <td><div class="row-actions">
            <button type="button" class="btn small" :disabled="busy || !data.bot.ready" @click="tryOut(phone)">Gửi thử</button>
            <button type="button" class="btn small" @click="open(phone)">Sửa</button>
            <button type="button" class="btn small danger" @click="remove(phone)">Xóa</button>
          </div></td>
        </tr></tbody>
      </table>
    </template>
  </div>

  <ModalDialog v-if="editing" :title="editing === 'new' ? 'Thêm người nhận' : `Sửa ${editing.name}`" @close="close">
    <form v-if="!pairing" id="phone-form" class="form" autocomplete="off" @submit.prevent="save">
      <label class="field">Tên người nhận<input v-model.trim="draft.name" class="input" maxlength="80" placeholder="Ví dụ: Mẹ" required /></label>
      <fieldset><legend>Nhận cảnh báo nào</legend>
        <label class="pick"><input v-model="draft.minSeverity" type="radio" value="CRITICAL" /><span><strong>{{ wantedText.CRITICAL }}</strong><small>Có người ngã, nằm bất động</small></span></label>
        <label class="pick"><input v-model="draft.minSeverity" type="radio" value="WARNING" /><span><strong>{{ wantedText.WARNING }}</strong><small>Thêm cả ngồi và vào vùng cấm. Có thể rất nhiều tin mỗi ngày</small></span></label>
        <p class="muted small">Camera mất kết nối quá 5 phút thì ai cũng được báo.</p>
      </fieldset>
      <label class="pick"><input v-model="draft.withPhoto" type="checkbox" /><span><strong>Kèm ảnh lúc xảy ra</strong><small>Ảnh nằm trên máy chủ Zalo và trong điện thoại người nhận. Xóa cảnh báo ở đây không xóa được ảnh ở đó</small></span></label>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <div v-else-if="pairing.state === 'WAITING'" class="form pair">
      <p>Trên điện thoại của <strong>{{ draft.name }}</strong>, mở Zalo, tìm <strong>{{ data?.bot.name }}</strong> và nhắn đúng 6 số này:</p>
      <output class="code" aria-label="Mã ghép">{{ pairing.code }}</output>
      <p class="muted" role="status"><i class="pi pi-spinner pi-spin" aria-hidden="true" /> Đang chờ tin nhắn. Mã còn dùng được {{ timeLeft(pairing.until!, now) }}.</p>
      <div v-if="pairing.problem" class="notice warning" role="alert"><div>{{ pairing.problem }} Hệ thống đang thử lại.</div></div>
    </div>
    <div v-else class="notice warning" role="alert"><div>{{ endedText[pairing.state] }}</div></div>
    <template #footer>
      <button type="button" class="btn" @click="close">Hủy</button>
      <button v-if="!pairing" form="phone-form" class="btn primary" :disabled="busy">{{ editing === 'new' ? 'Tạo mã ghép' : 'Lưu' }}</button>
      <button v-else-if="pairing.state !== 'WAITING'" type="button" class="btn primary" :disabled="busy" @click="save">Tạo mã mới</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.page-actions { display: flex; align-items: center; gap: 12px; }
.form { display: grid; gap: 10px; }
.card > .notice { margin: 10px 12px; }
.notice ol { margin: 6px 0 0; padding-left: 20px; } .notice li { margin: 3px 0; }
.form .notice { margin: 0; }
.problem { display: block; margin-top: 3px; }
fieldset { display: grid; gap: 6px; margin: 0; padding: 8px 12px 10px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
legend { padding: 0 4px; font-size: .9rem; font-weight: 700; }
.pick { display: flex; align-items: flex-start; gap: 9px; cursor: pointer; }
.pick input { margin-top: 4px; accent-color: var(--brand); }
.pick span { display: grid; } .pick small { color: var(--slate); }
.pair { justify-items: center; text-align: center; }
.code { padding: 10px 22px; border: 1px solid var(--line-strong); border-radius: var(--radius); background: var(--surface-2); font: 700 2rem var(--mono); letter-spacing: .22em; }
</style>
