<script setup lang="ts">
/** What a person or a role may do, one line per part of the app. A click only marks the change; the page saves it. */
import { computed } from 'vue';
import type { Area, Kind } from '../domain/access';
import { areas, flip, holds, setAll } from '../domain/access';
import type { Role } from '../domain/types';

const props = defineProps<{
  /** As saved; what differs from it is marked. */
  saved: string[]; savedInherited?: string[];
  /** The roles of the person, whose permissions show here but are changed on the roles page. */
  roles?: Role[]; locked?: boolean;
}>();
const own = defineModel<string[]>({ required: true });
const inherited = computed(() => (props.roles ?? []).flatMap(role => role.permissions));
const kinds: [Kind, string][] = [['Read', 'Xem'], ['Manage', 'Xem và sửa']];

function look(area: Area, kind: Kind) {
  const byRole = holds(inherited.value, area, kind);
  const on = holds([...own.value, ...inherited.value], area, kind);
  const before = holds([...props.saved, ...(props.savedInherited ?? [])], area, kind);
  const givers = (props.roles ?? []).filter(role => holds(role.permissions, area, kind)).map(role => role.name).join(', ');
  const tone = on ? (before ? (byRole ? 'by-role' : 'own') : 'adding') : before ? 'removing' : '';
  const say = { 'by-role': `có từ vai trò ${givers}`, own: 'đang có', adding: 'sẽ cấp khi lưu', removing: 'sẽ bỏ khi lưu', '': 'chưa có' }[tone];
  return { on, tone, say, byRole };
}
const rows = computed(() => areas.map(area => ({ area, boxes: kinds.map(([kind, label]) => ({ kind, label, ...look(area, kind) })) })));
</script>

<template>
  <div class="bar">
    <ul class="legend"><li class="own">{{ roles ? 'Quyền riêng' : 'Có trong vai trò' }}</li><li v-if="roles" class="by-role">Từ vai trò</li><template v-if="!locked"><li class="adding">Sẽ cấp</li><li class="removing">Sẽ bỏ</li></template></ul>
    <div v-if="!locked" class="all"><button type="button" class="btn small" @click="own = setAll(own, inherited, 'read')">Cho xem hết</button><button type="button" class="btn small" @click="own = setAll(own, inherited, 'manage')">Cấp hết</button><button type="button" class="btn small" @click="own = setAll(own, inherited, 'none')">Bỏ hết</button></div>
  </div>
  <ul class="rows">
    <li v-for="{ area, boxes } in rows" :key="area.id">
      <div class="what"><strong>{{ area.label }}</strong><small>{{ boxes[1].on ? area.manage : boxes[0].on ? area.read : 'Không thấy các trang này' }}</small></div>
      <div class="boxes" role="group" :aria-label="area.label"><button v-for="box in boxes" :key="box.kind" type="button" class="box" :class="box.tone" :aria-pressed="box.on" :disabled="locked || box.byRole" :title="`${box.label}: ${box.say}${box.byRole ? '. Muốn bỏ thì gỡ vai trò ở trên' : ''}`" @click="own = flip(own, inherited, area, box.kind)">{{ box.label }}<span class="sr-only">, {{ box.say }}</span></button></div>
    </li>
  </ul>
</template>

<style scoped>
.bar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 16px; margin-bottom: 8px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 0; padding: 0; list-style: none; color: var(--slate); font-size: .87rem; }
.legend li { display: flex; align-items: center; gap: 6px; }
.legend li::before { content: ''; width: 11px; height: 11px; border: 1.5px solid transparent; border-radius: 50%; }
.legend .own::before { background: var(--brand); } .legend .by-role::before { background: var(--brand-tint); border-color: var(--brand-text); }
.legend .adding::before { border: 1.5px dashed var(--brand-text); } .legend .removing::before { border: 1.5px dashed var(--critical); }
.all { display: flex; flex-wrap: wrap; gap: 6px; }
.rows { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; }
.rows li { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 16px; padding: 7px 12px; border: 1px solid var(--line); border-radius: var(--radius-sm); }
.what { display: grid; flex: 1 1 240px; } .what small { color: var(--slate); font-size: .87rem; }
.boxes { display: flex; gap: 6px; }
.box { min-height: calc(var(--control) - 4px); padding: 0 13px; border: 1px solid var(--line); border-radius: 99px; background: transparent; color: var(--slate); font-size: .87rem; font-weight: 700; transition: background-color var(--fast), color var(--fast), border-color var(--fast); }
.box[aria-pressed='false']:not(.removing, :disabled):hover { border-color: var(--line-strong); color: var(--ink); }
.box.own { background: var(--brand); border-color: var(--brand); color: var(--on-brand); }
.box.by-role { background: var(--brand-tint); border-color: transparent; color: var(--brand-text); }
.box.adding { border: 1.5px dashed var(--brand-text); color: var(--brand-text); }
.box.removing { border: 1.5px dashed var(--critical); color: var(--critical); }
</style>
