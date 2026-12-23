<script setup lang="ts">
import { computed } from 'vue';
const props = defineProps<{ page: number; pageSize: number; total: number }>();
defineEmits<{ change: [page: number] }>();
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
</script>

<template>
  <nav class="pages" aria-label="Phân trang">
    <span class="total">{{ total }} bản ghi</span>
    <button type="button" class="icon-btn" aria-label="Trang đầu" :disabled="page <= 1" @click="$emit('change', 1)"><i class="pi pi-angle-double-left" /></button>
    <button type="button" class="icon-btn" aria-label="Trang trước" :disabled="page <= 1" @click="$emit('change', page - 1)"><i class="pi pi-angle-left" /></button>
    <span class="num"><b>{{ page }}</b> / {{ pages }}</span>
    <button type="button" class="icon-btn" aria-label="Trang sau" :disabled="page >= pages" @click="$emit('change', page + 1)"><i class="pi pi-angle-right" /></button>
    <button type="button" class="icon-btn" aria-label="Trang cuối" :disabled="page >= pages" @click="$emit('change', pages)"><i class="pi pi-angle-double-right" /></button>
  </nav>
</template>

<style scoped>
.pages { display: flex; align-items: center; justify-content: flex-end; gap: 2px; padding: 3px 8px; border-top: 1px solid var(--line); color: var(--slate); font-size: .9rem; }
.total { margin-right: 8px; }
.num b { display: inline-block; min-width: 26px; margin-right: 2px; padding: 1px 6px; border: 1px solid var(--brand); border-radius: var(--radius-sm); color: var(--brand-text); text-align: center; }
.icon-btn:disabled { opacity: .35; }
</style>
