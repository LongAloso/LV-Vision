<script setup lang="ts">
import type { Tone } from '../core/labels';
defineProps<{ tone: Tone; text: string }>();
</script>

<template><span class="pill" :class="tone">{{ text }}</span></template>
