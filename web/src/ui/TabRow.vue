<script setup lang="ts">
/** Tabs inside a page. Arrow keys move between them, as people using a keyboard expect. */
import { onMounted, ref, watch } from 'vue';
const props = defineProps<{ tabs: { id: string; label: string; icon?: string }[]; label: string }>();
const current = defineModel<string>({ required: true });
const row = ref<HTMLElement | null>(null);
/** On a narrow screen the row scrolls sideways: keep the current tab in sight, without moving the page. */
function reveal() {
  const box = row.value; const tab = box?.children[props.tabs.findIndex(item => item.id === current.value)] as HTMLElement | undefined;
  if (box && tab) box.scrollLeft = tab.offsetLeft - (box.clientWidth - tab.offsetWidth) / 2;
}
onMounted(reveal); watch(current, reveal, { flush: 'post' });
function step(event: KeyboardEvent, by: number) {
  event.preventDefault();
  const next = (props.tabs.findIndex(tab => tab.id === current.value) + by + props.tabs.length) % props.tabs.length;
  current.value = props.tabs[next].id;
  (row.value?.children[next] as HTMLElement).focus();
}
</script>

<template>
  <div ref="row" class="tabs" role="tablist" :aria-label="label" @keydown.right="step($event, 1)" @keydown.left="step($event, -1)">
    <button v-for="tab in tabs" :key="tab.id" type="button" role="tab" :aria-selected="tab.id === current" :tabindex="tab.id === current ? 0 : -1" @click="current = tab.id"><i v-if="tab.icon" class="pi" :class="tab.icon" aria-hidden="true" />{{ tab.label }}</button>
  </div>
</template>

<style scoped>
.tabs { position: relative; display: flex; flex: none; gap: 4px; padding: 0 8px; overflow-x: auto; scrollbar-width: none; border-bottom: 1px solid var(--line); }
button { position: relative; display: flex; flex: none; align-items: center; gap: 8px; min-height: 37px; padding: 0 12px; border: 0; background: none; color: var(--ink-2); font-size: .95rem; white-space: nowrap; }
button::after { content: ''; position: absolute; inset: auto 0 0; height: 2px; background: var(--brand); transform: scaleX(0); transition: transform var(--normal) var(--ease); }
button:hover { color: var(--ink); }
button[aria-selected='true'] { color: var(--brand-text); }
button[aria-selected='true']::after { transform: none; }
button:focus-visible { outline-offset: -3px; }
@media (max-width: 720px) { button { min-height: 44px; } }
</style>
