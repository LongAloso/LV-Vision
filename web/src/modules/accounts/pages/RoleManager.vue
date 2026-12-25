<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText, http } from '../../../core/api/http';
import SplitView from '../../../ui/SplitView.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import NewRole from '../components/NewRole.vue';
import RoleDetail from '../components/RoleDetail.vue';
import { boxCount, countHeld, isSame } from '../domain/access';
import type { Account, Role } from '../domain/types';

const route = useRoute(); const router = useRouter();
const roles = ref<Role[] | null>(null); const users = ref<Account[]>([]);
const error = ref(''); const creating = ref<{ from?: Role } | null>(null);
const holders = (role: Role) => users.value.filter(user => user.roles.includes(role.name));
const picked = computed(() => roles.value?.find(role => isSame(role.id, String(route.query.role ?? ''))));

async function load() {
  error.value = '';
  try {
    const [groups, people] = await Promise.all([
      http.get('/identityservice/api/roles?pageSize=300&sortBy=name'), http.get('/identityservice/api/users?pageSize=300&sortBy=userName')]);
    users.value = people.data.items; roles.value = groups.data.items; openFirst();
  } catch (cause) { error.value = errorText(cause); }
}
/** There is room for a role next to the list, except on a phone. */
function openFirst() {
  const first = roles.value?.[0];
  if (!picked.value && first && window.matchMedia('(min-width: 1001px)').matches) router.replace({ query: { role: first.id } });
}
async function created(id: string) { creating.value = null; await load(); router.push({ query: { role: id } }); }
async function removed() { await router.replace('/roles'); load(); }
onMounted(load);
</script>

<template>
  <section class="page-head">
    <div><h1><i class="pi pi-shield" aria-hidden="true" />Vai trò và quyền<small v-if="roles">({{ roles.length }})</small></h1><p>Vai trò là một nhóm quyền đặt sẵn, để gán cho nhiều người.</p></div>
    <div class="page-actions"><button type="button" class="btn primary" @click="creating = {}"><i class="pi pi-plus" aria-hidden="true" />Tạo vai trò</button></div>
  </section>
  <div v-if="!roles" class="card"><StateBlock :kind="error ? 'error' : 'loading'" :text="error" @retry="load" /></div>
  <template v-else>
    <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div><button type="button" class="link" @click="load">Thử lại</button></div>
    <SplitView :open="!!picked">
      <template #list><nav class="roles" aria-label="Các vai trò"><RouterLink v-for="role in roles" :key="role.id" :to="{ query: { role: role.id } }" :class="{ picked: role.id === picked?.id }" :aria-current="role.id === picked?.id || undefined"><strong>{{ role.name }}</strong><small>{{ countHeld(role.permissions) }}/{{ boxCount }} việc · {{ holders(role).length }} người</small></RouterLink></nav></template>
      <RoleDetail v-if="picked" :key="picked.id" :role="picked" :holders="holders(picked)" @close="router.push('/roles')" @copy="creating = { from: picked }" @saved="load" @removed="removed" />
    </SplitView>
  </template>
  <NewRole v-if="creating" :from="creating.from" @close="creating = null" @done="created" />
</template>

<style scoped>
.roles { display: grid; gap: 3px; padding: 6px; }
.roles a { display: grid; padding: 7px 11px; border: 1px solid transparent; border-radius: var(--radius-sm); transition: background-color var(--fast); overflow-wrap: anywhere; }
.roles a:hover { background: var(--surface-hover); } .roles a.picked { border-color: var(--brand); background: var(--brand-tint); }
.roles small { color: var(--slate); font-size: .87rem; } .roles a.picked small { color: var(--ink-2); }
</style>
