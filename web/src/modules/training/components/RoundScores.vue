<script setup lang="ts">
/** The score after each round. Hover, touch or arrow keys read one round. */
import { computed, ref } from 'vue';
import { bestRound, durationText, scoreText, type Round } from '../domain/trainings';

const props = defineProps<{ rounds: Round[]; wanted: number }>();
const active = ref<number | null>(null);
/** The whole training is the width, so that one sees how far it is. */
const x = (round: number) => props.wanted > 1 ? (round - 1) / (props.wanted - 1) * 100 : 50;
const y = (score: number) => 100 - score * 100;
const line = computed(() => props.rounds.map(item => `${x(item.round)},${y(item.score)}`).join(' '));
const best = computed(() => bestRound(props.rounds)!);
const current = computed(() => active.value === null ? null : props.rounds[active.value] ?? null);
const shown = computed(() => current.value ?? best.value);
const summary = computed(() => `Điểm sau từng vòng. Cao nhất: vòng ${best.value.round}, ${scoreText(best.value.score)}. Dùng phím mũi tên trái, phải để xem từng vòng.`);
const last = () => props.rounds.length - 1;
function point(event: PointerEvent) {
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  active.value = Math.max(0, Math.min(last(), Math.round((event.clientX - box.left) / box.width * (props.wanted - 1))));
}
const move = (step: number) => { active.value = Math.max(0, Math.min(last(), (active.value ?? (step > 0 ? -1 : last() + 1)) + step)); };
</script>

<template>
  <figure>
    <figcaption>Điểm sau từng vòng, đo trên phần chỉnh</figcaption>
    <div class="chart">
      <div class="scale num" aria-hidden="true"><span>100%</span><span>50%</span><span>0%</span></div>
      <div class="plot" role="img" tabindex="0" :aria-label="summary" @pointermove="point" @pointerdown="point" @pointerleave="active = null" @blur="active = null"
        @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)" @keydown.esc="active = null">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polyline v-if="rounds.length > 1" :points="line" /></svg>
        <div v-if="current" class="cross" :style="{ left: `${x(current.round)}%` }" />
        <div class="dot" :style="{ left: `${x(shown.round)}%`, top: `${y(shown.score)}%` }" />
        <div class="tip" :class="{ quiet: !current }" :style="{ left: `clamp(70px, ${x(shown.round)}%, calc(100% - 70px))`, top: `${y(shown.score)}%` }">
          <strong class="num">{{ scoreText(shown.score) }}</strong> {{ current ? `vòng ${shown.round}` : `cao nhất, vòng ${shown.round}` }}</div>
        <small class="num first">Vòng 1</small><small v-if="wanted > 1" class="num end">Vòng {{ wanted }}</small>
      </div>
    </div>
    <span class="sr-only" aria-live="polite">{{ current ? `Vòng ${current.round}: ${scoreText(current.score)}` : '' }}</span>
    <details><summary class="link">Xem dạng bảng</summary><div class="rows"><table class="table"><thead><tr><th>Vòng</th><th class="numeric">Điểm</th><th class="numeric">Mất</th></tr></thead>
      <tbody><tr v-for="item in rounds" :key="item.round"><td>{{ item.round }}</td><td class="numeric">{{ scoreText(item.score) }}</td><td class="numeric">{{ durationText(item.seconds) }}</td></tr></tbody></table></div></details>
  </figure>
</template>

<style scoped>
figure { margin: 0; }
figcaption { font-weight: 700; font-size: .9rem; }
.chart { display: flex; gap: 10px; padding: 34px 0 28px; }
.scale { display: flex; flex-direction: column; justify-content: space-between; height: 158px; margin: -9px 0; color: var(--slate); font-size: .82rem; line-height: 18px; text-align: right; }
.plot { position: relative; flex: 1; min-width: 0; height: 140px; border-bottom: 1px solid var(--line-strong); touch-action: pan-y;
  background: linear-gradient(var(--line) 0 0) 0 0 / 100% 1px no-repeat, linear-gradient(var(--line) 0 0) 0 50% / 100% 1px no-repeat; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
polyline { fill: none; stroke: var(--chart); stroke-width: 2px; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.dot { position: absolute; width: 9px; height: 9px; border-radius: 50%; background: var(--chart); box-shadow: 0 0 0 2px var(--surface); transform: translate(-50%, -50%); }
.cross { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--line-strong); }
.tip { position: absolute; transform: translate(-50%, calc(-100% - 9px)); padding: 3px 8px; border-radius: var(--radius-sm); background: var(--ink); color: var(--bg); font-size: .84rem; white-space: nowrap; pointer-events: none; }
.tip.quiet { background: none; color: var(--ink-2); }
small { position: absolute; top: calc(100% + 7px); color: var(--slate); font-size: .8rem; }
.first { left: 0; } .end { right: 0; }
summary { cursor: pointer; width: fit-content; }
.rows { max-height: 260px; overflow: auto; margin-top: 8px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
</style>
