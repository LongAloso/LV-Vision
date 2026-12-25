<script setup lang="ts">
/** The menu on the left: groups that fold away, and a box to find a page by name. */
import { computed, reactive, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import type { NavItem } from './navigation';
import { plain, plannedItems } from './navigation';

const props = defineProps<{ groups: { title: string; items: NavItem[] }[] }>();
const router = useRouter();
const key = 'lv-vision-menu-folded';
let saved: string[] = [];
try { saved = JSON.parse(localStorage.getItem(key) || '[]'); } catch { /* every group stays open */ }
const folded = reactive(new Set<string>(Array.isArray(saved) ? saved : []));
watch(folded, value => localStorage.setItem(key, JSON.stringify([...value])));

const query = ref(''); const box = ref<HTMLInputElement | null>(null);
const shown = computed(() => {
  const text = plain(query.value.trim());
  return !text ? props.groups : props.groups
    .map(group => ({ ...group, items: group.items.filter(item => plain(`${group.title} ${item.label}`).includes(text)) }))
    .filter(group => group.items.length);
});
const isOpen = (title: string) => !!query.value.trim() || !folded.has(title);
function fold(title: string) { if (!folded.delete(title)) folded.add(title); }
function openFirst() {
  const first = shown.value[0]?.items[0];
  if (query.value.trim() && first) { router.push(first.to); query.value = ''; box.value?.blur(); }
}
defineExpose({ focusSearch: () => box.value?.focus() });
</script>

<template>
  <div class="find search"><i class="pi pi-search" aria-hidden="true" /><input ref="box" v-model="query" class="input" type="search" aria-label="Tìm trong menu" placeholder="Tìm trong menu…" @keydown.enter="openFirst" /><kbd aria-hidden="true">/</kbd></div>
  <nav aria-label="Menu chính">
    <section v-for="group in shown" :key="group.title">
      <h2><button type="button" :aria-expanded="isOpen(group.title)" @click="fold(group.title)">{{ group.title }}<i class="pi" :class="isOpen(group.title) ? 'pi-minus' : 'pi-plus'" aria-hidden="true" /></button></h2>
      <div class="fold" :class="{ open: isOpen(group.title) }"><div><RouterLink v-for="item in group.items" :key="item.to" :to="item.to" class="nav-item"><i class="pi" :class="item.icon" aria-hidden="true" />{{ item.label }}</RouterLink></div></div>
    </section>
    <p v-if="!shown.length" class="none">Không có trang nào tên như vậy.</p>
    <section v-if="!query.trim()">
      <h2><button type="button" :aria-expanded="folded.has('planned')" @click="fold('planned')">Sắp có ({{ plannedItems.length }})<i class="pi" :class="folded.has('planned') ? 'pi-minus' : 'pi-plus'" aria-hidden="true" /></button></h2>
      <div class="fold" :class="{ open: folded.has('planned') }"><div><ul><li v-for="item in plannedItems" :key="item">{{ item }}</li></ul></div></div>
    </section>
  </nav>
</template>

<style scoped>
.find { flex: none; margin: 6px; width: auto; }
.find kbd { position: absolute; right: 8px; top: calc(var(--control) / 2 - 9px); padding: 0 6px; border: 1px solid var(--line); border-radius: 3px; color: var(--slate); font: .8rem/16px var(--mono); }
.find .input { border-color: var(--line); }
nav { flex: 1; overflow: auto; padding: 0 8px 16px; scrollbar-width: thin; }
section { margin-bottom: 8px; }
h2 button { display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 26px; padding: 0 6px 0 4px; border: 0; background: none; color: var(--slate); font-size: .84rem; font-weight: 700; letter-spacing: .02em; text-transform: uppercase; text-align: left; }
.fold { display: grid; grid-template-rows: 0fr; visibility: hidden; opacity: 0; transition: grid-template-rows var(--normal) var(--ease), opacity var(--normal), visibility var(--normal); }
.fold.open { grid-template-rows: 1fr; visibility: visible; opacity: 1; }
.fold > div { min-height: 0; overflow: hidden; }
.fold:not(.open) > div, .fold:not(.open) a { pointer-events: none; }
h2 button:hover { color: var(--ink); }
h2 .pi { font-size: .72rem; }
.nav-item { display: flex; align-items: center; gap: 10px; min-height: 28px; margin-left: 4px; padding: 0 8px; border-left: 3px solid transparent; border-radius: var(--radius-sm); color: var(--ink-2); font-size: .95rem; }
.nav-item:hover { background: var(--surface-hover); color: var(--ink); }
.nav-item.router-link-active { background: var(--brand-tint); border-color: var(--brand); color: var(--brand-text); font-weight: 700; }
ul { margin: 0; padding: 0 0 0 38px; list-style: none; color: var(--slate); font-size: .92rem; }
li { padding: 2px 0; }
.none { padding: 10px 6px; color: var(--slate); }
@media (max-width: 900px) { .nav-item { min-height: 42px; font-size: 1rem; } h2 button { min-height: 36px; } .find kbd { display: none; } }
</style>
