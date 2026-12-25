<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Alert, Page } from '../../../core/api/types';
import { alertStatusLabel, dwellText, severityLabel, timeAgo } from '../../../core/labels';
import { liveAlertTick } from '../../../core/websocket/live';
import { newcomers } from '../../behavior/domain/alerts';
import StateBlock from '../../../ui/StateBlock.vue';

const alerts = ref<Alert[]>([]);
const state = ref<'loading' | 'ready' | 'error'>('loading');
const error = ref('');
const now = ref(Date.now());
/** Alerts that came in while the page was open: they flash once so the eye finds them. */
const fresh = ref(new Set<string>());
let clock = 0;
async function load() {
  try {
    const items = (await http.get<Page<Alert>>('/alertservice/alerts?pageSize=10')).data.items;
    if (state.value === 'ready') fresh.value = newcomers(alerts.value, items);
    alerts.value = items;
    now.value = Date.now(); state.value = 'ready';
  } catch (cause) { error.value = errorText(cause); if (!alerts.value.length) state.value = 'error'; }
}
watch(liveAlertTick, load);
onMounted(() => { load(); clock = window.setInterval(() => { now.value = Date.now(); }, 30000); });
onUnmounted(() => window.clearInterval(clock));
</script>

<template>
  <aside class="card feed" aria-label="Cảnh báo mới nhất">
    <div class="card-head"><h2>Cảnh báo mới nhất</h2><RouterLink class="link" to="/alerts">Xem tất cả</RouterLink></div>
    <StateBlock v-if="state !== 'ready'" :kind="state" :text="error" @retry="load" />
    <StateBlock v-else-if="!alerts.length" kind="empty" icon="pi-check-circle" title="Chưa có cảnh báo" text="Khi có người vi phạm trong vùng giám sát, cảnh báo sẽ hiện ngay ở đây." />
    <ul v-else>
      <li v-for="item in alerts" :key="item.id" :class="{ fresh: fresh.has(item.id) }">
        <RouterLink :to="{ path: '/alerts', query: { id: item.id } }" :class="{ done: !['NEW', 'ASSIGNED', 'ACKNOWLEDGED'].includes(item.status) }">
          <span class="bar" :class="severityLabel(item.severity).tone" />
          <span class="text">
            <span class="top"><strong>{{ item.behaviorName }}</strong><time class="num" :datetime="item.detectedAt">{{ timeAgo(item.detectedAt, now) }}</time></span>
            <span class="where">{{ item.cameraName }}, {{ item.zoneId }}</span>
            <span class="where">{{ severityLabel(item.severity).text }}<template v-if="dwellText(item)">, {{ dwellText(item) }}</template><template v-if="item.status !== 'NEW'">, {{ alertStatusLabel(item.status).text.toLowerCase() }}</template></span>
          </span>
        </RouterLink>
      </li>
    </ul>
  </aside>
</template>

<style scoped>
.feed { align-self: start; position: sticky; top: var(--sticky-top); max-height: calc(100dvh - var(--sticky-top) - 10px); overflow: auto; }
.card-head { position: sticky; top: 0; background: var(--surface); z-index: 1; }
ul { margin: 0; padding: 0; list-style: none; }
li + li { border-top: 1px solid var(--line); }
li.fresh { animation: drop var(--normal) var(--ease), flash 2.4s ease-out; }
li a { display: flex; gap: 12px; padding: 8px 12px 8px 10px; }
li a:hover { background: var(--surface-hover); }
li a:focus-visible { outline-offset: -3px; }
li a.done { opacity: .7; }
.bar { flex: none; width: 4px; border-radius: 4px; background: var(--slate); }
.bar.critical { background: var(--critical); } .bar.warning { background: var(--warning-mark); } .bar.info { background: var(--info); }
.text { flex: 1; min-width: 0; display: grid; gap: 1px; }
.top { display: flex; justify-content: space-between; gap: 10px; }
.top strong { font-weight: 700; }
time { flex: none; font-size: .84rem; color: var(--slate); }
.where { font-size: .87rem; color: var(--slate); overflow-wrap: anywhere; }
@media (max-width: 1180px) { .feed { position: static; max-height: none; } }
</style>
