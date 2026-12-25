<script setup lang="ts">
/** One picture with its boxes: drag to draw, drag a chosen box or its corners to change it, wheel to zoom. */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { byArea, cornersOf, drawn, middleOf, moved, stretched, zoomed, type Box, type Corners, type Spot, type View } from '../domain/boxes';

const props = defineProps<{ image: string; width: number; height: number; boxes: Box[]; classes: string[]; kind: number; selected: number | null; editable: boolean }>();
const emit = defineEmits<{ change: [boxes: Box[], run?: string]; select: [index: number | null] }>();
type Hold = { doing: 'draw' | 'move' | 'stretch'; from: Spot; corner: number; before: Corners | null; under: number | null };

const element = ref<SVGSVGElement | null>(null);
const shown = ref({ width: 1, height: 1 });
const view = ref<View>({ x: 0, y: 0, width: props.width, height: props.height });
/** How many points of the picture one point of the screen covers. */
const unit = computed(() => Math.max(view.value.width / shown.value.width, view.value.height / shown.value.height));
const hold = ref<Hold | null>(null); const live = ref<Corners | null>(null);
const size = computed(() => ({ width: props.width, height: props.height }));
const order = computed(() => byArea(props.boxes));
const cornersNow = (index: number) => hold.value && hold.value.doing !== 'draw' && index === props.selected && live.value ? live.value : props.boxes[index].box;
const observer = new ResizeObserver(([entry]) => { shown.value = { width: entry.contentRect.width || 1, height: entry.contentRect.height || 1 }; });
onMounted(() => observer.observe(element.value!));
onUnmounted(() => observer.disconnect());

function whole() { view.value = { x: 0, y: 0, ...size.value }; }
watch(() => props.image, () => { whole(); hold.value = null; live.value = null; });
function at(event: MouseEvent): Spot {
  const matrix = element.value!.getScreenCTM()!.inverse();
  return [event.clientX * matrix.a + matrix.e, event.clientY * matrix.d + matrix.f];
}
function wheel(event: WheelEvent) { view.value = zoomed(view.value, at(event), event.deltaY < 0 ? 1.25 : .8, size.value); }
function press(event: PointerEvent, index: number | null = null, corner = -1) {
  if (!props.editable || event.button !== 0 || !event.isPrimary) return;
  element.value!.setPointerCapture(event.pointerId);
  // A press on a box that is not chosen yet may also be the start of a new, smaller box inside it.
  const doing = corner >= 0 ? 'stretch' : index !== null && index === props.selected && !event.shiftKey ? 'move' : 'draw';
  hold.value = { doing, corner, from: at(event), under: index, before: doing === 'draw' ? null : props.boxes[props.selected!].box };
  live.value = hold.value.before;
}
function move(event: PointerEvent) {
  if (!hold.value) return;
  const { doing, from, corner, before } = hold.value; const to = at(event);
  live.value = doing === 'draw' ? drawn(from, to, size.value, Math.max(4, 6 * unit.value))
    : doing === 'move' ? moved(before!, to[0] - from[0], to[1] - from[1], size.value) : stretched(before!, corner, to, size.value);
}
function release() {
  const held = hold.value; const corners = live.value;
  hold.value = null; live.value = null;
  if (!held) return;
  if (held.doing !== 'draw') { if (String(corners) !== String(held.before)) replace(props.selected!, corners!); }
  else if (corners) add(corners);
  else emit('select', held.under);
}
function cancel() { hold.value = null; live.value = null; }
function add(corners: Corners) {
  emit('change', [...props.boxes, { kind: props.kind, box: corners, by: 'PERSON', confidence: null }]);
  emit('select', props.boxes.length);
}
function replace(index: number, corners: Corners, run?: string) {
  emit('change', props.boxes.map((item, i) => i === index ? { ...item, box: corners, by: 'PERSON', confidence: null } : item), run);
}
function text(item: Box) { return `${props.classes[item.kind]}${item.by === 'AI' ? `, AI ${Math.round((item.confidence ?? 0) * 100)}%` : ''}`; }

defineExpose({
  whole, cancel, focus: () => element.value?.focus({ preventScroll: true }),
  addInMiddle: () => add(middleOf(view.value)),
  /** The arrow keys: moves the chosen box, or its lower right corner. */
  nudge(x: number, y: number, corner: boolean, far: boolean) {
    if (props.selected === null) return;
    const step = Math.max(1, unit.value) * (far ? 10 : 2); const box = props.boxes[props.selected].box;
    replace(props.selected, corner ? stretched(box, 2, [box[2] + x * step, box[3] + y * step], size.value) : moved(box, x * step, y * step, size.value), `${corner} ${props.selected}`);
  },
});
</script>

<template>
  <svg ref="element" class="stage" :class="{ editable }" :viewBox="`${view.x} ${view.y} ${view.width} ${view.height}`" tabindex="-1" role="group" aria-label="Ảnh và các khung đã khoanh"
       @wheel.prevent="wheel" @pointerdown="press($event)" @pointermove="move" @pointerup="release" @pointercancel="cancel">
    <image v-if="image" :href="image" :width="width" :height="height" />
    <g v-for="index in order" :key="index" class="box" :class="[boxes[index].by, { selected: index === selected }]" :tabindex="editable ? 0 : undefined" :role="editable ? 'button' : 'img'" :aria-label="text(boxes[index])"
       @focus="emit('select', index)" @pointerdown.stop.prevent="press($event, index)">
      <rect :x="cornersNow(index)[0]" :y="cornersNow(index)[1]" :width="cornersNow(index)[2] - cornersNow(index)[0]" :height="cornersNow(index)[3] - cornersNow(index)[1]" />
      <text :x="cornersNow(index)[0]" :y="Math.max(view.y + 15 * unit, cornersNow(index)[1] - 5 * unit)" :font-size="13 * unit" :stroke-width="3.5 * unit">{{ text(boxes[index]) }}</text>
    </g>
    <template v-if="editable && selected !== null && boxes[selected]"><g v-for="([x, y], corner) in cornersOf(cornersNow(selected))" :key="corner" :class="corner % 2 ? 'rising' : 'falling'" @pointerdown.stop.prevent="press($event, selected, corner)">
      <circle :cx="x" :cy="y" :r="14 * unit" fill="transparent" /><rect class="corner" :x="x - 4.5 * unit" :y="y - 4.5 * unit" :width="9 * unit" :height="9 * unit" /></g></template>
    <rect v-if="hold?.doing === 'draw' && live" class="new" :x="live[0]" :y="live[1]" :width="live[2] - live[0]" :height="live[3] - live[1]" />
  </svg>
</template>

<style scoped>
.stage { display: block; width: 100%; height: 100%; background: var(--wall); outline: none; user-select: none; }
.stage.editable { cursor: crosshair; touch-action: none; }
rect { vector-effect: non-scaling-stroke; }
.box { outline: none; }
.box rect { fill: transparent; stroke: #2ee58f; stroke-width: 2; }
.box.AI rect { stroke: #ffb84d; stroke-dasharray: 7 4; }
.box.selected rect { fill: #ffffff1f; stroke-width: 3; }
.editable .box.selected { cursor: move; }
.box:focus-visible rect { stroke-width: 4; }
text { fill: #2ee58f; stroke: #0b1311; paint-order: stroke; font-weight: 700; pointer-events: none; }
.AI text { fill: #ffb84d; }
.corner { fill: #fff; stroke: #0b1311; stroke-width: 1.5; }
.falling { cursor: nwse-resize; } .rising { cursor: nesw-resize; }
.new { fill: #2ee58f2e; stroke: #2ee58f; stroke-width: 2; pointer-events: none; }
</style>
