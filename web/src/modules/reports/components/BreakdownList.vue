<script setup lang="ts">
import { computed } from 'vue';
const props = defineProps<{ title: string; rows: { key: string; name: string; note?: string; count: number }[] }>();
const sum = computed(() => props.rows.reduce((total, item) => total + item.count, 0));
const peak = computed(() => Math.max(1, ...props.rows.map(item => item.count)));
const share = (count: number) => `${Math.round(count / Math.max(1, sum.value) * 100)}%`;
</script>

<template>
  <section class="card">
    <div class="card-head"><h2>{{ title }}</h2></div>
    <ul v-if="rows.length"><li v-for="item in rows" :key="item.key">
      <div><span><strong>{{ item.name }}</strong><small v-if="item.note" class="muted">{{ item.note }}</small></span><span class="num"><strong>{{ item.count }}</strong> <span class="muted">{{ share(item.count) }}</span></span></div>
      <div class="track" aria-hidden="true"><span :style="{ width: `${item.count / peak * 100}%` }" /></div>
    </li></ul>
    <p v-else class="muted none">Không có cảnh báo trong khoảng này.</p>
  </section>
</template>

<style scoped>
ul { margin: 0; padding: 12px 12px; list-style: none; display: grid; gap: 10px; }
li > div:first-child { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 6px; }
li strong { overflow-wrap: anywhere; } small { display: block; }
.track span { display: block; height: 8px; min-width: 4px; border-radius: 0 4px 4px 0; background: var(--chart); transform-origin: left; animation: grow-right .45s var(--ease) backwards; transition: width .35s var(--ease); }
.none { padding: 12px; }
</style>
