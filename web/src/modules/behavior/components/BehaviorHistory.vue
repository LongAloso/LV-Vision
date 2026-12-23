<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { errorText, http } from '../../../core/api/http';
import type { Behavior } from '../../../core/api/types';
import { formatDateTime, severityLabel } from '../../../core/labels';
import ModalDialog from '../../../ui/ModalDialog.vue';
import StateBlock from '../../../ui/StateBlock.vue';
import StatusPill from '../../../ui/StatusPill.vue';
import { parameterName, toRows } from '../domain/parameters';

const props = defineProps<{ behavior: Behavior }>();
defineEmits<{ close: [] }>();
const versions = ref<(Behavior & { createdAt?: string })[] | null>(null); const error = ref('');
async function load() {
  error.value = '';
  try { versions.value = (await http.get(`/alertservice/behaviors/${props.behavior.id}/history`)).data.items; }
  catch (cause) { error.value = errorText(cause); }
}
onMounted(load);
</script>

<template>
  <ModalDialog :title="`Lịch sử ${behavior.nameVi}`" @close="$emit('close')">
    <StateBlock v-if="!versions" :kind="error ? 'error' : 'loading'" :text="error" @retry="load" />
    <ol v-else><li v-for="item in versions" :key="item.id">
      <div class="top"><strong>{{ item.version }}</strong><span v-if="item.createdAt" class="muted small num">{{ formatDateTime(item.createdAt) }}</span><StatusPill :tone="item.isActive ? 'ok' : 'muted'" :text="item.isActive ? 'Đang bật' : 'Đã tắt'" /></div>
      <p>{{ item.nameVi }}, mức {{ severityLabel(item.severity).text.toLowerCase() }}, vùng {{ item.zoneType }}</p>
      <dl v-if="toRows(item.parameters).length"><div v-for="row in toRows(item.parameters)" :key="row.key"><dt>{{ parameterName(row.key) || row.key }}</dt><dd class="num">{{ row.value }}</dd></div></dl>
      <p v-else class="muted small">Không có tham số.</p>
    </li></ol>
  </ModalDialog>
</template>

<style scoped>
ol { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
li { display: grid; gap: 6px; } li + li { padding-top: 12px; border-top: 1px solid var(--line); }
.top { display: flex; align-items: center; gap: 12px; } .top .pill { margin-left: auto; }
dl { margin: 0; } dl div { display: flex; justify-content: space-between; gap: 10px; padding: 3px 0; }
dt { color: var(--slate); } dd { margin: 0; font-weight: 700; overflow-wrap: anywhere; }
</style>
