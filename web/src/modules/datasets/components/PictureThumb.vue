<script setup lang="ts">
/** A small picture with its boxes. Fetched with the token, once it comes near the screen. */
import { onMounted, onUnmounted, ref } from 'vue';
import { evidenceUrl } from '../../../core/api/http';
import StatusPill from '../../../ui/StatusPill.vue';
import { stateOf, type Picture } from '../domain/datasets';

const props = defineProps<{ picture: Picture }>();
const element = ref<HTMLElement | null>(null); const url = ref(''); const lost = ref(false);
let gone = false;
const observer = new IntersectionObserver(async ([entry]) => {
  if (!entry.isIntersecting) return;
  observer.disconnect();
  try {
    const loaded = await evidenceUrl(`/modelservice/pictures/${props.picture.id}/file?small=true`);
    if (gone) URL.revokeObjectURL(loaded); else url.value = loaded;
  } catch { lost.value = true; }
}, { rootMargin: '300px' });
onMounted(() => observer.observe(element.value!));
onUnmounted(() => { gone = true; observer.disconnect(); URL.revokeObjectURL(url.value); });
</script>

<template>
  <div ref="element" class="thumb">
    <div class="shot">
      <svg v-if="url" :viewBox="`0 0 ${picture.width} ${picture.height}`" aria-hidden="true">
        <image :href="url" :width="picture.width" :height="picture.height" />
        <rect v-for="(item, index) in picture.boxes" :key="index" :class="item.by" :x="item.box[0]" :y="item.box[1]" :width="item.box[2] - item.box[0]" :height="item.box[3] - item.box[1]" />
      </svg>
      <span v-else-if="lost" class="muted small">Mất file</span>
    </div>
    <div class="about"><StatusPill v-bind="stateOf(picture)" /><span class="muted small">{{ picture.source }}</span></div>
  </div>
</template>

<style scoped>
.thumb { display: grid; gap: 5px; min-width: 0; }
.shot { display: grid; place-items: center; aspect-ratio: 4 / 3; overflow: hidden; border-radius: var(--radius-sm); background: var(--wall); }
svg { width: 100%; height: 100%; }
rect { fill: none; stroke: #2ee58f; stroke-width: 2; vector-effect: non-scaling-stroke; }
rect.AI { stroke: #ffb84d; stroke-dasharray: 5 3; }
.about { display: flex; align-items: center; gap: 6px; min-width: 0; }
.about .small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
