<script setup lang="ts">
/** Alerts per day (or per week for long periods). Hover, touch or arrow keys read one bar. */
import { computed, ref } from 'vue';
import { bucketName, scaleTop, shortDay, toBuckets } from '../domain/report';

const props = defineProps<{ daily: { day: string; count: number }[] }>();
const buckets = computed(() => toBuckets(props.daily));
const top = computed(() => scaleTop(Math.max(0, ...buckets.value.map(item => item.count))));
const weekly = computed(() => props.daily.length > 92);
const active = ref<number | null>(null);
const current = computed(() => active.value === null ? null : buckets.value[active.value] || null);
const tipLeft = computed(() => `clamp(85px, ${((active.value ?? 0) + .5) / buckets.value.length * 100}%, calc(100% - 85px))`);
const busiest = computed(() => buckets.value.reduce((best, item) => item.count > best.count ? item : best, buckets.value[0]));
const summary = computed(() => `Biểu đồ cảnh báo theo ${weekly.value ? 'tuần' : 'ngày'}. Nhiều nhất: ${bucketName(busiest.value)}, ${busiest.value.count} cảnh báo. Dùng phím mũi tên trái, phải để xem từng cột.`);
/** About six date labels whatever the length, always including the last bar. */
const labelled = computed(() => {
  const last = buckets.value.length - 1; const step = Math.max(1, Math.ceil(last / 6));
  return new Set(buckets.value.map((_, i) => last - i * step).filter(i => i >= 0));
});
function point(event: PointerEvent) {
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  active.value = Math.max(0, Math.min(buckets.value.length - 1, Math.floor((event.clientX - box.left) / box.width * buckets.value.length)));
}
function move(step: number) { active.value = Math.max(0, Math.min(buckets.value.length - 1, (active.value ?? buckets.value.length - (step > 0 ? 1 : 0)) + step)); }
</script>

<template>
  <figure v-if="buckets.length">
    <div class="chart">
      <div class="scale num" aria-hidden="true"><span>{{ top }}</span><span>{{ top / 2 }}</span><span>0</span></div>
      <div class="plot" role="img" tabindex="0" :aria-label="summary" @pointermove="point" @pointerdown="point" @pointerleave="active = null" @blur="active = null"
        @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)" @keydown.esc="active = null">
        <div v-for="(item, index) in buckets" :key="item.from" class="column" :class="{ active: active === index }">
          <div v-if="item.count" class="bar" :style="{ height: `${item.count / top * 100}%`, animationDelay: `${index * 8}ms` }" />
          <small v-if="labelled.has(index)" class="num">{{ shortDay(item.from) }}</small>
        </div>
        <div v-if="current" class="tip" :style="{ left: tipLeft }"><strong class="num">{{ current.count }} cảnh báo</strong><span>{{ bucketName(current) }}</span></div>
      </div>
    </div>
    <span class="sr-only" aria-live="polite">{{ current ? `${bucketName(current)}: ${current.count} cảnh báo` : '' }}</span>
    <details><summary class="link">Xem dạng bảng</summary>
      <div class="rows"><table class="table"><thead><tr><th>{{ weekly ? 'Tuần' : 'Ngày' }}</th><th class="numeric">Số cảnh báo</th></tr></thead>
        <tbody><tr v-for="item in buckets" :key="item.from"><td>{{ bucketName(item) }}</td><td class="numeric">{{ item.count }}</td></tr></tbody></table></div></details>
  </figure>
</template>

<style scoped>
figure { margin: 0; }
.chart { display: flex; gap: 10px; padding: 44px 0 30px; }
.scale { display: flex; flex-direction: column; justify-content: space-between; margin: -9px 0; height: 238px; color: var(--slate); font-size: .82rem; text-align: right; line-height: 18px; }
.plot { position: relative; flex: 1; min-width: 0; height: 220px; display: flex; border-bottom: 1px solid var(--line-strong); touch-action: pan-y;
  background: linear-gradient(var(--line) 0 0) 0 0 / 100% 1px no-repeat, linear-gradient(var(--line) 0 0) 0 50% / 100% 1px no-repeat; }
.column { position: relative; flex: 1; min-width: 0; display: flex; align-items: flex-end; justify-content: center; }
.column.active { background: color-mix(in srgb, var(--ink) 8%, transparent); }
.bar { width: calc(100% - 2px); max-width: 24px; min-height: 3px; border-radius: 4px 4px 0 0; background: var(--chart); transform-origin: bottom; animation: grow-up .45s var(--ease) backwards; transition: height .35s var(--ease); }
small { position: absolute; top: calc(100% + 7px); left: 50%; transform: translateX(-50%); color: var(--slate); font-size: .8rem; white-space: nowrap; }
.column:last-of-type small { left: auto; right: 0; transform: none; }
.tip { position: absolute; bottom: calc(100% + 4px); transform: translateX(-50%); display: grid; padding: 5px 8px; border-radius: var(--radius-sm); background: var(--ink); color: var(--bg); font-size: .84rem; white-space: nowrap; pointer-events: none; }
summary { cursor: pointer; width: fit-content; }
.rows { max-height: 320px; overflow: auto; margin-top: 8px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
</style>
