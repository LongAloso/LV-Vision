<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { can, session } from '../../../core/auth/session';
import { toast } from '../../../core/feedback';
import { plain } from '../../../layout/navigation';
import ModalDialog from '../../../ui/ModalDialog.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import { accountError, isSame, passwordProblem, passwordRules, summary } from '../domain/access';
import type { Account, Role } from '../domain/types';

const state = ref<'loading' | 'ready' | 'error'>('loading');
const error = ref(''); const formError = ref(''); const busy = ref(false); const search = ref('');
const users = ref<Account[]>([]); const roles = ref<Role[]>([]);
const editing = ref<Account | 'new' | null>(null); const locking = ref<Account | null>(null);
const draft = reactive({ userName: '', fullName: '', email: '', phone: '', roles: [] as string[], password: '' });
const myPassword = ref('');
const manage = computed(() => can('Users.Manage'));
const isMe = (user: Account) => isSame(user.id, session.user?.userId);
const editsMe = computed(() => !!editing.value && editing.value !== 'new' && isMe(editing.value));
const shown = computed(() => { const text = plain(search.value.trim()); return users.value.filter(user => plain(`${user.userName} ${user.fullName} ${user.email}`).includes(text)); });

async function load() {
  state.value = 'loading';
  try {
    const [people, groups] = await Promise.all([
      http.get('/identityservice/api/users?pageSize=300&sortBy=userName'), http.get('/identityservice/api/roles?pageSize=300&sortBy=name')]);
    users.value = people.data.items; roles.value = groups.data.items; state.value = 'ready';
  } catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
function open(user: Account | 'new') {
  editing.value = user; formError.value = ''; myPassword.value = '';
  Object.assign(draft, user === 'new' ? { userName: '', fullName: '', email: '', phone: '', roles: [], password: '' }
    : { userName: user.userName, fullName: user.fullName, email: user.email, phone: user.phoneNumber || '', roles: [...user.roles], password: '' });
}
function askLock(user: Account) { locking.value = user; formError.value = ''; myPassword.value = ''; }
async function send(work: () => Promise<unknown>, done: string) {
  busy.value = true; formError.value = '';
  try { await work(); editing.value = locking.value = null; toast(done); await load(); }
  catch (cause) { formError.value = accountError(cause) || errorText(cause); }
  finally { busy.value = false; myPassword.value = ''; }
}
/** The service replaces the whole account, so what this screen does not show is sent back unchanged. */
const change = (user: Account, changes: object) => http.put(`/identityservice/api/users/${user.id}`, { ...user, ...changes },
  { headers: isMe(user) ? {} : { 'X-Reauth-Password': myPassword.value } });
function save() {
  const user = editing.value;
  if (!user) return;
  const problem = user === 'new' || draft.password ? passwordProblem(draft.password, draft.userName) : '';
  if (problem) { formError.value = `Mật khẩu tạm chưa đạt. ${problem}`; return; }
  const body = { fullName: draft.fullName.trim(), email: draft.email.trim(), phoneNumber: draft.phone.trim() || null, roles: draft.roles };
  if (user === 'new') {
    send(() => http.post('/identityservice/api/users', { ...body, userName: draft.userName.trim(), password: draft.password },
      { headers: { 'X-Reauth-Password': myPassword.value } }), `Đã thêm ${draft.userName.trim()}. Hãy đưa mật khẩu tạm cho người đó.`);
  } else send(() => change(user, draft.password ? { ...body, password: draft.password } : body), `Đã lưu ${user.userName}.`);
}
function switchLock() {
  const user = locking.value;
  if (user) send(() => change(user, { isActive: !user.isActive }), user.isActive ? `Đã khóa ${user.userName}.` : `Đã mở khóa ${user.userName}.`);
}
onMounted(load);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-users" aria-hidden="true" />Danh sách người dùng<small v-if="state === 'ready'">({{ users.length }})</small></h1><p>Mỗi người nên có một tài khoản riêng, để biết ai đã xử lý cảnh báo.</p></div>
    <div class="page-actions">
      <div class="search"><i class="pi pi-search" aria-hidden="true" /><input v-model="search" class="input" type="search" aria-label="Tìm người dùng" placeholder="Tìm tên, email" /></div>
      <button v-if="manage" type="button" class="btn primary" @click="open('new')"><i class="pi pi-plus" />Thêm người dùng</button>
    </div>
  </section>
  <div class="card">
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <StateBlock v-else-if="!shown.length" kind="empty" icon="pi-users" title="Không tìm thấy người dùng nào" />
    <table v-else class="table stack">
      <thead><tr><th>Tên đăng nhập</th><th>Họ tên</th><th>Email</th><th>Vai trò</th><th>Trạng thái</th><th v-if="manage"><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody><tr v-for="user in shown" :key="user.id">
        <td data-label="Tên đăng nhập"><strong>{{ user.userName }}</strong><span v-if="isMe(user)" class="muted"> (bạn)</span></td>
        <td data-label="Họ tên">{{ user.fullName }}</td>
        <td data-label="Email">{{ user.email }}</td>
        <td data-label="Vai trò">{{ user.roles.join(', ') || 'Chưa có' }}</td>
        <td data-label="Trạng thái"><StatusPill :tone="user.isActive ? 'ok' : 'muted'" :text="user.isActive ? 'Đang dùng' : 'Đã khóa'" /></td>
        <td v-if="manage"><div class="row-actions">
          <button type="button" class="btn small" @click="open(user)">Sửa</button>
          <button v-if="!isMe(user)" type="button" class="btn small" :class="{ danger: user.isActive }" @click="askLock(user)">{{ user.isActive ? 'Khóa' : 'Mở khóa' }}</button>
        </div></td>
      </tr></tbody>
    </table>
  </div>

  <ModalDialog v-if="editing" :title="editing === 'new' ? 'Thêm người dùng' : `Sửa ${editing.userName}`" @close="editing = null">
    <form id="user-form" class="form" autocomplete="off" @submit.prevent="save">
      <label v-if="editing === 'new'" class="field">Tên đăng nhập<input v-model="draft.userName" class="input" minlength="3" maxlength="50" autocapitalize="none" autocomplete="off" required /></label>
      <label class="field">Họ tên<input v-model="draft.fullName" class="input" minlength="2" maxlength="256" required /></label>
      <label class="field">Email<input v-model="draft.email" class="input" type="email" maxlength="256" required /></label>
      <label class="field">Điện thoại (không bắt buộc)<input v-model="draft.phone" class="input" type="tel" pattern="(\+|0)[1-9][0-9]{7,14}" title="Bắt đầu bằng 0 hoặc +84, không có khoảng trắng" /></label>
      <p v-if="editsMe" class="muted small">Đây là tài khoản của bạn nên không đổi được vai trò, để tránh tự mất quyền. Đổi mật khẩu ở menu tên của bạn, góc trên bên phải.</p>
      <template v-else>
        <fieldset><legend>Vai trò</legend>
          <label v-for="role in roles" :key="role.id" class="pick"><input v-model="draft.roles" type="checkbox" :value="role.name" /><span><strong>{{ role.name }}</strong><small>{{ summary(role.permissions) }}</small></span></label>
          <p v-if="!draft.roles.length" class="muted small">Chưa chọn vai trò thì người này đăng nhập được nhưng không xem được gì.</p>
        </fieldset>
        <label class="field">{{ editing === 'new' ? 'Mật khẩu tạm' : 'Đặt lại mật khẩu (để trống nếu không đổi)' }}<input v-model="draft.password" class="input" type="password" autocomplete="new-password" :required="editing === 'new'" /><span class="hint">{{ passwordRules }} Người này phải đổi ngay khi đăng nhập lần tới.</span></label>
        <label class="field">Mật khẩu của bạn, để xác nhận<input v-model="myPassword" class="input" type="password" autocomplete="off" required /></label>
      </template>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="editing = null">Hủy</button><button form="user-form" class="btn primary" :disabled="busy">{{ busy ? 'Đang lưu…' : 'Lưu người dùng' }}</button></template>
  </ModalDialog>

  <ModalDialog v-if="locking" :title="`${locking.isActive ? 'Khóa' : 'Mở khóa'} ${locking.userName}?`" @close="locking = null">
    <form id="lock-form" class="form" @submit.prevent="switchLock">
      <p>{{ locking.isActive ? 'Người này bị thoát ra ngay và không đăng nhập được nữa. Cảnh báo họ đã xử lý vẫn giữ nguyên, và bạn mở khóa lại được.' : 'Người này sẽ đăng nhập lại được bằng mật khẩu cũ.' }}</p>
      <label class="field">Mật khẩu của bạn, để xác nhận<input v-model="myPassword" class="input" type="password" autocomplete="off" required /></label>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="locking = null">Hủy</button><button form="lock-form" class="btn" :class="locking.isActive ? 'danger solid' : 'primary'" :disabled="busy">{{ locking.isActive ? 'Khóa tài khoản' : 'Mở khóa' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
@media (min-width: 721px) { .page-actions { flex-wrap: nowrap; } .page-actions .search { width: 240px; } }
.form { display: grid; gap: 10px; }
.notice { margin: 0; }
fieldset { display: grid; gap: 6px; margin: 0; padding: 8px 12px 10px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
legend { padding: 0 4px; font-size: .9rem; font-weight: 700; }
.pick { display: flex; align-items: flex-start; gap: 9px; cursor: pointer; }
.pick input { margin-top: 4px; accent-color: var(--brand); }
.pick span { display: grid; } .pick small { color: var(--slate); }
</style>
