<script setup lang="ts">
import { ref, watch } from 'vue';
import { errorText, http } from '../../../core/api/http';
import { formatDateTime } from '../../../core/labels';
import StateBlock from '../../../ui/StateBlock.vue';
import { actionIcon, actionText, fieldLines } from '../domain/history';
import type { Change } from '../domain/types';

/** `stamp` changes after every save, to read the history again. */
const props = defineProps<{ of: 'users' | 'roles'; id: string; stamp: number }>();
const items = ref<Change[] | null>(null); const error = ref('');
async function load() {
  const asked = props.id; error.value = '';
  try { const { data } = await http.get<Change[]>(`/identityservice/api/${props.of}/${asked}/changes`); if (asked === props.id) items.value = data; }
  catch (cause) { if (asked === props.id) error.value = errorText(cause); }
}
watch(() => [props.id, props.stamp], ([id], old) => { if (id !== old?.[0]) items.value = null; load(); }, { immediate: true });
</script>

<template>
  <StateBlock v-if="error" kind="error" :text="error" @retry="load" />
  <StateBlock v-else-if="!items" kind="loading" />
  <StateBlock v-else-if="!items.length" kind="empty" icon="pi-history" title="Chưa có thay đổi nào" text="Lịch sử được ghi từ khi có tính năng này, nên những lần sửa trước đó không có ở đây." />
  <ol v-else><li v-for="item in items" :key="item.id">
    <i class="pi" :class="actionIcon(item.action)" aria-hidden="true" />
    <div><strong>{{ actionText(item.action) }}</strong><small>{{ formatDateTime(item.atUtc) }}, bởi {{ item.actorName || 'hệ thống' }}</small>
      <p v-for="line in fieldLines(item)" :key="line">{{ line }}</p><p v-if="item.reason" class="muted">Lý do: {{ item.reason }}</p></div>
  </li></ol>
</template>

<style scoped>
ol { margin: 0; padding: 0; list-style: none; }
li { display: flex; gap: 12px; padding: 9px 2px; border-bottom: 1px solid var(--line); } li:last-child { border-bottom: 0; }
li > .pi { margin-top: 4px; color: var(--brand-text); }
li > div { min-width: 0; overflow-wrap: anywhere; } small { margin-left: 10px; color: var(--slate); font-size: .87rem; }
</style>
