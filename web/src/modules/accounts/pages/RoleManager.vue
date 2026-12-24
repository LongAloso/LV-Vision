<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { can } from '../../../core/auth/session';
import { toast } from '../../../core/feedback';
import ModalDialog from '../../../ui/ModalDialog.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import type { Level } from '../domain/access';
import { accountError, areas, levelOf, setLevel, summary } from '../domain/access';
import type { Account, Role } from '../domain/types';

const state = ref<'loading' | 'ready' | 'error'>('loading');
const error = ref(''); const formError = ref(''); const busy = ref(false);
const roles = ref<Role[]>([]); const users = ref<Account[]>([]);
const editing = ref<Role | 'new' | null>(null); const removing = ref<Role | null>(null);
const draft = reactive({ name: '', description: '', permissions: [] as string[] });
const myPassword = ref('');
const manage = computed(() => can('Roles.Manage'));
const levels: [Level, string][] = [['none', 'Không'], ['read', 'Xem'], ['manage', 'Xem và sửa']];
const holders = (role: Role) => users.value.filter(user => user.roles.includes(role.name));
/** The service gives this role every permission again at each start, and refuses changes to it. */
const isAdmin = (role: Role) => role.name === 'Admin';

async function load() {
  state.value = 'loading';
  try {
    const [groups, people] = await Promise.all([
      http.get('/identityservice/api/roles?pageSize=300&sortBy=name'), http.get('/identityservice/api/users?pageSize=300')]);
    roles.value = groups.data.items; users.value = people.data.items; state.value = 'ready';
  } catch (cause) { error.value = errorText(cause); state.value = 'error'; }
}
function open(role: Role | 'new') {
  editing.value = role; formError.value = ''; myPassword.value = '';
  Object.assign(draft, role === 'new' ? { name: '', description: '', permissions: [] }
    : { name: role.name, description: role.description || '', permissions: [...role.permissions] });
}
function askRemove(role: Role) { removing.value = role; formError.value = ''; myPassword.value = ''; }
async function send(work: (config: object) => Promise<unknown>, done: string) {
  busy.value = true; formError.value = '';
  try { await work({ headers: { 'X-Reauth-Password': myPassword.value } }); editing.value = removing.value = null; toast(done); await load(); }
  catch (cause) { formError.value = accountError(cause) || errorText(cause); }
  finally { busy.value = false; myPassword.value = ''; }
}
function save() {
  const role = editing.value;
  if (!role) return;
  const body = { name: draft.name.trim(), description: draft.description.trim() || null, permissions: draft.permissions };
  send(config => role === 'new' ? http.post('/identityservice/api/roles', body, config)
    : http.put(`/identityservice/api/roles/${role.id}`, body, config), `Đã lưu vai trò ${body.name}.`);
}
function remove() {
  const role = removing.value;
  if (role) send(config => http.delete(`/identityservice/api/roles/${role.id}`, config), `Đã xóa vai trò ${role.name}.`);
}
onMounted(load);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-shield" aria-hidden="true" />Vai trò và quyền<small v-if="state === 'ready'">({{ roles.length }})</small></h1><p>Vai trò là một nhóm quyền. Gán vai trò cho từng người ở trang Người dùng.</p></div>
    <button v-if="manage" type="button" class="btn primary" @click="open('new')"><i class="pi pi-plus" />Thêm vai trò</button>
  </section>
  <div class="card">
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <table v-else class="table stack">
      <thead><tr><th>Vai trò</th><th>Ghi chú</th><th>Quyền trong LV-Vision</th><th>Đang giữ</th><th v-if="manage"><span class="sr-only">Thao tác</span></th></tr></thead>
      <tbody><tr v-for="role in roles" :key="role.id">
        <td data-label="Vai trò"><strong>{{ role.name }}</strong></td>
        <td data-label="Ghi chú">{{ role.description || 'Chưa ghi' }}</td>
        <td data-label="Quyền">{{ summary(role.permissions) }}</td>
        <td data-label="Đang giữ">{{ holders(role).map(user => user.userName).join(', ') || 'Chưa có ai' }}</td>
        <td v-if="manage"><div class="row-actions">
          <span v-if="isAdmin(role)" class="muted small">Luôn đủ quyền</span>
          <template v-else><button type="button" class="btn small" @click="open(role)">Sửa</button><button type="button" class="btn small danger" :disabled="!!holders(role).length" :title="holders(role).length ? 'Đang có người giữ vai trò này' : undefined" @click="askRemove(role)">Xóa</button></template>
        </div></td>
      </tr></tbody>
    </table>
  </div>

  <ModalDialog v-if="editing" :title="editing === 'new' ? 'Thêm vai trò' : `Sửa vai trò ${editing.name}`" @close="editing = null">
    <form id="role-form" class="form" autocomplete="off" @submit.prevent="save">
      <label v-if="editing === 'new'" class="field">Tên vai trò<input v-model="draft.name" class="input" minlength="2" maxlength="100" placeholder="Ví dụ: Bảo vệ ca đêm" required /></label>
      <label class="field">Ghi chú (không bắt buộc)<input v-model="draft.description" class="input" maxlength="500" /></label>
      <div v-for="area in areas" :key="area.id" class="area">
        <div><strong>{{ area.label }}</strong><small>{{ levelOf(draft.permissions, area) === 'manage' ? area.manage : levelOf(draft.permissions, area) === 'read' ? area.read : 'Không thấy các trang này' }}</small></div>
        <div class="segmented" role="group" :aria-label="area.label"><button v-for="[level, label] in levels" :key="level" type="button" :aria-pressed="levelOf(draft.permissions, area) === level" @click="draft.permissions = setLevel(draft.permissions, area, level)">{{ label }}</button></div>
      </div>
      <p v-if="draft.name === 'Mod'" class="muted small">Riêng vai trò Mod: các quyền xem có sẵn được thêm lại mỗi khi hệ thống khởi động. Muốn ít quyền hơn, hãy tạo vai trò mới.</p>
      <p v-if="editing !== 'new' && holders(editing).length" class="muted small">{{ holders(editing).length }} người đang giữ vai trò này sẽ phải đăng nhập lại, trong khoảng 2 phút sau khi lưu.</p>
      <label class="field">Mật khẩu của bạn, để xác nhận<input v-model="myPassword" class="input" type="password" autocomplete="off" required /></label>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="editing = null">Hủy</button><button form="role-form" class="btn primary" :disabled="busy">{{ busy ? 'Đang lưu…' : 'Lưu vai trò' }}</button></template>
  </ModalDialog>

  <ModalDialog v-if="removing" :title="`Xóa vai trò ${removing.name}?`" @close="removing = null">
    <form id="remove-form" class="form" @submit.prevent="remove">
      <p>Không ai đang giữ vai trò này. Xóa rồi thì phải tạo lại nếu cần.</p>
      <label class="field">Mật khẩu của bạn, để xác nhận<input v-model="myPassword" class="input" type="password" autocomplete="off" required /></label>
      <div v-if="formError" class="notice critical" role="alert"><div>{{ formError }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="removing = null">Hủy</button><button form="remove-form" class="btn danger solid" :disabled="busy">Xóa vai trò</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 10px; }
.notice { margin: 0; }
.area { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; padding: 7px 10px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
.area > div:first-child { display: grid; flex: 1 1 200px; } .area small { color: var(--slate); }
</style>
