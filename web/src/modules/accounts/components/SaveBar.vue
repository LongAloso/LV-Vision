<script setup lang="ts">
defineProps<{ lines: string[] }>();
defineEmits<{ save: []; discard: [] }>();
</script>

<template>
  <Transition name="bar"><div v-if="lines.length" class="save" role="status">
    <p><strong>Chưa lưu.</strong> {{ lines.join('. ') }}</p>
    <div><button type="button" class="btn" @click="$emit('discard')">Bỏ thay đổi</button><button type="button" class="btn primary" @click="$emit('save')">Lưu…</button></div>
  </div></Transition>
</template>

<style scoped>
.save { position: sticky; bottom: 0; z-index: 5; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 16px; margin-top: auto; padding: 8px 12px; border-top: 1px solid var(--line); border-radius: 0 0 var(--radius) var(--radius); background: var(--surface-2); }
.save p { flex: 1 1 260px; min-width: 0; overflow-wrap: anywhere; font-size: .92rem; } .save > div { display: flex; gap: 6px; }
.bar-enter-active { animation: rise .2s var(--ease); } .bar-leave-active { animation: fade-out .12s forwards; }
@media (max-width: 900px) { .save { bottom: 66px; } .save > div, .save .btn { flex: 1; } }
</style>
