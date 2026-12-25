<script setup lang="ts">
/** Native dialog: the browser keeps focus inside it and closes it with Esc. */
import { onMounted, onUnmounted, ref } from 'vue';
defineProps<{ title: string; wide?: boolean }>();
const emit = defineEmits<{ close: [] }>();
const element = ref<HTMLDialogElement | null>(null);
let dialog: HTMLDialogElement | null = null;
onMounted(() => { dialog = element.value; dialog?.showModal(); });
/** Vue has already let go of it: show it once more, out of reach of clicks and keys, while it fades away. */
onUnmounted(() => {
  if (!dialog) return;
  const gone = dialog;
  gone.removeAttribute('open'); gone.classList.add('leaving'); gone.inert = true;
  document.body.append(gone);
  window.setTimeout(() => gone.remove(), 150);
});
</script>

<template>
  <dialog ref="element" class="dialog" :class="{ wide }" :aria-label="title" @cancel.prevent="emit('close')" @mousedown.self="emit('close')">
    <div class="sheet">
      <header>
        <h2>{{ title }}</h2>
        <button type="button" class="icon-btn" aria-label="Đóng" @click="emit('close')"><i class="pi pi-times" /></button>
      </header>
      <div class="content"><slot /></div>
      <footer v-if="$slots.footer"><slot name="footer" /></footer>
    </div>
  </dialog>
</template>

<style scoped>
.dialog { width: min(560px, calc(100vw - 32px)); max-height: calc(100dvh - 32px); overflow: hidden; padding: 0; border: 1px solid var(--line); border-radius: var(--radius); background: var(--surface); color: var(--ink); box-shadow: 0 24px 70px #0006; }
.dialog.wide { width: min(860px, calc(100vw - 32px)); }
.dialog::backdrop { background: #0a1210a8; }
.dialog[open] { animation: rise .22s var(--ease); }
.dialog[open]::backdrop { animation: fade .2s; }
.dialog.leaving { position: fixed; inset: 0; z-index: 80; display: block; margin: auto; box-shadow: 0 0 0 200vmax #0a1210a8; animation: fade-out .15s ease-in forwards; }
.sheet { display: flex; flex-direction: column; max-height: calc(100dvh - 32px); }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 42px; padding: 5px 8px 5px 16px; background: var(--surface-2); border-bottom: 1px solid var(--line); }
.content { overflow: auto; padding: 16px; }
footer { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; padding: 10px 16px; border-top: 1px solid var(--line); }
@media (max-width: 720px) {
  .dialog, .dialog.wide { width: 100vw; max-width: 100vw; max-height: 94dvh; margin: auto 0 0; border-radius: 16px 16px 0 0; }
  .sheet { max-height: 94dvh; }
  .dialog[open] { animation: sheet .28s var(--ease); }
  .dialog.leaving { margin: auto 0 0; animation-name: fade-out, sheet-out; }
  footer > :deep(.btn) { flex: 1; }
}
</style>
