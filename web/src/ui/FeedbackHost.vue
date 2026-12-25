<script setup lang="ts">
import { confirmation, dismissToast, toasts } from '../core/feedback';
import ModalDialog from './ModalDialog.vue';
</script>

<template>
  <TransitionGroup tag="div" name="toast" class="toasts" aria-live="polite">
    <div v-for="item in toasts" :key="item.id" class="toast" :class="item.tone">
      <i class="pi" :class="item.tone === 'ok' ? 'pi-check-circle' : 'pi-exclamation-circle'" aria-hidden="true" />
      <span>{{ item.text }}</span>
      <button type="button" class="icon-btn" aria-label="Đóng thông báo" @click="dismissToast(item.id)"><i class="pi pi-times" /></button>
    </div>
  </TransitionGroup>
  <ModalDialog v-if="confirmation" :title="confirmation.title" @close="confirmation.resolve(false)">
    <p>{{ confirmation.body }}</p>
    <template #footer>
      <button type="button" class="btn" @click="confirmation.resolve(false)">Không, giữ lại</button>
      <button type="button" class="btn danger solid" @click="confirmation.resolve(true)">{{ confirmation.action }}</button>
    </template>
  </ModalDialog>
</template>

<style scoped>
.toasts { position: fixed; right: 20px; bottom: 20px; z-index: 60; display: grid; gap: 8px; width: min(400px, calc(100vw - 32px)); }
.toast { display: flex; align-items: center; gap: 12px; padding: 8px 8px 8px 16px; border-radius: var(--radius-sm); background: var(--surface); border: 1px solid var(--line); box-shadow: var(--shadow); font-size: .93rem; }
.toast span { flex: 1; }
.toast.ok > .pi { color: var(--brand-text); }
.toast.critical > .pi { color: var(--critical); }
@media (max-width: 900px) { .toasts { right: 16px; bottom: 80px; } }
</style>
