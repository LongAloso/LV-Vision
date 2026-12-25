<script setup lang="ts">
import { reactive, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { toast } from '../../../core/feedback';
import ModalDialog from '../../../ui/ModalDialog.vue';
import SecretField from '../../../ui/SecretField.vue';
import { accountError, passwordProblem, passwordRules, summary } from '../domain/access';
import type { Account, Role } from '../domain/types';

defineProps<{ roles: Role[] }>();
const emit = defineEmits<{ close: []; done: [id: string] }>();
const draft = reactive({ userName: '', fullName: '', email: '', phone: '', roles: [] as string[], password: '' });
const mine = ref(''); const error = ref(''); const busy = ref(false);
async function save() {
  const problem = passwordProblem(draft.password, draft.userName);
  if (problem) { error.value = `Mật khẩu tạm chưa đạt. ${problem}`; return; }
  busy.value = true; error.value = '';
  const userName = draft.userName.trim();
  try {
    const { data } = await http.post<Account>('/identityservice/api/users', { userName, fullName: draft.fullName.trim(), email: draft.email.trim(),
      phoneNumber: draft.phone.trim() || null, roles: draft.roles, password: draft.password }, { headers: { 'X-Reauth-Password': mine.value } });
    toast(`Đã thêm ${userName}. Hãy đưa mật khẩu tạm cho người đó.`); emit('done', data.id);
  } catch (cause) { error.value = accountError(cause) || errorText(cause); mine.value = ''; } finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog title="Thêm người dùng" @close="emit('close')">
    <form id="new-user" class="form" autocomplete="off" @submit.prevent="save">
      <div class="pair">
        <label class="field">Tên đăng nhập<input v-model="draft.userName" class="input" minlength="3" maxlength="50" autocapitalize="none" autocomplete="off" required /></label>
        <label class="field">Họ tên<input v-model="draft.fullName" class="input" minlength="2" maxlength="100" required /></label>
        <label class="field">Email<input v-model="draft.email" class="input" type="email" maxlength="200" required /></label>
        <label class="field">Điện thoại (không bắt buộc)<input v-model="draft.phone" class="input" type="tel" pattern="(\+|0)[1-9][0-9]{7,14}" title="Bắt đầu bằng 0 hoặc +84, không có khoảng trắng" /></label>
      </div>
      <fieldset><legend>Vai trò</legend>
        <label v-for="role in roles" :key="role.id" class="pick"><input v-model="draft.roles" type="checkbox" :value="role.name" /><span><strong>{{ role.name }}</strong><small>{{ summary(role.permissions) }}</small></span></label>
        <p v-if="!draft.roles.length" class="muted small">Chưa chọn vai trò thì người này đăng nhập được nhưng không xem được gì.</p>
      </fieldset>
      <SecretField v-model="draft.password" label="Mật khẩu tạm" :hint="`${passwordRules} Người này phải đổi ngay khi đăng nhập lần đầu.`" fresh required />
      <SecretField v-model="mine" label="Mật khẩu của bạn, để xác nhận" required />
      <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="emit('close')">Hủy</button><button form="new-user" class="btn primary" :disabled="busy">{{ busy ? 'Đang thêm…' : 'Thêm người dùng' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 12px; } .notice { margin: 0; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
fieldset { display: grid; gap: 6px; margin: 0; padding: 8px 12px 10px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
legend { padding: 0 4px; font-size: .9rem; font-weight: 700; }
.pick { display: flex; align-items: flex-start; gap: 9px; cursor: pointer; } .pick input { margin-top: 4px; accent-color: var(--brand); }
.pick span { display: grid; } .pick small { color: var(--slate); }
</style>
