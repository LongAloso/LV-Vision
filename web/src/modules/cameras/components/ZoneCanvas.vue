<script setup lang="ts">
/** The camera picture with its zones on top. With `draft` set, the points can be placed and moved. */
import { computed, ref } from 'vue';
import type { Point } from '../domain/geometry';

export interface DrawnZone { id: string; name: string; points: Point[]; enabled: boolean }
const props = defineProps<{ image: string; zones: DrawnZone[]; draft: Point[] | null; clashes: DrawnZone[]; highlighted: string }>();
const emit = defineEmits<{ 'update:draft': [points: Point[]]; size: [width: number, height: number] }>();
const size = ref({ width: 0, height: 0 });
const selected = ref<number | null>(null);
let dragging: number | null = null;
/** Letting go of a dragged point also sends a click to the picture; that click must not add a point. */
let ignoreClick = false;

const unit = computed(() => Math.max(1, size.value.width / 960));
const toPoints = (points: Point[]) => points.map(point => point.join(',')).join(' ');
const top = (points: Point[]) => points.reduce((best, point) => point[1] < best[1] ? point : best, points[0]);
const middles = computed(() => (props.draft?.length || 0) < 3 ? [] : props.draft!.map((point, index) => {
  const next = props.draft![(index + 1) % props.draft!.length];
  return [(point[0] + next[0]) / 2, (point[1] + next[1]) / 2] as Point;
}));

function loaded(event: Event) {
  const { naturalWidth, naturalHeight } = event.target as HTMLImageElement;
  if (naturalWidth === size.value.width && naturalHeight === size.value.height) return;
  size.value = { width: naturalWidth, height: naturalHeight };
  emit('size', naturalWidth, naturalHeight);
}
const clamp = (value: number, max: number) => Math.max(0, Math.min(max, Math.round(value)));
function at(event: MouseEvent, svg: SVGSVGElement): Point {
  const box = svg.getBoundingClientRect();
  return [clamp((event.clientX - box.left) * size.value.width / box.width, size.value.width),
    clamp((event.clientY - box.top) * size.value.height / box.height, size.value.height)];
}
function replace(index: number, point: Point) { emit('update:draft', props.draft!.map((old, i) => i === index ? point : old)); }
function add(event: MouseEvent) {
  if (ignoreClick || !props.draft || event.target !== event.currentTarget) return;
  selected.value = props.draft.length;
  emit('update:draft', [...props.draft, at(event, event.currentTarget as SVGSVGElement)]);
}
function grab(event: PointerEvent, index: number) {
  dragging = index; selected.value = index;
  (event.currentTarget as Element).closest('svg')!.setPointerCapture(event.pointerId);
}
function split(event: PointerEvent, index: number) {
  const points = [...props.draft!]; points.splice(index + 1, 0, middles.value[index].map(Math.round) as Point);
  emit('update:draft', points); grab(event, index + 1);
}
function release() { if (dragging !== null) ignoreClick = true; dragging = null; }
function move(event: PointerEvent) { if (dragging !== null && props.draft) replace(dragging, at(event, event.currentTarget as SVGSVGElement)); }
function key(event: KeyboardEvent, index: number) {
  const step = (event.shiftKey ? 40 : 8) * unit.value;
  const shift = ({ ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] } as Record<string, Point>)[event.key];
  const [x, y] = props.draft![index];
  if (shift) replace(index, [clamp(x + shift[0], size.value.width), clamp(y + shift[1], size.value.height)]);
  else if (event.key === 'Delete' || event.key === 'Backspace') emit('update:draft', props.draft!.filter((_, i) => i !== index));
  else return;
  event.preventDefault();
}
</script>

<template>
  <div class="canvas">
    <img :src="image" alt="Khung hình camera" @load="loaded" />
    <svg v-if="size.width" :viewBox="`0 0 ${size.width} ${size.height}`" :class="{ editing: draft }" role="group"
         :aria-label="draft ? 'Bấm lên hình để thêm điểm. Dùng phím mũi tên để dời điểm đang chọn, phím Delete để xóa.' : 'Các vùng giám sát trên hình'"
         @click="add" @pointerdown.capture="ignoreClick = false" @pointermove="move" @pointerup="release" @pointercancel="release">
      <defs>
        <pattern id="zone-clash" :width="10 * unit" :height="10 * unit" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect :width="5 * unit" :height="10 * unit" fill="#ff5c66" /></pattern>
        <clipPath v-if="draft" id="zone-draft"><polygon :points="toPoints(draft)" /></clipPath>
      </defs>
      <g v-for="zone in zones" :key="zone.id" class="zone" :class="{ off: !zone.enabled, faded: draft || (highlighted && highlighted !== zone.id) }">
        <polygon :points="toPoints(zone.points)" />
        <text v-if="zone.points.length" :x="top(zone.points)[0]" :y="Math.max(20 * unit, top(zone.points)[1] - 10 * unit)" :font-size="17 * unit" :stroke-width="4 * unit">{{ zone.name }}</text>
      </g>
      <template v-if="draft">
        <polygon v-for="zone in clashes" :key="`clash-${zone.id}`" :points="toPoints(zone.points)" fill="url(#zone-clash)" clip-path="url(#zone-draft)" opacity=".75" pointer-events="none" />
        <polygon v-if="draft.length > 2" class="draft" :points="toPoints(draft)" /><polyline v-else class="draft" :points="toPoints(draft)" />
        <circle v-for="(point, index) in middles" :key="`m${index}`" class="middle" :cx="point[0]" :cy="point[1]" :r="6 * unit" @pointerdown.stop.prevent="split($event, index)" @click.stop><title>Kéo để thêm điểm ở giữa cạnh</title></circle>
        <g v-for="(point, index) in draft" :key="index" class="corner" :class="{ selected: selected === index }" tabindex="0" role="button" :aria-label="`Điểm ${index + 1}`" @focus="selected = index" @keydown="key($event, index)" @pointerdown.stop="grab($event, index)" @click.stop>
          <circle :cx="point[0]" :cy="point[1]" :r="22 * unit" fill="transparent" /><circle class="dot" :cx="point[0]" :cy="point[1]" :r="9 * unit" />
        </g>
      </template>
    </svg>
  </div>
</template>

<style scoped>
.canvas { position: relative; line-height: 0; background: #000; }
img { display: block; width: 100%; height: auto; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; }
svg.editing { cursor: crosshair; touch-action: none; }
polygon, polyline, .middle, .dot { vector-effect: non-scaling-stroke; }
.zone { pointer-events: none; }
.zone polygon { fill: #10c57238; stroke: #10c572; stroke-width: 2.5; }
.zone.off polygon { fill: #ffffff14; stroke: #cbd5d1; stroke-dasharray: 7 6; }
.zone.faded { opacity: .5; }
.zone text { fill: #fff; stroke: #0b1311; paint-order: stroke; font-weight: 700; }
.draft { fill: #10c57240; stroke: #10c572; stroke-width: 3; pointer-events: none; }
polyline.draft { fill: none; }
.corner, .middle { cursor: grab; }
.dot { fill: #fff; stroke: #08713f; stroke-width: 3; }
.selected .dot { fill: #10c572; stroke: #fff; }
.corner:focus-visible { outline: none; } .corner:focus-visible .dot { stroke: #ffd166; stroke-width: 5; }
.middle { fill: #0b1311b3; stroke: #fff; stroke-width: 1.5; }
</style>
