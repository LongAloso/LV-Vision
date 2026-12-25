<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { session } from '../core/auth/session';

const route = useRoute();
defineEmits<{ signOut: []; changePassword: [] }>();
const root = ref<HTMLElement | null>(null); const open = ref(false);
const name = computed(() => session.user?.fullName || session.user?.userName || 'Người dùng');
const account = computed(() => session.user?.userName || '');
const initials = computed(() => { const words = name.value.trim().split(/\s+/); return (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.value.slice(0, 2)).toUpperCase(); });
function closeOutside(event: Event) { if (!root.value?.contains(event.target as Node)) open.value = false; }
watch(() => route.path, () => { open.value = false; });
onMounted(() => document.addEventListener('pointerdown', closeOutside));
onUnmounted(() => document.removeEventListener('pointerdown', closeOutside));
</script>

<template>
  <div ref="root" class="user" @keydown.esc="open = false">
    <button type="button" class="who" :aria-expanded="open" @click="open = !open">
      <span class="avatar" aria-hidden="true">{{ initials }}</span>
      <span class="names"><strong>{{ name }}</strong><small v-if="account && account !== name">{{ account }}</small></span>
      <i class="pi pi-chevron-down" aria-hidden="true" />
    </button>
    <Transition name="pop"><div v-if="open" class="panel"><button type="button" @click="open = false; $emit('changePassword')"><i class="pi pi-key" aria-hidden="true" />Đổi mật khẩu</button><button type="button" @click="$emit('signOut')"><i class="pi pi-sign-out" aria-hidden="true" />Đăng xuất</button></div></Transition>
  </div>
</template>

<style scoped>
.user { position: relative; margin-left: 4px; }
.who { display: flex; align-items: center; gap: 8px; height: 34px; padding: 0 9px 0 4px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface-2); text-align: left; }
.who:hover { border-color: var(--line-strong); }
.avatar { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: #097d49; color: #fff; font-size: .8rem; font-weight: 700; }
.names { display: grid; line-height: 1.15; } .names strong { font-size: .9rem; } .names small { color: var(--slate); font-size: .8rem; }
.who > .pi { font-size: .75rem; }
.panel { position: absolute; right: 0; top: 40px; z-index: 40; min-width: 170px; padding: 4px; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); box-shadow: var(--shadow); }
.panel button { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 34px; padding: 0 10px; border: 0; border-radius: var(--radius-sm); background: none; }
.panel button:hover { background: var(--surface-hover); }
</style>
