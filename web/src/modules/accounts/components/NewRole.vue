<script setup lang="ts">
import { reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { toast } from '../../../core/feedback';
import ModalDialog from '../../../ui/ModalDialog.vue';
import SecretField from '../../../ui/SecretField.vue';
import { accountError } from '../domain/access';
import type { Role } from '../domain/types';
import PermissionTable from './PermissionTable.vue';

/** `from`: the role to copy. Its permissions of other systems are copied too. */
const props = defineProps<{ from?: Role }>();
const emit = defineEmits<{ close: []; done: [id: string] }>();
const draft = reactive({ name: props.from ? `${props.from.name} (bản sao)` : '', description: props.from?.description || '', permissions: [...props.from?.permissions ?? []] });
const mine = ref(''); const error = ref(''); const busy = ref(false);
async function save() {
  busy.value = true; error.value = '';
  try {
    const { data } = await http.post<Role>('/identityservice/api/roles', { name: draft.name.trim(), description: draft.description.trim() || null, permissions: draft.permissions },
      { headers: { 'X-Reauth-Password': mine.value } });
    toast(`Đã tạo vai trò ${data.name}.`); emit('done', data.id);
  } catch (cause) { error.value = accountError(cause) || errorText(cause); mine.value = ''; } finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog :title="from ? `Nhân bản vai trò ${from.name}` : 'Tạo vai trò'" wide @close="emit('close')">
    <form id="new-role" class="form" autocomplete="off" @submit.prevent="save">
      <div class="pair"><label class="field">Tên vai trò<input v-model="draft.name" class="input" minlength="2" maxlength="100" placeholder="Ví dụ: Bảo vệ ca đêm" required /></label>
        <label class="field">Ghi chú (không bắt buộc)<input v-model="draft.description" class="input" maxlength="500" /></label></div>
      <div><PermissionTable v-model="draft.permissions" :saved="[]" /></div>
      <SecretField v-model="mine" label="Mật khẩu của bạn, để xác nhận" required />
      <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="emit('close')">Hủy</button><button form="new-role" class="btn primary" :disabled="busy">{{ busy ? 'Đang tạo…' : 'Tạo vai trò' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 12px; } .notice { margin: 0; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
</style>
