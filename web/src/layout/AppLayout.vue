<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { canOpen, logout, session } from '../core/auth/session';
import { cameras, detectorDown, fleetError, fleetLoaded, restingCount, watchedCount, startFleetPolling, stopFleetPolling } from '../core/stores/fleet';
import { theme, toggleTheme } from '../core/theme';
import { receiveAlert, receiveCamera, receiveNotification } from '../core/websocket/live';
import { useWebSocket } from '../core/websocket/useWebSocket';
import { criticalWaiting } from '../core/stores/critical';
import ChangePassword from '../modules/accounts/ChangePassword.vue';
import BrandMark from '../ui/BrandMark.vue';
import CriticalBand from './CriticalBand.vue';
import { navGroups, tabPaths } from './navigation';
import NoticeBell from './NoticeBell.vue';
import SideMenu from './SideMenu.vue';
import UserMenu from './UserMenu.vue';

const route = useRoute(); const router = useRouter();
const menuOpen = ref(false);
const changingPassword = ref(false);
const groups = computed(() => navGroups
  .map(group => ({ ...group, items: group.items.filter(item => canOpen(item.permission)) }))
  .filter(group => group.items.length));
/** The pages next to the current one, as tabs above the content. */
const currentGroup = computed(() => groups.value.find(group => group.items.some(item => `${route.path}/`.startsWith(`${item.to}/`))));
const folded = ref(localStorage.getItem('lv-vision-menu') === 'closed');
const menu = ref<InstanceType<typeof SideMenu> | null>(null);
const searchBox = ref<HTMLInputElement | null>(null); const search = ref('');
const tabs = computed(() => groups.value.flatMap(group => group.items).filter(item => tabPaths.includes(item.to)));
const watching = computed(() => {
  if (!fleetLoaded.value) return { tone: 'muted', text: 'Đang kiểm tra camera…' };
  if (fleetError.value || detectorDown.value) return { tone: 'critical', text: 'Mất kết nối dịch vụ camera' };
  if (!cameras.value.length) return { tone: 'muted', text: 'Chưa có camera' };
  const text = `${watchedCount.value}/${cameras.value.length} camera đang giám sát${restingCount.value ? `, ${restingCount.value} ngoài giờ` : ''}`;
  const fine = watchedCount.value + restingCount.value;
  return { tone: fine === cameras.value.length ? 'ok' : fine ? 'warning' : 'critical', text };
});
function toggleMenu() { folded.value = !folded.value; localStorage.setItem('lv-vision-menu', folded.value ? 'closed' : 'open'); }
function findAlerts() {
  const q = search.value.trim();
  if (q) { router.push({ path: '/alerts', query: { q } }); search.value = ''; searchBox.value?.blur(); }
}
function shortcut(event: KeyboardEvent) {
  if (document.querySelector('dialog[open]')) return;
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && searchBox.value?.offsetParent) { event.preventDefault(); searchBox.value.focus(); }
  const typing = (event.target as HTMLElement).closest?.('input, textarea, select, [contenteditable]');
  if (event.key === '/' && !typing && !event.ctrlKey && !folded.value) { event.preventDefault(); menu.value?.focusSearch(); }
}
let sockets: { stop: () => void }[] = [];
function signOut() { logout(); router.push('/login'); }
/** A long row of tabs scrolls inside itself; the current one stays in sight. */
const strip = ref<HTMLElement | null>(null);
watch(() => route.path, () => { menuOpen.value = false; });
watch([() => route.path, strip], async () => {
  await document.fonts.ready; // the tabs grow when the font arrives
  strip.value?.querySelector('.router-link-active')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}, { flush: 'post' });
onMounted(() => {
  if (canOpen('Alert.Read')) sockets.push(useWebSocket('/ws/alerts', receiveAlert));
  if (canOpen('Camera.Read')) { sockets.push(useWebSocket('/ws/cameras', receiveCamera)); startFleetPolling(); }
  sockets.push(useWebSocket('/ws/notifications', receiveNotification));
  document.addEventListener('keydown', shortcut);
});
onUnmounted(() => { sockets.forEach(item => item.stop()); stopFleetPolling(); document.removeEventListener('keydown', shortcut); });
</script>

<template>
  <div class="shell" :class="{ folded, alarm: criticalWaiting.length }">
    <a class="skip" href="#main">Tới nội dung chính</a>
    <header class="topbar">
      <button type="button" class="icon-btn wide-only" :aria-label="folded ? 'Mở menu' : 'Thu menu'" :title="folded ? 'Mở menu' : 'Thu menu'" aria-controls="menu" :aria-expanded="!folded" @click="toggleMenu"><i class="pi pi-bars" /></button>
      <RouterLink to="/cameras" class="brand"><BrandMark /><span>LV <b>Vision</b></span></RouterLink>
      <p v-if="currentGroup" class="crumbs"><span>{{ currentGroup.title }}</span><i class="pi pi-angle-right" aria-hidden="true" /><strong>{{ route.meta.title }}</strong></p>
      <div class="topbar-actions">
        <RouterLink v-if="canOpen('Camera.Read')" to="/cameras" class="pill watching" :class="[watching.tone, { fine: watching.tone === 'ok' }]">{{ watching.text }}</RouterLink>
        <form v-if="canOpen('Alert.Read')" class="search find" role="search" @submit.prevent="findAlerts"><i class="pi pi-search" aria-hidden="true" /><input ref="searchBox" v-model="search" class="input" type="search" aria-label="Tìm cảnh báo" placeholder="Tìm cảnh báo theo camera, vùng" /><kbd aria-hidden="true">Ctrl K</kbd></form>
        <NoticeBell />
        <button type="button" class="icon-btn wide-only" :aria-label="theme === 'dark' ? 'Dùng giao diện sáng' : 'Dùng giao diện tối'" :title="theme === 'dark' ? 'Giao diện sáng' : 'Giao diện tối'" @click="toggleTheme"><i class="pi" :class="theme === 'dark' ? 'pi-sun' : 'pi-moon'" /></button>
        <UserMenu class="wide-only" @sign-out="signOut" @change-password="changingPassword = true" />
      </div>
    </header>
    <CriticalBand v-if="canOpen('Alert.Read')" />
    <Transition name="fade"><div v-if="menuOpen" class="scrim" @click="menuOpen = false" /></Transition>
    <aside id="menu" class="sidebar" :class="{ open: menuOpen }" @keydown.esc="menuOpen = false">
      <SideMenu ref="menu" :groups="groups" />
      <RouterLink v-if="canOpen('Camera.Read')" to="/cameras" class="foot" :class="watching.tone"><i aria-hidden="true" />{{ watching.text }}</RouterLink>
      <div class="account">
        <strong>{{ session.user?.fullName || session.user?.userName }}</strong>
        <button type="button" class="btn small" @click="toggleTheme"><i class="pi" :class="theme === 'dark' ? 'pi-sun' : 'pi-moon'" />{{ theme === 'dark' ? 'Giao diện sáng' : 'Giao diện tối' }}</button>
        <button type="button" class="btn small" @click="changingPassword = true"><i class="pi pi-key" />Đổi mật khẩu</button>
        <button type="button" class="btn small" @click="signOut"><i class="pi pi-sign-out" />Đăng xuất</button>
      </div>
    </aside>
    <div class="workspace">
      <nav v-if="currentGroup" ref="strip" class="strip" :aria-label="`Các trang trong ${currentGroup.title}`"><RouterLink v-for="item in currentGroup.items" :key="item.to" :to="item.to"><i class="pi" :class="item.icon" aria-hidden="true" />{{ item.label }}</RouterLink></nav>
      <main id="main" class="main"><RouterView /></main>
    </div>
    <ChangePassword v-if="changingPassword" :user-name="session.user?.userName || ''" @close="changingPassword = false" @done="changingPassword = false" @signed-out="signOut" />
    <nav class="tabbar" aria-label="Chuyển trang nhanh">
      <RouterLink v-for="item in tabs" :key="item.to" :to="item.to"><i class="pi" :class="item.icon" aria-hidden="true" />{{ item.to === '/cameras' ? 'Camera' : item.label }}</RouterLink>
      <button type="button" aria-controls="menu" :aria-expanded="menuOpen" @click="menuOpen = !menuOpen"><i class="pi pi-bars" aria-hidden="true" />Menu</button>
    </nav>
  </div>
</template>

<style scoped>
.shell { --under: calc(var(--topbar) + var(--band, 0px)); display: grid; grid-template: auto 1fr / 236px minmax(0, 1fr); min-height: 100dvh; transition: grid-template-columns var(--normal) var(--ease); }
.shell.alarm { grid-template-rows: auto auto 1fr; }
.shell.folded { grid-template-columns: 0px minmax(0, 1fr); }
.shell.folded .sidebar { visibility: hidden; transform: translateX(-100%); }
.skip { position: fixed; top: -60px; left: 12px; z-index: 70; padding: 10px 16px; background: var(--brand); color: var(--on-brand); border-radius: var(--radius-sm); }
.skip:focus { top: 12px; }
.topbar { grid-column: 1 / -1; position: sticky; top: 0; z-index: 30; display: flex; align-items: center; gap: 10px; height: var(--topbar); padding: 0 10px; background: var(--bar); border-bottom: 1px solid var(--line); }
.topbar > .icon-btn, .topbar-actions > .icon-btn { color: var(--ink); }
/* The width makes the page name after it start on the right edge of the 236px menu. */
.brand { display: flex; align-items: center; gap: 12px; flex: none; min-width: 160px; margin: 0 8px 0 4px; font-size: 1.24rem; font-weight: 700; }
.brand svg { width: 34px; }
.brand b { color: var(--brand-text); }
.crumbs { display: flex; align-items: center; gap: 9px; color: var(--ink-2); font-size: .92rem; white-space: nowrap; }
.crumbs strong { color: var(--ink); } .crumbs .pi { font-size: .85rem; }
.topbar-actions { display: flex; align-items: center; gap: 5px; margin-left: auto; min-width: 0; }
.watching { padding: 4px 12px; margin-right: 6px; }
.shell:not(.folded) .watching.fine { display: none; }
.find { width: 280px; margin-right: 4px; }
.find .input { border-color: var(--line); padding-right: 58px; }
.find kbd { position: absolute; right: 7px; top: calc(var(--control) / 2 - 9px); padding: 0 5px; border: 1px solid var(--line); border-radius: 3px; color: var(--ink-2); font: .78rem/16px var(--mono); }
.sidebar { position: sticky; top: var(--under); height: calc(100dvh - var(--under)); display: flex; flex-direction: column; width: 236px; background: var(--surface); border-right: 1px solid var(--line); transition: transform var(--normal) var(--ease), visibility var(--normal); }
.foot { display: flex; align-items: center; gap: 9px; flex: none; min-height: 30px; padding: 0 10px; border-top: 1px solid var(--line); color: var(--ink-2); font-size: .88rem; }
.foot i { width: 13px; height: 13px; border-radius: 50%; background: var(--slate); }
.foot.ok i { background: var(--brand); } .foot.warning i { background: var(--warning-mark); } .foot.critical i { background: var(--critical-mark); }
.workspace { display: flex; flex-direction: column; min-width: 0; }
.strip { position: sticky; top: var(--under); z-index: 20; display: flex; flex: none; gap: 4px; padding: 0 8px; overflow-x: auto; scrollbar-width: none; background: var(--bg); border-bottom: 1px solid var(--line); }
.strip a { display: flex; flex: none; align-items: center; gap: 9px; height: 37px; padding: 0 13px; position: relative; color: var(--ink-2); font-size: .95rem; white-space: nowrap; }
.strip a::after { content: ''; position: absolute; inset: auto 0 0; height: 2px; background: var(--brand); transform: scaleX(0); transition: transform var(--normal) var(--ease); }
.strip a:hover { color: var(--ink); }
.strip a.router-link-active { color: var(--brand-text); }
.strip a.router-link-active::after { transform: none; }
.main { flex: 1; display: flex; flex-direction: column; min-width: 0; padding: 8px; }
.main > :deep(*) { min-width: 0; }
.tabbar, .account { display: none; }
@media (max-width: 1240px) { .crumbs { display: none; } }
@media (max-width: 900px) {
  .shell, .shell.folded { grid-template-columns: minmax(0, 1fr); }
  .sidebar, .shell.folded .sidebar { position: fixed; inset: 0 auto 0 0; height: auto; z-index: 50; width: min(300px, 84vw); visibility: hidden; transform: translateX(-100%); }
  .sidebar.open, .shell.folded .sidebar.open { visibility: visible; transform: none; }
  .scrim { position: fixed; inset: 0; z-index: 45; background: #0008; }
  .brand { min-width: 0; margin-left: 2px; } .brand span { display: none; }
  .topbar .watching, .shell:not(.folded) .watching.fine { display: inline-flex; margin: 0; }
  .topbar-actions { flex: 1; } .topbar-actions > .bell { margin-left: auto; }
  .find, .wide-only, .strip, .foot { display: none; }
  .account { display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 16px calc(14px + env(safe-area-inset-bottom)); border-top: 1px solid var(--line); }
  .account strong { flex: 1 0 100%; }
  .account .btn { flex: 1; }
  .main { padding: 10px 10px 90px; }
  .tabbar { position: fixed; inset: auto 0 0; z-index: 40; display: flex; padding-bottom: env(safe-area-inset-bottom); background: var(--bar); border-top: 1px solid var(--line); }
  .tabbar > * { flex: 1; display: grid; justify-items: center; gap: 3px; padding: 9px 4px; border: 0; background: none; color: var(--slate); font-size: .8rem; font-weight: 700; }
  .tabbar .router-link-active { color: var(--brand-text); }
  .tabbar .pi { font-size: 1.15rem; }
}
</style>
