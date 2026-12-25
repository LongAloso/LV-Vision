<script setup lang="ts">
import axios from 'axios';
import { computed, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { errorText } from '../../core/api/http';
import { login } from '../../core/auth/session';
import ChangePassword from '../accounts/ChangePassword.vue';
import BrandMark from '../../ui/BrandMark.vue';

const router = useRouter(); const route = useRoute();
const name = ref(''); const password = ref('');
const showPassword = ref(false); const busy = ref(false); const error = ref('');
/** Set when the password is right but must be changed before anything else. */
const changeToken = ref('');
const sessionEnded = computed(() => route.query.reason === 'session');

async function enter() {
  const next = String(route.query.next || '');
  await router.push(/^\/(?!\/)/.test(next) ? next : '/cameras');
}
function startOver() { changeToken.value = ''; password.value = ''; }
async function submit() {
  busy.value = true; error.value = '';
  try {
    changeToken.value = await login(name.value.trim(), password.value);
    if (!changeToken.value) await enter();
  } catch (cause) {
    // The server gives the same answer for a wrong password and for an account locked after too many tries.
    const status = axios.isAxiosError(cause) ? cause.response?.status : 0;
    error.value = status === 429 ? 'Đăng nhập quá nhiều lần trong một phút. Hãy đợi một phút rồi thử lại.' : status === 401
      ? 'Sai tên đăng nhập hoặc mật khẩu. Nếu đã nhập sai nhiều lần, tài khoản bị khóa tạm một lúc.' : errorText(cause);
  }
  finally { busy.value = false; }
}
</script>

<template>
  <main class="login">
    <form class="panel" @submit.prevent="submit">
      <div class="brand"><BrandMark /><span>LV <b>Vision</b></span></div>
      <div><h1>Đăng nhập</h1><p class="muted">Xem camera và xử lý cảnh báo an toàn.</p></div>
      <div v-if="sessionEnded && !error" class="notice" role="status"><div>Phiên trước đã hết hạn, hoặc tài khoản vừa được quản trị viên thay đổi. Hãy đăng nhập lại.</div></div>
      <label class="field">Tên đăng nhập hoặc email<input v-model="name" class="input" autocomplete="username" autocapitalize="none" autofocus required /></label>
      <div class="field"><label for="password">Mật khẩu</label>
        <div class="password">
          <input id="password" v-model="password" class="input" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" required />
          <button type="button" class="icon-btn" :aria-label="showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'" @click="showPassword = !showPassword"><i class="pi" :class="showPassword ? 'pi-eye-slash' : 'pi-eye'" /></button>
        </div>
      </div>
      <div v-if="error" class="notice critical" role="alert"><i class="pi pi-exclamation-circle" /><div>{{ error }}</div></div>
      <button class="btn primary block" :disabled="busy">{{ busy ? 'Đang đăng nhập…' : 'Đăng nhập' }}</button>
      <p class="muted small">Quên mật khẩu? Hãy liên hệ quản trị viên hệ thống.</p>
    </form>
    <ChangePassword v-if="changeToken" :user-name="name.trim()" :token="changeToken" :known="password" @close="startOver" @done="enter" @signed-out="startOver" />
  </main>
</template>

<style scoped>
.login { min-height: 100dvh; display: grid; place-items: center; padding: 24px 16px; }
.panel { animation: rise .4s var(--ease); width: min(420px, 100%); display: grid; gap: 16px; padding: 30px; --control: 38px; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; box-shadow: var(--shadow); }
.brand { display: flex; align-items: center; gap: 14px; font-size: 1.45rem; font-weight: 750; letter-spacing: -.02em; margin-bottom: 6px; }
.brand svg { width: 58px; }
.brand b { font-weight: inherit; color: var(--brand-text); }
.notice { margin: 0; }
.password { position: relative; }
.password .input { padding-right: 48px; }
.password .icon-btn { position: absolute; right: 0; top: -1px; }
.panel h1 { font-size: 1.3rem; }
@media (max-width: 480px) { .panel { padding: 26px 20px; --control: 44px; } }
</style>
