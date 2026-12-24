<script setup lang="ts">
import { dayNames, usualHours, type Schedule } from '../../../core/schedule';
const schedule = defineModel<Schedule | null>({ required: true });
function change(part: Partial<Schedule>) { schedule.value = { ...schedule.value!, ...part }; }
function toggle(day: number) {
  const { days } = schedule.value!;
  change({ days: days.includes(day) ? days.filter(item => item !== day) : [...days, day].sort() });
}
const time = (event: Event) => (event.target as HTMLInputElement).value;
</script>

<template>
  <fieldset>
    <legend>Giờ giám sát</legend>
    <div class="segmented" role="group" aria-label="Giờ giám sát">
      <button type="button" :aria-pressed="!schedule" @click="schedule = null">Suốt ngày đêm</button>
      <button type="button" :aria-pressed="!!schedule" @click="schedule ||= usualHours()">Theo giờ</button>
    </div>
    <template v-if="schedule">
      <div class="times">
        <label class="field">Từ<input class="input" type="time" required :value="schedule.start" @input="change({ start: time($event) })" /></label>
        <label class="field">Đến<input class="input" type="time" required :value="schedule.end" @input="change({ end: time($event) })" /></label>
      </div>
      <div class="days" role="group" aria-label="Ngày trong tuần"><button v-for="(name, index) in dayNames" :key="name" type="button" class="btn small" :class="{ primary: schedule.days.includes(index + 1) }" :aria-pressed="schedule.days.includes(index + 1)" @click="toggle(index + 1)">{{ name }}</button></div>
      <span class="muted small">Giờ Việt Nam. {{ schedule.end < schedule.start ? 'Kéo dài tới sáng hôm sau, tính cho ngày bắt đầu.' : schedule.end === schedule.start ? 'Hai giờ bằng nhau nghĩa là đủ 24 giờ.' : '' }} Ngoài giờ này vùng không báo gì.</span>
    </template>
  </fieldset>
</template>

<style scoped>
fieldset { display: grid; gap: 8px; min-width: 0; margin: 0; padding: 0; border: 0; justify-items: start; }
legend { padding: 0; margin-bottom: 6px; font-size: .92rem; font-weight: 600; }
.times { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; width: 100%; }
.days { display: flex; flex-wrap: wrap; gap: 5px; }
.days .btn { min-width: 40px; }
</style>
