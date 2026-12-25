<script setup lang="ts">
/** A password box with a button to read what was typed. */
import { ref } from 'vue';
defineProps<{ label: string; hint?: string; fresh?: boolean; required?: boolean }>();
const value = defineModel<string>({ required: true });
const shown = ref(false);
</script>

<template>
  <label class="field">{{ label }}
    <span class="box"><input v-model="value" class="input" :aria-label="label" :type="shown ? 'text' : 'password'" :autocomplete="fresh ? 'new-password' : 'off'" autocapitalize="none" spellcheck="false" :required="required" />
      <button type="button" class="icon-btn" :aria-label="shown ? 'Giấu mật khẩu' : 'Hiện mật khẩu'" :aria-pressed="shown" @click="shown = !shown"><i class="pi" :class="shown ? 'pi-eye-slash' : 'pi-eye'" /></button></span>
    <span v-if="hint" class="hint">{{ hint }}</span>
  </label>
</template>

<style scoped>
.box { position: relative; display: block; } .box .input { padding-right: calc(var(--control) + 8px); }
.box .icon-btn { position: absolute; right: 1px; top: 1px; width: calc(var(--control) - 2px); height: calc(var(--control) - 2px); }
</style>
