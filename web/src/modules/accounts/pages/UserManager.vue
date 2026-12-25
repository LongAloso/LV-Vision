<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import { can, session } from '../../../core/auth/session';
import { timeAgo } from '../../../core/labels';
import { plain } from '../../../layout/navigation';
import PersonMark from '../../../ui/PersonMark.vue';
import SplitView from '../../../ui/SplitView.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import NewUser from '../components/NewUser.vue';
import UserDetail from '../components/UserDetail.vue';
import { isSame } from '../domain/access';
import type { Account, Role } from '../domain/types';

const route = useRoute(); const router = useRouter();
const users = ref<Account[] | null>(null); const roles = ref<Role[]>([]);
const error = ref(''); const adding = ref(false); const full = ref(false);
const search = ref(''); const status = ref<'all' | 'on' | 'off'>('all'); const roleName = ref('');
const count = (on: boolean) => users.value?.filter(user => user.isActive === on).length ?? 0;
const states = computed(() => [['all', 'Tất cả', users.value?.length ?? 0], ['on', 'Đang dùng', count(true)], ['off', 'Đã khóa', count(false)]] as const);
const shown = computed(() => { const text = plain(search.value.trim());
  return (users.value ?? []).filter(user => (status.value === 'all' || user.isActive === (status.value === 'on')) && (!roleName.value || user.roles.includes(roleName.value))
    && plain(`${user.userName} ${user.fullName} ${user.email} ${user.phoneNumber ?? ''} ${user.roles.join(' ')}`).includes(text)); });

/** The person and the tab are in the address, so that Back, reloading and links work. */
const picked = computed(() => users.value?.find(user => isSame(user.id, String(route.query.user ?? ''))));
const index = computed(() => shown.value.findIndex(user => user.id === picked.value?.id));
const tab = computed({ get: () => ['account', 'rights'].includes(String(route.query.tab)) ? String(route.query.tab) : 'overview',
  set: value => { router.replace({ query: { ...route.query, tab: value } }); } });
const place = (user: Account) => ({ query: { ...route.query, user: user.id } });
function show(user?: Account) { if (user) router[picked.value ? 'replace' : 'push'](place(user)); }

async function load() {
  error.value = '';
  try {
    const [people, groups] = await Promise.all([
      http.get('/identityservice/api/users?pageSize=300&sortBy=userName'), http.get('/identityservice/api/roles?pageSize=300&sortBy=name')]);
    roles.value = groups.data.items; users.value = people.data.items;
  } catch (cause) { error.value = errorText(cause); }
}
async function added(id: string) { adding.value = false; await load(); show(users.value?.find(user => isSame(user.id, id))); }
onMounted(load);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-users" aria-hidden="true" />Người dùng<small v-if="users">({{ users.length }})</small></h1><p>Mỗi người nên có một tài khoản riêng, để biết ai đã xử lý cảnh báo.</p></div>
    <div class="page-actions"><button v-if="can('Users.Manage')" type="button" class="btn primary" @click="adding = true"><i class="pi pi-user-plus" aria-hidden="true" />Thêm người dùng</button></div>
  </section>
  <div v-if="!users" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load" /></div>
  <template v-else>
    <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div><button type="button" class="link" @click="load">Thử lại</button></div>
    <div class="filters" :class="{ 'on-list': picked }">
      <div class="segmented" role="group" aria-label="Trạng thái"><button v-for="[value, label, number] in states" :key="value" type="button" :aria-pressed="status === value" @click="status = value">{{ label }} <span class="num">{{ number }}</span></button></div>
      <select v-model="roleName" class="input" aria-label="Lọc theo vai trò"><option value="">Mọi vai trò</option><option v-for="role in roles" :key="role.id">{{ role.name }}</option></select>
      <div class="search"><i class="pi pi-search" aria-hidden="true" /><input v-model="search" class="input" type="search" aria-label="Tìm người dùng" placeholder="Tìm tên, email, điện thoại, vai trò" /></div>
    </div>
    <SplitView :open="!!picked" :full="full">
      <template #list>
        <StateBlock v-if="!shown.length" kind="empty" icon="pi-users" title="Không tìm thấy người dùng nào" />
        <table v-else class="table stack" :class="{ narrow: picked }">
          <thead><tr><th>Tài khoản</th><template v-if="!picked"><th>Email</th><th>Điện thoại</th><th>Vai trò</th><th>Đăng nhập lần cuối</th><th>Trạng thái</th></template></tr></thead>
          <tbody><tr v-for="user in shown" :key="user.id" :class="{ picked: user.id === picked?.id }" @click="show(user)">
            <td><RouterLink :to="place(user)" class="person" :aria-current="user.id === picked?.id || undefined" @click.stop><PersonMark :name="user.fullName || user.userName" :off="!user.isActive" /><span><strong>{{ user.fullName }}<em v-if="isSame(user.id, session.user?.userId)"> (bạn)</em></strong><small>{{ user.userName }}</small></span></RouterLink></td>
            <template v-if="!picked">
              <td data-label="Email">{{ user.email }}</td><td data-label="Điện thoại">{{ user.phoneNumber || 'Chưa ghi' }}</td>
              <td data-label="Vai trò">{{ user.roles.join(', ') || 'Chưa có' }}<span v-if="user.directPermissions.length" class="muted"> + quyền riêng</span></td>
              <td data-label="Đăng nhập lần cuối">{{ user.lastLoginAtUtc ? timeAgo(user.lastLoginAtUtc) : 'Chưa lần nào' }}</td>
              <td data-label="Trạng thái"><StatusPill :tone="user.isActive ? 'ok' : 'muted'" :text="user.isActive ? 'Đang dùng' : 'Đã khóa'" /></td>
            </template>
          </tr></tbody>
        </table>
      </template>
      <UserDetail v-if="picked" :key="picked.id" v-model:tab="tab" :user="picked" :users="users" :roles="roles" :index="index" :total="shown.length" :full="full"
        @close="router.push('/users')" @step="by => show(shown[index + by])" @full="full = !full" @saved="load" />
    </SplitView>
  </template>
  <NewUser v-if="adding" :roles="roles" @close="adding = false" @done="added" />
</template>

<style scoped>
.filters { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.filters select { width: auto; } .filters .search { margin-left: auto; }
.segmented .num { margin-left: 4px; opacity: .85; }
.table tbody tr { cursor: pointer; }
.table tr.picked { background: var(--brand-tint); }
.person { display: flex; align-items: center; gap: 10px; min-width: 0; text-align: left; } .person > span:last-child { display: grid; min-width: 0; line-height: 1.25; overflow-wrap: anywhere; }
.person small { color: var(--slate); font-size: .87rem; } em { color: var(--slate); font-style: normal; font-weight: 400; }
.narrow thead { position: sticky; top: 0; z-index: 1; }
@media (max-width: 1000px) { .on-list { display: none; } }
@media (max-width: 720px) { .filters > * { width: 100%; } .filters select { width: 100%; } .segmented button { flex: 1; } }
</style>
