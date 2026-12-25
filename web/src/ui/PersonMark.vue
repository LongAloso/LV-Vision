<script setup lang="ts">
/** The round mark with the first letters of a name. */
import { initials } from '../core/labels';
defineProps<{ name: string; big?: boolean; off?: boolean }>();
</script>

<template><span class="mark" :class="{ big, off }" aria-hidden="true">{{ initials(name) }}</span></template>

<style scoped>
.mark { display: grid; place-items: center; flex: none; width: 28px; height: 28px; border-radius: 50%; background: #097d49; color: #fff; font-size: .8rem; font-weight: 700; }
.mark.big { width: 62px; height: 62px; font-size: 1.5rem; }
.mark.off { background: #5a6575; }
</style>
