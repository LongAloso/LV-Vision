<script setup lang="ts">
/** One role: who holds it and what it allows. Changes wait in a draft until saved. */
import { computed, reactive, ref, watch } from 'vue';
import { http } from '../../../core/api/http';
import { toast } from '../../../core/feedback';
import TabRow from '../../../ui/TabRow.vue';
import { useUnsaved } from '../composables/useUnsaved';
import { changesBetween } from '../domain/access';
import { fieldLines } from '../domain/history';
import type { Account, Role } from '../domain/types';
import ChangeHistory from './ChangeHistory.vue';
import ConfirmChange from './ConfirmChange.vue';
import MenuPreview from './MenuPreview.vue';
import PermissionTable from './PermissionTable.vue';
import SaveBar from './SaveBar.vue';

const props = defineProps<{ role: Role; holders: Account[] }>();
const emit = defineEmits<{ close: []; copy: []; saved: []; removed: [] }>();
const tabs = [{ id: 'can', label: 'Làm được gì' }, { id: 'menu', label: 'Xem trước menu' }, { id: 'history', label: 'Lịch sử thay đổi' }];
const tab = ref('can'); const stamp = ref(0); const asking = ref<'save' | 'remove' | null>(null);
const draft = reactive({ description: '', permissions: [] as string[] });
function reset() { Object.assign(draft, { description: props.role.description || '', permissions: [...props.role.permissions] }); }
watch(() => props.role, reset, { immediate: true });
/** The service gives this role every permission again at each start, and refuses changes to it. */
const isAdmin = computed(() => props.role.name === 'Admin');
const changes = computed(() => changesBetween({ description: props.role.description || '', permissions: props.role.permissions }, { ...draft }));
const lines = computed(() => fieldLines({ fields: changes.value }));
useUnsaved(() => !!lines.value.length, 'role');

const path = computed(() => `/identityservice/api/roles/${props.role.id}`);
type Config = { headers: Record<string, string> };
const save = (config: Config, reason: string | null) => http.put(path.value, { description: draft.description.trim() || null, permissions: draft.permissions, reason }, config);
const remove = (config: Config) => http.delete(path.value, config);
function done() {
  const removed = asking.value === 'remove';
  toast(`${removed ? 'Đã xóa' : 'Đã lưu'} vai trò ${props.role.name}.`);
  asking.value = null; stamp.value++;
  if (removed) { reset(); emit('removed'); } else emit('saved');
}
</script>

<template>
  <header class="top">
    <h2>{{ role.name }}</h2>
    <div class="acts">
      <button type="button" class="btn small" @click="emit('copy')"><i class="pi pi-copy" aria-hidden="true" />Nhân bản</button>
      <button v-if="!isAdmin" type="button" class="btn small danger" :disabled="!!holders.length" :title="holders.length ? 'Đang có người giữ vai trò này' : undefined" @click="asking = 'remove'"><i class="pi pi-trash" aria-hidden="true" />Xóa vai trò</button>
      <button type="button" class="icon-btn back" aria-label="Về danh sách vai trò" @click="emit('close')"><i class="pi pi-times" /></button>
    </div>
    <div class="line"><span>Đang giữ</span><div class="chips"><RouterLink v-for="user in holders" :key="user.id" class="chip" :to="{ path: '/users', query: { user: user.id, tab: 'rights' } }">{{ user.fullName }}</RouterLink><template v-if="!holders.length">Chưa có ai</template></div></div>
    <label class="line"><span>Ghi chú</span><input v-model="draft.description" class="input" maxlength="500" :readonly="isAdmin" :placeholder="isAdmin ? '' : 'Vai trò này dành cho ai?'" /></label>
  </header>
  <TabRow v-model="tab" :tabs="tabs" label="Chi tiết vai trò" />
  <div class="body">
    <template v-if="tab === 'can'">
      <p class="muted small hintline">{{ isAdmin ? 'Vai trò Admin luôn có đủ quyền, không sửa hay xóa được.' : 'Bấm vào ô để cấp hoặc bỏ quyền. Mọi người giữ vai trò này đều nhận theo.' }}{{ role.name === 'Mod' ? ' Riêng vai trò Mod: các quyền xem có sẵn được thêm lại mỗi khi hệ thống khởi động. Muốn ít quyền hơn, hãy tạo vai trò mới.' : '' }}</p>
      <PermissionTable v-model="draft.permissions" :saved="role.permissions" :locked="isAdmin" />
    </template>
    <MenuPreview v-else-if="tab === 'menu'" :permissions="draft.permissions" />
    <ChangeHistory v-else of="roles" :id="role.id" :stamp="stamp" />
  </div>
  <SaveBar :lines="lines" @discard="reset" @save="asking = 'save'" />
  <ConfirmChange v-if="asking === 'save'" :title="`Lưu vai trò ${role.name}?`" action="Lưu vai trò" :lines="lines" with-reason :work="save" @close="asking = null" @done="done"
    :text="holders.length && changes.some(item => item.field === 'permissions') ? `${holders.length} người đang giữ vai trò này sẽ phải đăng nhập lại, trong khoảng 2 phút sau khi lưu.` : undefined" />
  <ConfirmChange v-if="asking === 'remove'" :title="`Xóa vai trò ${role.name}?`" action="Xóa vai trò" danger text="Không ai đang giữ vai trò này. Xóa rồi thì phải tạo lại nếu cần." :work="remove" @close="asking = null" @done="done" />
</template>

<style scoped>
.top { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px 12px; align-items: center; padding: 10px 12px 12px 14px; border-bottom: 1px solid var(--line); }
.top h2 { font-size: 1.1rem; overflow-wrap: anywhere; } .acts { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.line { grid-column: 1 / -1; display: grid; grid-template-columns: 90px minmax(0, 1fr); gap: 10px; align-items: center; } .line > span { color: var(--slate); font-size: .92rem; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { display: inline-flex; align-items: center; min-height: 26px; padding: 0 11px; border: 1px solid var(--line-strong); border-radius: 99px; font-size: .9rem; } .chip:hover { border-color: var(--brand); color: var(--brand-text); }
.body { padding: 12px 14px 14px; } .hintline { margin-bottom: 8px; }
.back { display: none; } @media (max-width: 1000px) { .back { display: inline-grid; } }
</style>
