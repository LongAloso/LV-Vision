<script setup lang="ts">
import { computed } from 'vue';
import { menuOf } from '../domain/access';
const props = defineProps<{ permissions: string[] }>();
const groups = computed(() => menuOf(props.permissions));
</script>

<template>
  <p class="muted small">Menu bên trái sẽ có những trang sau.</p>
  <div class="groups"><section v-for="group in groups" :key="group.title"><h3>{{ group.title }}</h3><ul><li v-for="item in group.items" :key="item.to"><i class="pi" :class="item.icon" aria-hidden="true" />{{ item.label }}</li></ul></section></div>
</template>

<style scoped>
.groups { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; margin-top: 8px; }
section { padding: 9px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
h3 { color: var(--slate); font-size: .84rem; text-transform: uppercase; }
ul { margin: 6px 0 0; padding: 0; list-style: none; } li { display: flex; align-items: center; gap: 10px; padding: 3px 0; }
</style>
