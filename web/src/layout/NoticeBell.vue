<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { http } from '../core/api/http';
import type { Notification } from '../core/api/types';
import { toastError } from '../core/feedback';
import { severityLabel, timeAgo } from '../core/labels';
import { bellOn, toggleBell } from '../core/sound';
import { liveNotification } from '../core/websocket/live';
import StateBlock from '../ui/StateBlock.vue';

const route = useRoute(); const router = useRouter();
const root = ref<HTMLElement | null>(null);
const open = ref(false);
const items = ref<Notification[]>([]);
const unread = ref(0);
const state = ref<'loading' | 'ready' | 'error'>('loading');

async function load() {
  try {
    const { data } = await http.get('/notificationservice/notifications?pageSize=10');
    items.value = data.items; unread.value = data.unreadCount; state.value = 'ready';
  } catch { if (!items.value.length) state.value = 'error'; }
}
async function markRead(item: Notification) {
  if (item.isRead) return;
  await http.put(`/notificationservice/notifications/${item.id}/read`);
  item.isRead = true; unread.value = Math.max(0, unread.value - 1);
}
async function openItem(item: Notification) {
  open.value = false;
  await router.push({ path: '/alerts', query: { id: item.alertId } });
  markRead(item).catch(toastError);
}
async function markShownRead() {
  try { await Promise.all(items.value.map(markRead)); await load(); } catch (cause) { toastError(cause); }
}
function closeOutside(event: Event) { if (!root.value?.contains(event.target as Node)) open.value = false; }
watch(() => route.path, () => { open.value = false; });
watch(liveNotification, item => {
  if (!item || items.value.some(old => old.id === item.id)) return;
  items.value = [item, ...items.value].slice(0, 10); unread.value++; state.value = 'ready';
});
onMounted(() => { load(); document.addEventListener('pointerdown', closeOutside); });
onUnmounted(() => document.removeEventListener('pointerdown', closeOutside));
</script>

<template>
  <div ref="root" class="bell" @keydown.esc="open = false">
    <button type="button" class="icon-btn" :aria-label="`Thông báo, ${unread} chưa đọc`" :aria-expanded="open" @click="open = !open">
      <i class="pi pi-bell" /><span v-if="unread" :key="unread" class="count num">{{ unread > 99 ? '99+' : unread }}</span>
    </button>
    <Transition name="pop">
    <div v-if="open" class="panel">
      <header><h2>Thông báo</h2><button v-if="items.some(item => !item.isRead)" type="button" class="link" @click="markShownRead">Đánh dấu đã đọc</button></header>
      <StateBlock v-if="state !== 'ready'" :kind="state" @retry="load" />
      <StateBlock v-else-if="!items.length" kind="empty" icon="pi-bell" title="Chưa có thông báo" />
      <button v-for="item in items" :key="item.id" type="button" class="item" :class="{ unread: !item.isRead }" @click="openItem(item)">
        <span class="dot" :class="severityLabel(item.severity).tone" />
        <span><strong>{{ item.title }}</strong><small>{{ severityLabel(item.severity).text }}, {{ timeAgo(item.createdAt).toLowerCase() }}<span v-if="!item.isRead">, chưa đọc</span></small></span>
      </button>
      <footer><span>Chuông khi có cảnh báo nghiêm trọng</span><button type="button" class="link" :aria-pressed="bellOn" @click="toggleBell"><i class="pi" :class="bellOn ? 'pi-volume-up' : 'pi-volume-off'" aria-hidden="true" /> {{ bellOn ? 'Đang bật' : 'Đang tắt' }}</button></footer>
    </div>
    </Transition>
  </div>
</template>

<style scoped>
.bell { position: relative; }
.count { position: absolute; top: 2px; right: -2px; min-width: 18px; padding: 0 5px; border-radius: 9px; background: #b8303a; color: #fff; font-size: .7rem; line-height: 18px; font-weight: 700; animation: bump .3s var(--ease); }
.icon-btn { position: relative; }
.panel { position: absolute; right: 0; top: 48px; z-index: 40; width: 370px; max-height: min(540px, 75dvh); overflow: auto; background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); }
header { position: sticky; top: 0; display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; background: var(--surface); border-bottom: 1px solid var(--line); }
footer { position: sticky; bottom: 0; display: flex; justify-content: space-between; gap: 10px; padding: 8px 12px; background: var(--surface); border-top: 1px solid var(--line); font-size: .88rem; }
.item { display: flex; gap: 12px; width: 100%; padding: 8px 12px; border: 0; border-bottom: 1px solid var(--line); background: none; text-align: left; }
.item:last-child { border-bottom: 0; }
.item:hover { background: var(--surface-hover); }
.item strong { display: block; font-size: .92rem; font-weight: 600; }
.item.unread strong { font-weight: 750; }
.item small { color: var(--slate); font-size: .84rem; }
.dot { flex: none; width: 9px; height: 9px; margin-top: 7px; border-radius: 50%; background: var(--slate); }
.dot.critical { background: var(--critical); } .dot.warning { background: var(--warning-mark); } .dot.info { background: var(--info); }
@media (max-width: 720px) { .panel { position: fixed; inset: 64px 12px auto; width: auto; } }
</style>
