<script setup lang="ts">
import { ref } from 'vue';
import { errorText, http } from '../../core/api/http';
import { login } from '../../core/auth/session';
import { toast } from '../../core/feedback';
import ModalDialog from '../../ui/ModalDialog.vue';
import { accountError, passwordProblem, passwordRules } from './domain/access';

/** `token` is given on the sign-in page, where the old password was typed already but nobody is signed in yet. */
const props = defineProps<{ userName: string; token?: string; known?: string }>();
const emit = defineEmits<{ close: []; done: []; signedOut: [] }>();
const current = ref(props.known || ''); const fresh = ref(''); const again = ref(''); const error = ref(''); const busy = ref(false);

async function save() {
  error.value = passwordProblem(fresh.value, props.userName)
    || (fresh.value === current.value ? 'Mật khẩu mới phải khác mật khẩu hiện tại.' : fresh.value !== again.value ? 'Hai lần nhập mật khẩu mới chưa giống nhau.' : '');
  if (error.value) return;
  busy.value = true;
  try { await http.post('/identityservice/api/auth/change-password', { currentPassword: current.value, newPassword: fresh.value },
    props.token ? { headers: { Authorization: `Bearer ${props.token}` } } : undefined); }
  catch (cause) { error.value = accountError(cause) || errorText(cause); busy.value = false; return; }
  toast('Đã đổi mật khẩu.');
  // The old session ends with the old password, so sign in again with the new one.
  try { await login(props.userName, fresh.value); emit('done'); } catch { emit('signedOut'); }
}
</script>

<template>
  <ModalDialog title="Đổi mật khẩu" @close="emit('close')">
    <form id="password-form" class="form" @submit.prevent="save">
      <div v-if="token" class="notice warning"><div>Đây là mật khẩu tạm, hoặc mật khẩu đã dùng quá 90 ngày. Hãy đặt mật khẩu mới chỉ mình bạn biết để vào hệ thống.</div></div>
      <label v-if="!known" class="field">Mật khẩu hiện tại<input v-model="current" class="input" type="password" autocomplete="current-password" required /></label>
      <label class="field">Mật khẩu mới<input v-model="fresh" class="input" type="password" autocomplete="new-password" required /><span class="hint">{{ passwordRules }}</span></label>
      <label class="field">Nhập lại mật khẩu mới<input v-model="again" class="input" type="password" autocomplete="new-password" required /></label>
      <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="emit('close')">Hủy</button><button form="password-form" class="btn primary" :disabled="busy">{{ busy ? 'Đang đổi…' : 'Đổi mật khẩu' }}</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 10px; }
.notice { margin: 0; }
</style>
