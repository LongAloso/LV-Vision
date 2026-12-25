<script setup lang="ts">
/** Stays on top of every page until someone opens the alert or says they have seen it. */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { timeAgo } from '../core/labels';
import { bellBlocked, bellOn, listenForFirstClick, toggleBell } from '../core/sound';
import { criticalWaiting, markSeen, startCritical, stopCritical } from '../core/stores/critical';

const route = useRoute();
const alert = computed(() => criticalWaiting.value[0]);
const more = computed(() => criticalWaiting.value.length - 1);
const now = ref(Date.now());
let clock = 0;
/** The menu and the page tabs sit right below the band, whose height depends on its text. */
const band = ref<HTMLElement | null>(null);
const root = document.documentElement;
const resized = new ResizeObserver(() => root.style.setProperty('--band', `${band.value?.offsetHeight ?? 0}px`));
/** Opening the alert from anywhere counts as seen. */
watch(() => route.path === '/alerts' && typeof route.query.id === 'string' ? route.query.id : '', id => { if (id) markSeen(id); });
watch(alert, () => { now.value = Date.now(); });
onMounted(() => {
  if (band.value) resized.observe(band.value);
  startCritical(); listenForFirstClick();
  if (route.path === '/alerts' && typeof route.query.id === 'string') markSeen(route.query.id);
  clock = window.setInterval(() => { now.value = Date.now(); }, 15000);
});
onUnmounted(() => { resized.disconnect(); root.style.removeProperty('--band'); stopCritical(); window.clearInterval(clock); });
</script>

<template>
  <section ref="band" class="band" :class="{ empty: !alert }" role="alert" aria-label="Cảnh báo nghiêm trọng">
    <template v-if="alert">
      <i class="pi pi-exclamation-triangle" aria-hidden="true" />
      <p><strong>{{ alert.behaviorName }}</strong> tại {{ alert.cameraName }}, {{ alert.zoneId }}
        <span>{{ timeAgo(alert.detectedAt, now) }}<template v-if="more">. Còn {{ more }} cảnh báo nghiêm trọng khác chưa xem</template></span>
        <span v-if="bellOn && bellBlocked">Trình duyệt chưa cho phát chuông. Bấm vào trang để bật tiếng.</span></p>
      <RouterLink class="btn small" :to="{ path: '/alerts', query: { id: alert.id } }">Mở cảnh báo</RouterLink>
      <button type="button" class="btn small plain" @click="markSeen(alert.id)">Đã xem</button>
      <button type="button" class="icon-btn" :aria-label="bellOn ? 'Tắt chuông' : 'Bật chuông'" :title="bellOn ? 'Tắt chuông' : 'Bật chuông'" @click="toggleBell"><i class="pi" :class="bellOn ? 'pi-volume-up' : 'pi-volume-off'" /></button>
    </template>
  </section>
</template>

<style scoped>
.band { grid-column: 1 / -1; position: sticky; top: var(--topbar); z-index: 25; display: flex; align-items: center; flex-wrap: wrap; gap: 6px 10px; padding: 9px 14px; background: #a3212b; color: #fff; animation: drop var(--normal) var(--ease); }
.band.empty { display: none; }
.band > .pi { font-size: 1.2rem; }
p { flex: 1 1 260px; min-width: 0; }
p span { display: block; font-size: .87rem; }
.btn { background: #fff; color: #7d141d; border-color: #fff; }
.btn.plain { background: transparent; color: #fff; }
.icon-btn { color: #fff; }
@media (max-width: 720px) { p { flex-basis: calc(100% - 40px); } .band .btn { flex: 1; } }
</style>
