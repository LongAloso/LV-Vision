<script setup lang="ts">
/** The last step before the server changes an account or a role: what will happen, and the password of whoever does it. */
import { ref } from 'vue';
import { errorText } from '../../../core/api/http';
import ModalDialog from '../../../ui/ModalDialog.vue';
import SecretField from '../../../ui/SecretField.vue';
import { accountError } from '../domain/access';

const props = defineProps<{
  title: string; action: string; text?: string; lines?: string[]; danger?: boolean;
  /** Offers a box for the reason, which goes into the history. */
  withReason?: boolean;
  /** Changing your own name or email needs no password. */
  noPassword?: boolean;
  work: (config: { headers: Record<string, string> }, reason: string | null) => Promise<unknown>;
}>();
const emit = defineEmits<{ close: []; done: [] }>();
const password = ref(''); const reason = ref(''); const error = ref(''); const busy = ref(false);
async function run() {
  busy.value = true; error.value = '';
  try { await props.work({ headers: props.noPassword ? {} : { 'X-Reauth-Password': password.value } }, reason.value.trim() || null); emit('done'); }
  catch (cause) { error.value = accountError(cause) || errorText(cause); password.value = ''; }
  finally { busy.value = false; }
}
</script>

<template>
  <ModalDialog :title="title" @close="emit('close')">
    <form id="confirm-change" class="form" autocomplete="off" @submit.prevent="run">
      <ul v-if="lines?.length"><li v-for="line in lines" :key="line">{{ line }}</li></ul>
      <p v-if="text">{{ text }}</p>
      <label v-if="withReason" class="field">Lý do (không bắt buộc)<input v-model="reason" class="input" maxlength="300" placeholder="Ví dụ: trực thay ca đêm" /></label>
      <SecretField v-if="!noPassword" v-model="password" label="Mật khẩu của bạn, để xác nhận" required />
      <div v-if="error" class="notice critical" role="alert"><div>{{ error }}</div></div>
    </form>
    <template #footer><button type="button" class="btn" @click="emit('close')">Hủy</button><button form="confirm-change" class="btn" :class="danger ? 'danger solid' : 'primary'" :disabled="busy">{{ busy ? 'Đang làm…' : action }}</button></template>
  </ModalDialog>
</template>

<style scoped>
.form { display: grid; gap: 12px; } .notice { margin: 0; }
ul { margin: 0; padding: 8px 12px 8px 28px; border: 1px solid var(--line); border-radius: var(--radius-sm); background: var(--surface-2); overflow-wrap: anywhere; }
</style>
