<script setup lang="ts">
/** The loading, error and empty states of any list or panel. */
defineProps<{ kind: 'loading' | 'error' | 'empty'; title?: string; text?: string; icon?: string }>();
defineEmits<{ retry: [] }>();
</script>

<template>
  <div class="state" :role="kind === 'error' ? 'alert' : 'status'">
    <i class="pi" :class="kind === 'loading' ? 'pi-spinner pi-spin' : kind === 'error' ? 'pi-exclamation-triangle' : icon || 'pi-inbox'" aria-hidden="true" />
    <strong>{{ title || (kind === 'loading' ? 'Đang tải…' : kind === 'error' ? 'Không tải được dữ liệu' : 'Chưa có dữ liệu') }}</strong>
    <p v-if="text">{{ text }}</p>
    <button v-if="kind === 'error'" type="button" class="btn small" @click="$emit('retry')">Thử lại</button>
    <slot />
  </div>
</template>

<style scoped>
.state { display: grid; justify-items: center; gap: 8px; padding: 44px 14px; text-align: center; animation: fade var(--normal) .08s backwards; }
.state > .pi { font-size: 1.5rem; color: var(--slate); margin-bottom: 4px; }
.state p { color: var(--slate); max-width: 46ch; margin-bottom: 6px; }
</style>
