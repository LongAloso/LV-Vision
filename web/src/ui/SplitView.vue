<script setup lang="ts">
/** A list, with what was picked from it on the right. On a phone the picked item takes the whole screen. */
defineProps<{ open: boolean; full?: boolean }>();
</script>

<template>
  <div class="split" :class="{ open, full }">
    <div class="list"><slot name="list" /></div>
    <section v-if="open" class="detail" aria-label="Chi tiết"><slot /></section>
  </div>
</template>

<style scoped>
.split { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; align-items: stretch; }
.split.open { grid-template-columns: 290px minmax(0, 1fr); }
.split.open.full { grid-template-columns: minmax(0, 1fr); } .split.open.full > .list { display: none; }
.list, .detail { min-width: 0; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); }
.detail { display: flex; flex-direction: column; animation: fade var(--normal); }
.split.open > .list { position: sticky; top: var(--sticky-top); align-self: start; max-height: calc(100dvh - var(--sticky-top) - 8px); overflow: auto; scrollbar-width: thin; }
@media (max-width: 1000px) { .split.open { grid-template-columns: minmax(0, 1fr); } .split.open > .list { display: none; } }
</style>
