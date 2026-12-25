<script setup lang="ts">
/** One account: overview, sign-in details, and what the person may do. Changes wait in a draft until saved. */
import { computed, nextTick, reactive, ref, watch } from 'vue';
import { http } from '../../../core/api/http';
import { loadUser, session } from '../../../core/auth/session';
import { toast } from '../../../core/feedback';
import { formatDateTime, timeAgo } from '../../../core/labels';
import PersonMark from '../../../ui/PersonMark.vue';
import SecretField from '../../../ui/SecretField.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import TabRow from '../../../ui/TabRow.vue';
import { useUnsaved } from '../composables/useUnsaved';
import { boxCount, changesBetween, countHeld, isSame, passwordProblem, passwordRules, permissionsOfRoles } from '../domain/access';
import { fieldLines } from '../domain/history';
import type { Account, Role } from '../domain/types';
import ChangeHistory from './ChangeHistory.vue';
import ConfirmChange from './ConfirmChange.vue';
import MenuPreview from './MenuPreview.vue';
import PermissionTable from './PermissionTable.vue';
import SaveBar from './SaveBar.vue';

const props = defineProps<{ user: Account; users: Account[]; roles: Role[]; index: number; total: number; full: boolean }>();
const emit = defineEmits<{ close: []; step: [by: number]; full: []; saved: [] }>();
const tab = defineModel<string>('tab', { required: true });
const tabs = [{ id: 'overview', label: 'Tổng quan', icon: 'pi-id-card' }, { id: 'account', label: 'Tài khoản và mật khẩu', icon: 'pi-key' }, { id: 'rights', label: 'Phân quyền', icon: 'pi-shield' }];
const parts = [{ id: 'can', label: 'Làm được gì' }, { id: 'menu', label: 'Xem trước menu' }, { id: 'history', label: 'Lịch sử thay đổi' }];
const part = ref('can'); const stamp = ref(0);
const asking = ref<'save' | 'lock' | 'signOut' | null>(null); const problem = ref('');
const form = ref<HTMLFormElement | null>(null);

const draft = reactive({ fullName: '', email: '', phone: '', password: '', roles: [] as string[], own: [] as string[] });
function reset() {
  const { fullName, email, phoneNumber, roles, directPermissions } = props.user;
  Object.assign(draft, { fullName, email, phone: phoneNumber || '', password: '', roles: [...roles], own: [...directPermissions] });
  problem.value = '';
}
watch(() => props.user, reset, { immediate: true });

const me = computed(() => isSame(props.user.id, session.user?.userId));
const lines = computed(() => fieldLines({ fields: [
  ...changesBetween({ fullName: props.user.fullName, email: props.user.email, phoneNumber: props.user.phoneNumber || '', roles: props.user.roles, permissions: props.user.directPermissions },
    { fullName: draft.fullName, email: draft.email, phoneNumber: draft.phone, roles: draft.roles, permissions: draft.own }),
  ...(draft.password ? [{ field: 'password', removed: [], added: [] }] : [])] }));
useUnsaved(() => !!lines.value.length, 'user');

const heldRoles = computed(() => props.roles.filter(role => draft.roles.includes(role.name)));
const otherRoles = computed(() => props.roles.filter(role => !draft.roles.includes(role.name)));
const all = computed(() => [...permissionsOfRoles(draft.roles, props.roles), ...draft.own]);
const signsOut = computed(() => !!draft.password || changesBetween({ r: props.user.roles, p: props.user.directPermissions }, { r: draft.roles, p: draft.own }).length > 0);
function pick(event: Event, work: (value: string) => void) { const select = event.target as HTMLSelectElement; if (select.value) work(select.value); select.value = ''; }
function copyFrom(id: string) {
  const other = props.users.find(user => user.id === id);
  if (other) { draft.roles = [...other.roles]; draft.own = [...other.directPermissions]; }
}

function askSave() {
  if (!form.value?.checkValidity()) {
    // The tab is in the address, so it opens a moment later; a hidden box cannot be pointed at.
    if (tab.value === 'account') form.value?.reportValidity();
    else { watch(tab, async () => { await nextTick(); form.value?.reportValidity(); }, { flush: 'post', once: true }); tab.value = 'account'; }
    return;
  }
  problem.value = draft.password ? passwordProblem(draft.password, props.user.userName) : '';
  if (problem.value) tab.value = 'account'; else asking.value = 'save';
}
type Config = { headers: Record<string, string> };
/** The service replaces the whole account, so what this screen does not show is sent back unchanged. */
const put = (changes: object, config: Config) => http.put(`/identityservice/api/users/${props.user.id}`, { ...props.user, ...changes }, config);
const save = (config: Config, reason: string | null) => put({ fullName: draft.fullName.trim(), email: draft.email.trim(), phoneNumber: draft.phone.trim() || null,
  roles: draft.roles, directPermissions: draft.own, reason, ...(draft.password ? { password: draft.password } : {}) }, config);
const switchLock = (config: Config, reason: string | null) => put({ isActive: !props.user.isActive, reason }, config);
const signOut = (config: Config) => http.post(`/identityservice/api/users/${props.user.id}/sign-out`, null, config);
function done() {
  const name = props.user.userName;
  toast(asking.value === 'save' ? `Đã lưu ${name}.` : asking.value === 'signOut' ? `Đã đăng xuất ${name} khỏi mọi thiết bị.` : props.user.isActive ? `Đã khóa ${name}.` : `Đã mở khóa ${name}.`);
  if (asking.value === 'save' && me.value) loadUser();
  asking.value = null; stamp.value++; emit('saved');
}
</script>

<template>
  <header class="top">
    <div class="name"><PersonMark :name="user.fullName || user.userName" :off="!user.isActive" />
      <div><h2>{{ user.fullName }}<span v-if="me" class="muted"> (bạn)</span></h2><small>{{ user.userName }} · {{ user.email }}</small></div>
      <StatusPill :tone="user.isActive ? 'ok' : 'muted'" :text="user.isActive ? 'Đang dùng' : 'Đã khóa'" /></div>
    <div class="tools"><span v-if="index >= 0" class="num muted">{{ index + 1 }}/{{ total }}</span>
      <button type="button" class="icon-btn" aria-label="Người trước" title="Người trước" :disabled="index <= 0" @click="emit('step', -1)"><i class="pi pi-chevron-up" /></button>
      <button type="button" class="icon-btn" aria-label="Người sau" title="Người sau" :disabled="index < 0 || index >= total - 1" @click="emit('step', 1)"><i class="pi pi-chevron-down" /></button>
      <button type="button" class="icon-btn wide" :aria-label="full ? 'Hiện danh sách' : 'Mở rộng'" :title="full ? 'Hiện danh sách' : 'Mở rộng'" @click="emit('full')"><i class="pi" :class="full ? 'pi-window-minimize' : 'pi-window-maximize'" /></button>
      <button type="button" class="icon-btn" aria-label="Đóng" title="Đóng" @click="emit('close')"><i class="pi pi-times" /></button></div>
    <div v-if="!me" class="acts">
      <button type="button" class="btn small" :class="{ danger: user.isActive }" @click="asking = 'lock'"><i class="pi" :class="user.isActive ? 'pi-lock' : 'pi-lock-open'" aria-hidden="true" />{{ user.isActive ? 'Khóa tài khoản' : 'Mở khóa' }}</button>
      <button v-if="user.isActive" type="button" class="btn small" @click="asking = 'signOut'"><i class="pi pi-sign-out" aria-hidden="true" />Buộc đăng xuất</button>
    </div>
  </header>
  <TabRow v-model="tab" :tabs="tabs" label="Chi tiết tài khoản" />

  <div v-if="tab === 'overview'" class="body">
    <div class="hero"><PersonMark :name="user.fullName || user.userName" :off="!user.isActive" big /><div><strong>{{ user.fullName }}</strong><small>{{ user.userName }} · {{ user.email }}</small></div></div>
    <dl>
      <div><dt>Tên đăng nhập</dt><dd>{{ user.userName }}</dd></div><div><dt>Email</dt><dd>{{ user.email }}</dd></div>
      <div><dt>Điện thoại</dt><dd>{{ user.phoneNumber || 'Chưa ghi' }}</dd></div><div><dt>Trạng thái</dt><dd>{{ user.isActive ? 'Đang dùng' : 'Đã khóa' }}</dd></div>
      <div><dt>Vai trò</dt><dd class="chips"><RouterLink v-for="role in heldRoles" :key="role.id" class="chip" :to="{ path: '/roles', query: { role: role.id } }">{{ role.name }}</RouterLink><template v-if="!heldRoles.length">Chưa có</template></dd></div>
      <div><dt>Quyền</dt><dd>Làm được {{ countHeld(all) }} trong {{ boxCount }} việc <button type="button" class="link" @click="tab = 'rights'">Xem</button></dd></div>
      <div><dt>Đăng nhập lần cuối</dt><dd>{{ user.lastLoginAtUtc ? `${formatDateTime(user.lastLoginAtUtc)} (${timeAgo(user.lastLoginAtUtc).toLowerCase()})` : 'Chưa lần nào' }}</dd></div>
      <div><dt>Mật khẩu</dt><dd>{{ user.mustChangePassword ? 'Phải đổi khi đăng nhập lần tới' : user.passwordChangedAtUtc ? `Đổi lần cuối ${formatDateTime(user.passwordChangedAtUtc)}` : 'Chưa đổi lần nào' }}</dd></div>
      <div><dt>Ngày tạo</dt><dd>{{ formatDateTime(user.createdAtUtc) }}</dd></div>
    </dl>
  </div>

  <form v-show="tab === 'account'" ref="form" class="body pair" autocomplete="off" @submit.prevent="askSave">
    <label class="field">Tên đăng nhập<input class="input" :value="user.userName" readonly /><span class="hint">Không đổi được sau khi tạo.</span></label>
    <label class="field">Họ tên<input v-model="draft.fullName" class="input" minlength="2" maxlength="100" required /></label>
    <label class="field">Email<input v-model="draft.email" class="input" type="email" maxlength="200" required /></label>
    <label class="field">Điện thoại (không bắt buộc)<input v-model="draft.phone" class="input" type="tel" pattern="(\+|0)[1-9][0-9]{7,14}" title="Bắt đầu bằng 0 hoặc +84, không có khoảng trắng" /></label>
    <p v-if="me" class="muted small">Đổi mật khẩu của chính bạn ở menu tên, góc trên bên phải.</p>
    <SecretField v-else v-model="draft.password" label="Mật khẩu tạm mới (để trống để giữ nguyên)" :hint="`${passwordRules} Người này bị đăng xuất và phải đổi mật khẩu khi đăng nhập lại.`" fresh />
    <div v-if="problem" class="notice critical" role="alert"><div>{{ problem }}</div></div>
    <button class="sr-only" tabindex="-1" aria-hidden="true">Lưu</button>
  </form>

  <div v-if="tab === 'rights'" class="body">
    <p v-if="me" class="notice warning">Đây là tài khoản của bạn nên không đổi được quyền, để tránh tự mất quyền quản trị.</p>
    <div class="given">
      <div class="line"><span>Vai trò</span><div class="chips">
        <span v-for="role in heldRoles" :key="role.id" class="chip">{{ role.name }}<button v-if="!me" type="button" :aria-label="`Gỡ vai trò ${role.name}`" @click="draft.roles = draft.roles.filter(name => name !== role.name)"><i class="pi pi-times" /></button></span>
        <span v-if="!heldRoles.length" class="muted">Chưa có</span>
        <select v-if="!me && otherRoles.length" class="input" aria-label="Thêm vai trò" @change="pick($event, name => draft.roles = [...draft.roles, name])"><option value="">+ Thêm vai trò</option><option v-for="role in otherRoles" :key="role.id">{{ role.name }}</option></select></div></div>
      <div v-if="!me && users.length > 1" class="line"><span>Chép quyền</span><select class="input" aria-label="Chép quyền từ người khác" @change="pick($event, copyFrom)"><option value="">Từ người khác…</option><option v-for="other in users.filter(item => item.id !== user.id)" :key="other.id" :value="other.id">{{ other.fullName }} ({{ other.userName }})</option></select></div>
      <strong>Làm được {{ countHeld(all) }} trong {{ boxCount }} việc</strong>
    </div>
    <TabRow v-model="part" :tabs="parts" label="Quyền của người này" class="parts" />
    <template v-if="part === 'can'">
      <p v-if="!me" class="muted small hintline">Bấm vào ô để cấp hoặc bỏ quyền riêng cho người này. Ô xanh nhạt là quyền có từ vai trò.</p>
      <PermissionTable v-model="draft.own" :saved="user.directPermissions" :saved-inherited="permissionsOfRoles(user.roles, roles)" :roles="heldRoles" :locked="me" />
    </template>
    <MenuPreview v-else-if="part === 'menu'" :permissions="all" />
    <ChangeHistory v-else of="users" :id="user.id" :stamp="stamp" />
  </div>
  <SaveBar :lines="lines" @discard="reset" @save="askSave" />

  <ConfirmChange v-if="asking === 'save'" :title="`Lưu thay đổi của ${user.userName}?`" action="Lưu" :lines="lines" :text="signsOut ? 'Người này phải đăng nhập lại, trong khoảng 2 phút sau khi lưu.' : undefined" with-reason :no-password="me" :work="save" @close="asking = null" @done="done" />
  <ConfirmChange v-if="asking === 'lock'" :title="`${user.isActive ? 'Khóa' : 'Mở khóa'} ${user.userName}?`" :action="user.isActive ? 'Khóa tài khoản' : 'Mở khóa'" :danger="user.isActive" with-reason :work="switchLock" @close="asking = null" @done="done"
    :text="(user.isActive ? 'Người này bị thoát ra ngay và không đăng nhập được nữa. Cảnh báo họ đã xử lý vẫn giữ nguyên, và bạn mở khóa lại được.' : 'Người này sẽ đăng nhập lại được bằng mật khẩu cũ.') + (lines.length ? ' Các thay đổi chưa lưu ở trang này sẽ bị bỏ.' : '')" />
  <ConfirmChange v-if="asking === 'signOut'" :title="`Buộc ${user.userName} đăng xuất?`" action="Đăng xuất người này" :work="signOut" @close="asking = null" @done="done"
    :text="'Người này bị thoát khỏi mọi thiết bị trong khoảng 2 phút, nhưng vẫn đăng nhập lại được. Dùng khi có người quên đăng xuất hoặc mất điện thoại.' + (lines.length ? ' Các thay đổi chưa lưu ở trang này sẽ bị bỏ.' : '')" />
</template>

<style scoped>
.top { display: flex; align-items: flex-start; flex-wrap: wrap; gap: 6px 12px; padding: 9px 8px 9px 14px; border-bottom: 1px solid var(--line); }
.name { display: flex; align-items: center; flex: 1 1 260px; gap: 11px; min-width: 0; } .name > div { min-width: 0; overflow-wrap: anywhere; }
small { color: var(--slate); font-size: .87rem; }
.tools { display: flex; align-items: center; gap: 2px; } .tools .num { margin-right: 6px; font-size: .9rem; } .tools .icon-btn:disabled { opacity: .35; }
.acts { display: flex; flex-basis: 100%; flex-wrap: wrap; gap: 6px; }
.body { padding: 14px; } .body > .notice { margin: 0 0 10px; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; align-items: start; }
.pair > .notice { grid-column: 1 / -1; margin: 0; }
.hero { display: flex; align-items: center; gap: 18px; padding: 18px; border: 1px solid var(--line); border-radius: var(--radius); background: linear-gradient(110deg, var(--brand-tint), transparent 62%); }
.hero > div { display: grid; min-width: 0; overflow-wrap: anywhere; } .hero strong { font-size: 1.25rem; font-weight: 500; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 0 28px; margin: 10px 0 0; }
dl > div { display: grid; grid-template-columns: 150px minmax(0, 1fr); gap: 10px; align-items: center; min-height: 38px; padding: 6px 2px; border-bottom: 1px solid var(--line); }
dt { color: var(--slate); font-size: .92rem; } dd { margin: 0; overflow-wrap: anywhere; }
.given { display: grid; gap: 8px; padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
.line { display: grid; grid-template-columns: 130px minmax(0, 1fr); gap: 10px; align-items: center; } .line > span { color: var(--slate); font-size: .92rem; }
.given select { justify-self: start; width: auto; max-width: 100%; }
.chips { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.chip { display: inline-flex; align-items: center; gap: 4px; min-height: 26px; padding: 0 11px; border: 1px solid var(--line-strong); border-radius: 99px; font-size: .9rem; }
a.chip:hover { border-color: var(--brand); color: var(--brand-text); }
.chip button { display: grid; place-items: center; width: 24px; height: 24px; margin-right: -8px; border: 0; border-radius: 50%; background: none; color: var(--slate); } .chip button:hover { color: var(--critical); } .chip .pi { font-size: .7rem; }
.parts { margin: 8px -14px 12px; } .hintline { margin-bottom: 8px; }
@media (max-width: 1000px) { .wide { display: none; } }
@media (max-width: 720px) { .line { grid-template-columns: minmax(0, 1fr); gap: 4px; } .chip { min-height: 36px; } .chip button { width: 34px; height: 34px; } dl > div { grid-template-columns: 120px minmax(0, 1fr); } }
</style>
